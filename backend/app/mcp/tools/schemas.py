"""Shared structured error payloads and auth/DB helpers for MCP commerce tools."""

from __future__ import annotations

from typing import Any, NoReturn

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mcp.context import get_authenticated_user_id
from app.mcp.exceptions import MCPAuthenticationError
from app.models.user import User, UserProfile


class MCPErrorPayload(BaseModel):
    """Structured machine-readable error returned inside `ToolError` JSON."""

    success: bool = False
    error_code: str
    message: str
    action_hint: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


def raise_tool_error(
    error_code: str,
    message: str,
    *,
    action_hint: str | None = None,
    details: dict[str, Any] | None = None,
) -> NoReturn:
    """Raise a `ToolError` whose message is a JSON-encoded `MCPErrorPayload`."""
    payload = MCPErrorPayload(
        error_code=error_code,
        message=message,
        action_hint=action_hint,
        details=details or {},
    )
    raise ToolError(payload.model_dump_json())


def load_authenticated_user(db: Session) -> tuple[User, UserProfile | None]:
    """Resolve the active `User` and optional `UserProfile` from MCP auth context."""
    try:
        user_id = get_authenticated_user_id()
    except MCPAuthenticationError as exc:
        raise_tool_error("unauthorized", exc.message, action_hint="stop")

    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise_tool_error(
            "unauthorized",
            "Authenticated user account is missing or inactive.",
            action_hint="stop",
        )

    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user.id)
    ).scalar_one_or_none()
    return user, profile
