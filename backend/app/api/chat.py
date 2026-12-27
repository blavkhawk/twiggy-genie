"""Authenticated SSE streaming chat API for the Genie AI ordering agent."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.conversation import default_conversation_store
from app.agent.exceptions import ConversationNotFoundError
from app.agent.orchestrator import AgentOrchestrator
from app.agent.schemas import (
    ChatStreamRequest,
    ConversationDetailResponse,
    UserProfileContext,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import bearer_scheme, get_current_user
from app.core.rate_limit import rate_limit
from app.models.user import User, UserProfile

router = APIRouter(prefix="/api/chat", tags=["chat"])

_default_orchestrator = AgentOrchestrator()
_chat_rate_limit = rate_limit("chat_stream", lambda: settings.RATE_LIMIT_CHAT_PER_MINUTE)


def get_orchestrator() -> AgentOrchestrator:
    """FastAPI dependency returning the active `AgentOrchestrator`."""
    return _default_orchestrator


def _build_profile_context(db: Session, user_id) -> UserProfileContext:
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    if profile is None:
        return UserProfileContext()
    return UserProfileContext(
        city=profile.city,
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        default_budget=(
            float(profile.default_budget)
            if profile.default_budget is not None
            else None
        ),
        has_delivery_address=bool(profile.address and profile.address.strip()),
    )


@router.post("/stream", dependencies=[Depends(_chat_rate_limit)])
async def chat_stream(
    payload: ChatStreamRequest,
    current_user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
) -> StreamingResponse:
    """Stream one conversational Genie turn as Server-Sent Events (SSE).

    Derives user identity strictly from the verified Bearer JWT and forwards
    that token to the real Streamable HTTP `/mcp` server.
    """
    profile_ctx = _build_profile_context(db, current_user.id)
    # Release DB connection before entering the potentially long SSE stream.
    db.close()

    bearer_token = credentials.credentials if credentials is not None else ""

    async def event_generator() -> AsyncIterator[str]:
        async for sse_event in orchestrator.run_turn_stream(
            user_id=current_user.id,
            bearer_token=bearer_token,
            user_message=payload.message,
            profile=profile_ctx,
            conversation_id=payload.conversation_id,
        ):
            yield sse_event.to_sse()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationDetailResponse,
)
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
) -> ConversationDetailResponse:
    """Return an owned conversation history without revealing other users' IDs."""
    try:
        conv = default_conversation_store.get(current_user.id, conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
        ) from exc
    return conv.to_detail()
