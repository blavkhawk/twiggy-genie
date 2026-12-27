"""Bearer JWT verifier for the MCP server reusing existing app auth logic.

Reuses `app.core.security.decode_access_token` (single JWT verification path)
and checks PostgreSQL user existence and `is_active` status on every request.
Never logs Authorization headers, raw JWTs, emails, or password hashes.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from typing import Iterator

from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import TokenError, decode_access_token
from app.models.user import User


@contextmanager
def default_db_session() -> Iterator[Session]:
    """Open and deterministically close a short-lived DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class JwtTokenVerifier(TokenVerifier):
    """Official MCP `TokenVerifier` delegating JWT checks to `app.core.security`.

    Compatible with Bearer JWTs issued by:
    - POST /api/auth/register
    - POST /api/auth/login
    - POST /api/eval/token
    """

    def __init__(
        self,
        session_provider: Callable[[], Iterator[Session]] | None = None,
    ):
        self._session_provider = session_provider or default_db_session

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify JWT signature/expiry/claims and active DB user status."""
        try:
            user_id = decode_access_token(token)
        except TokenError:
            return None

        try:
            with self._session_provider() as db:
                user = db.execute(
                    select(User.id, User.is_active).where(User.id == user_id)
                ).one_or_none()
        except SQLAlchemyError:
            return None

        if user is None or not user.is_active:
            return None

        user_id_str = str(user.id)
        return AccessToken(
            token=token,
            client_id=user_id_str,
            subject=user_id_str,
            scopes=[],
        )
