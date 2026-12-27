"""Evaluation token endpoint for automated testing and MCP authentication."""

from __future__ import annotations

import hmac
import secrets
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit
from app.core.security import TokenError, create_access_token, hash_password
from app.models.user import User, UserProfile
from app.schemas.auth import TokenResponse
from app.schemas.eval import EvalTokenRequest

router = APIRouter(prefix="/api/eval", tags=["eval"])

_EVAL_EMAIL_DOMAIN = "eval.twiggy-genie.app"
_eval_rate_limit = rate_limit(
    "eval_token",
    lambda: settings.RATE_LIMIT_EVAL_TOKEN_PER_MINUTE,
)


@router.post(
    "/token",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_eval_rate_limit)],
)
def issue_eval_token(
    payload: EvalTokenRequest,
    x_eval_key: str | None = Header(default=None, alias="X-Eval-Key"),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Create a fresh isolated evaluation user/profile and return a Bearer JWT.

    Governance:
    - Disabled completely (HTTP 404) when `EVAL_TOKEN_ENABLED=false`.
    - When `EVAL_TOKEN_API_KEY` is configured (mandatory in production if enabled),
      callers must supply a matching `X-Eval-Key` header (constant-time check).
    - Rate-limited via `RATE_LIMIT_EVAL_TOKEN_PER_MINUTE`.
    """
    if not settings.EVAL_TOKEN_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation token endpoint is disabled",
        )

    configured_key = settings.EVAL_TOKEN_API_KEY.strip()
    if configured_key:
        supplied_key = (x_eval_key or "").strip()
        if not supplied_key or not hmac.compare_digest(supplied_key, configured_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing evaluation API key",
            )
    user_id = uuid.uuid4()
    internal_email = f"eval-{user_id}@{_EVAL_EMAIL_DOMAIN}"
    random_password_hash = hash_password(secrets.token_urlsafe(32))

    user = User(
        id=user_id,
        email=internal_email,
        password_hash=random_password_hash,
        is_active=True,
    )
    try:
        db.add(user)
        db.flush()

        profile = UserProfile(
            user_id=user.id,
            city=payload.city,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.budget,
        )
        db.add(profile)
        db.commit()
    except (IntegrityError, SQLAlchemyError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create evaluation user",
        ) from exc

    try:
        access_token = create_access_token(user.id)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication token could not be issued",
        ) from exc

    return TokenResponse(access_token=access_token, token_type="bearer")
