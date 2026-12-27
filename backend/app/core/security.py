"""Password hashing (Argon2id) and JWT token helpers for Twiggy Genie.

Security rules:
- Never store or log plaintext passwords.
- Never log or expose JWT signing secrets.
- Always validate JWT signatures, expiry, required claims, and UUID subjects.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from jose import ExpiredSignatureError, JWTError, jwt

from app.core.config import settings

# Uses Argon2id with argon2-cffi's recommended RFC 9106 defaults.
_password_hasher = PasswordHasher(type=Type.ID)


class TokenError(ValueError):
    """Raised when a JWT access token is missing, invalid, expired, or malformed."""


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string")
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash safely.

    Returns False for incorrect passwords, malformed hashes, or empty inputs.
    """
    if (
        not isinstance(plain_password, str)
        or not plain_password
        or not isinstance(password_hash, str)
        or not password_hash
    ):
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError, TypeError, ValueError):
        return False


def _get_signing_secret() -> str:
    secret = settings.JWT_SECRET_KEY.strip()
    if not secret:
        raise TokenError("JWT signing secret is not configured")
    return secret


def _parse_user_uuid(value: uuid.UUID | str) -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    if not isinstance(value, str) or not value.strip():
        raise TokenError("Invalid user identifier")
    try:
        return uuid.UUID(value.strip())
    except ValueError as exc:
        raise TokenError("Invalid user identifier") from exc


def create_access_token(
    user_id: uuid.UUID | str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token bound to `user_id` (`sub`)."""
    parsed_user_id = _parse_user_uuid(user_id)
    secret = _get_signing_secret()

    now = datetime.now(timezone.utc)
    lifetime = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    expires_at = now + lifetime

    payload = {
        "sub": str(parsed_user_id),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID:
    """Decode and validate a JWT access token, returning the subject UUID."""
    if not isinstance(token, str) or not token.strip():
        raise TokenError("Missing authentication token")

    secret = _get_signing_secret()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.JWT_ALGORITHM],
            options={
                "verify_signature": True,
                "verify_exp": True,
                "require_sub": True,
                "require_iat": True,
                "require_exp": True,
            },
        )
    except ExpiredSignatureError as exc:
        raise TokenError("Authentication token has expired") from exc
    except JWTError as exc:
        raise TokenError("Invalid authentication token") from exc

    sub = payload.get("sub")
    iat = payload.get("iat")
    exp = payload.get("exp")

    if not isinstance(iat, (int, float)) or isinstance(iat, bool):
        raise TokenError("Token is missing a valid issued-at claim")
    if not isinstance(exp, (int, float)) or isinstance(exp, bool):
        raise TokenError("Token is missing a valid expiration claim")

    return _parse_user_uuid(sub)
