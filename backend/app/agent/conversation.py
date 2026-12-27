"""In-memory, per-user-isolated conversation store for Stage 6.1.

Limitation:
    Conversations live in process memory (matching the single-process
    `StreamableHTTPSessionManager` in `app/mcp/transport.py`). Multi-worker or
    persistent deployments should back this store with PostgreSQL tables.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.agent.exceptions import ConversationNotFoundError
from app.agent.memory import SessionMemory
from app.agent.schemas import ChatMessage, ConversationDetailResponse, ToolCallTrace
from app.core.config import settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ConversationState:
    """Single user-owned multi-turn conversation state."""

    id: str
    user_id: uuid.UUID
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    messages: list[ChatMessage] = field(default_factory=list)
    memory: SessionMemory = field(default_factory=SessionMemory)
    previous_interaction_id: str | None = None

    def append_message(
        self,
        role: str,
        content: str,
        *,
        max_messages: int,
        tool_calls: list[ToolCallTrace] | None = None,
    ) -> None:
        self.messages.append(
            ChatMessage(
                role=role,  # type: ignore[arg-type]
                content=content,
                tool_calls=tool_calls or [],
                created_at=_utcnow(),
            )
        )
        if len(self.messages) > max_messages:
            self.messages = self.messages[-max_messages:]
        self.updated_at = _utcnow()

    def to_detail(self) -> ConversationDetailResponse:
        return ConversationDetailResponse(
            conversation_id=self.id,
            created_at=self.created_at,
            updated_at=self.updated_at,
            messages=list(self.messages),
            confirmation_pending=self.memory.last_confirmation_id is not None,
            confirmation_stage=self.memory.awaiting_confirmation_stage,
        )


class ConversationStore:
    """Thread-safe in-memory conversation store enforcing strict user isolation."""

    def __init__(
        self,
        *,
        max_history_messages: int | None = None,
        max_conversations_per_user: int | None = None,
    ):
        self._lock = threading.Lock()
        self._conversations: dict[str, ConversationState] = {}
        self._max_history_messages = (
            max_history_messages or settings.AGENT_MAX_HISTORY_MESSAGES
        )
        self._max_conversations_per_user = (
            max_conversations_per_user or settings.AGENT_MAX_CONVERSATIONS_PER_USER
        )

    @property
    def max_history_messages(self) -> int:
        return self._max_history_messages

    def get_or_create(
        self, user_id: uuid.UUID, conversation_id: str | None = None
    ) -> ConversationState:
        """Fetch an owned conversation or create a new one bound to `user_id`.

        Raises `ConversationNotFoundError` if `conversation_id` does not exist
        or belongs to a different user (never reveals cross-user existence).
        """
        with self._lock:
            if conversation_id is not None:
                conv = self._conversations.get(conversation_id)
                if conv is None or conv.user_id != user_id:
                    raise ConversationNotFoundError()
                return conv

            new_id = str(uuid.uuid4())
            conv = ConversationState(id=new_id, user_id=user_id)
            self._conversations[new_id] = conv
            self._evict_overflow_locked(user_id)
            return conv

    def get(self, user_id: uuid.UUID, conversation_id: str) -> ConversationState:
        """Retrieve an existing conversation strictly owned by `user_id`."""
        with self._lock:
            conv = self._conversations.get(conversation_id)
            if conv is None or conv.user_id != user_id:
                raise ConversationNotFoundError()
            return conv

    def _evict_overflow_locked(self, user_id: uuid.UUID) -> None:
        owned = [c for c in self._conversations.values() if c.user_id == user_id]
        if len(owned) <= self._max_conversations_per_user:
            return
        owned.sort(key=lambda c: c.updated_at)
        for stale in owned[: len(owned) - self._max_conversations_per_user]:
            self._conversations.pop(stale.id, None)


default_conversation_store = ConversationStore()
