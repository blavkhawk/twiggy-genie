"""Request-scoped authenticated user context for MCP tools.

Reads exclusively from the MCP SDK's `ContextVar`-backed `auth_context_var`
populated per HTTP request by `BearerAuthBackend` + `AuthContextMiddleware`.
Never uses global mutable variables and never accepts identity from tool args.
"""

from __future__ import annotations

import uuid

from mcp.server.auth.middleware.auth_context import get_access_token

from app.mcp.exceptions import MCPAuthenticationError


def get_authenticated_user_id() -> uuid.UUID:
    """Return the verified user UUID bound to the current MCP request context."""
    access_token = get_access_token()
    if access_token is None or not access_token.subject:
        raise MCPAuthenticationError("Missing verified MCP authentication context")
    try:
        return uuid.UUID(access_token.subject)
    except ValueError as exc:
        raise MCPAuthenticationError("Invalid authenticated user identifier") from exc
