"""MCP authentication and request-scoped user-context isolation tests."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from jose import jwt
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser, BearerAuthBackend
from mcp.server.auth.provider import AccessToken
from starlette.datastructures import Headers

from app.core.config import settings
from app.core.security import create_access_token
from app.mcp.auth import JwtTokenVerifier
from app.mcp.context import get_authenticated_user_id
from app.mcp.exceptions import MCPAuthenticationError

TEST_JWT_SECRET = "test-mcp-auth-signing-secret-with-at-least-32-chars!"


@pytest.fixture()
def isolated_jwt_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "JWT_ALGORITHM", "HS256")
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 30)


def _make_fake_session_provider(users: dict[uuid.UUID, bool]):
    """In-memory session provider mapping user_id -> is_active (no DB round-trips)."""

    @contextmanager
    def _provider():
        db = MagicMock()

        def _execute(stmt):
            result = MagicMock()
            # Extract bound user UUID parameter from the compiled SQLAlchemy statement.
            bound_params = stmt.compile().params
            target_id = next(iter(bound_params.values()))
            if target_id in users:
                row = MagicMock()
                row.id = target_id
                row.is_active = users[target_id]
                result.one_or_none.return_value = row
            else:
                result.one_or_none.return_value = None
            return result

        db.execute.side_effect = _execute
        yield db

    return _provider


def _make_conn(auth_header: str | None) -> MagicMock:
    conn = MagicMock()
    raw_headers = {"authorization": auth_header} if auth_header is not None else {}
    conn.headers = Headers(raw_headers)
    return conn


def test_missing_and_malformed_authorization_header(isolated_jwt_settings):
    verifier = JwtTokenVerifier(session_provider=_make_fake_session_provider({}))
    backend = BearerAuthBackend(verifier)

    async def _run():
        assert await backend.authenticate(_make_conn(None)) is None
        assert await backend.authenticate(_make_conn("")) is None
        assert await backend.authenticate(_make_conn("Basic dXNlcjpwYXNz")) is None
        assert await backend.authenticate(_make_conn("Bearer ")) is None
        assert await backend.authenticate(_make_conn("Token abc")) is None

    asyncio.run(_run())


def test_invalid_signature_expired_and_missing_claims_rejected(isolated_jwt_settings):
    user_id = uuid.uuid4()
    verifier = JwtTokenVerifier(
        session_provider=_make_fake_session_provider({user_id: True})
    )

    now = int(datetime.now(timezone.utc).timestamp())
    wrong_sig = jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + 300},
        "completely-different-secret-value-0123456789abcdef",
        algorithm="HS256",
    )
    expired = create_access_token(user_id, expires_delta=timedelta(seconds=-10))
    missing_iat = jwt.encode(
        {"sub": str(user_id), "exp": now + 300},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    bad_sub = jwt.encode(
        {"sub": "not-a-uuid", "iat": now, "exp": now + 300},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )

    async def _run():
        assert await verifier.verify_token(wrong_sig) is None
        assert await verifier.verify_token(expired) is None
        assert await verifier.verify_token(missing_iat) is None
        assert await verifier.verify_token(bad_sub) is None

    asyncio.run(_run())


def test_valid_tokens_for_active_user_and_rejection_of_missing_or_inactive(
    isolated_jwt_settings,
):
    active_id = uuid.uuid4()
    inactive_id = uuid.uuid4()
    missing_id = uuid.uuid4()
    verifier = JwtTokenVerifier(
        session_provider=_make_fake_session_provider(
            {active_id: True, inactive_id: False}
        )
    )
    backend = BearerAuthBackend(verifier)

    active_token = create_access_token(active_id)
    inactive_token = create_access_token(inactive_id)
    missing_token = create_access_token(missing_id)

    async def _run():
        ok = await backend.authenticate(_make_conn(f"Bearer {active_token}"))
        assert ok is not None
        _, principal = ok
        assert isinstance(principal, AuthenticatedUser)
        assert principal.access_token.subject == str(active_id)
        assert principal.access_token.client_id == str(active_id)

        assert await backend.authenticate(_make_conn(f"Bearer {inactive_token}")) is None
        assert await backend.authenticate(_make_conn(f"Bearer {missing_token}")) is None

    asyncio.run(_run())


def test_context_var_isolates_concurrent_users():
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()
    observed: dict[str, str] = {}

    async def _handle(label: str, uid: uuid.UUID, delay: float):
        tok = AccessToken(
            token="dummy",
            client_id=str(uid),
            subject=str(uid),
            scopes=[],
        )
        reset_token = auth_context_var.set(AuthenticatedUser(tok))
        try:
            await asyncio.sleep(delay)
            observed[label] = str(get_authenticated_user_id())
        finally:
            auth_context_var.reset(reset_token)

    async def _run():
        # Missing context must fail closed.
        with pytest.raises(MCPAuthenticationError):
            get_authenticated_user_id()

        await asyncio.gather(
            _handle("a", user_a, 0.05),
            _handle("b", user_b, 0.01),
        )
        assert observed["a"] == str(user_a)
        assert observed["b"] == str(user_b)

        # Context is cleanly reset after tasks complete.
        with pytest.raises(MCPAuthenticationError):
            get_authenticated_user_id()

    asyncio.run(_run())
