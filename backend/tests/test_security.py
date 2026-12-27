import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.dependencies import get_current_user
from app.core.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User

TEST_JWT_SECRET = "test-only-signing-secret-with-at-least-32-chars!"


@pytest.fixture()
def isolated_jwt_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "JWT_ALGORITHM", "HS256")
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 30)


def _mock_db_returning(user: User | None) -> MagicMock:
    db = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = user
    return db


def test_argon2id_hash_and_verify_password():
    password = "Str0ng!TestPassword#2026"
    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password not in password_hash
    assert verify_password(password, password_hash) is True
    assert verify_password("WrongPassword", password_hash) is False
    assert verify_password("", password_hash) is False
    assert verify_password(password, "not-a-valid-argon2-hash") is False


def test_hash_password_rejects_empty():
    with pytest.raises(ValueError, match="non-empty"):
        hash_password("")


def test_jwt_create_and_decode_roundtrip(isolated_jwt_settings):
    user_id = uuid.uuid4()
    token = create_access_token(user_id)

    raw_claims = jwt.decode(
        token, TEST_JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )
    assert raw_claims["sub"] == str(user_id)
    assert isinstance(raw_claims["iat"], int)
    assert isinstance(raw_claims["exp"], int)
    assert raw_claims["exp"] > raw_claims["iat"]

    decoded_user_id = decode_access_token(token)
    assert decoded_user_id == user_id


def test_jwt_expired_token_rejected(isolated_jwt_settings):
    user_id = uuid.uuid4()
    expired_token = create_access_token(user_id, expires_delta=timedelta(seconds=-10))

    with pytest.raises(TokenError, match="expired"):
        decode_access_token(expired_token)


def test_jwt_invalid_signature_and_algorithm_rejected(isolated_jwt_settings):
    user_id = uuid.uuid4()
    token = create_access_token(user_id)

    tampered = jwt.encode(
        {
            "sub": str(user_id),
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
        },
        "a-completely-different-secret-value-0123456789",
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(tampered)

    with pytest.raises(TokenError):
        decode_access_token(token[:-2] + ("AA" if not token.endswith("AA") else "BB"))

    with pytest.raises(TokenError):
        decode_access_token("not.a.jwt")

    with pytest.raises(TokenError):
        decode_access_token("")


def test_jwt_invalid_uuid_subject_rejected(isolated_jwt_settings):
    now = int(datetime.now(timezone.utc).timestamp())
    bad_sub_token = jwt.encode(
        {"sub": "not-a-uuid", "iat": now, "exp": now + 300},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenError, match="Invalid user identifier"):
        decode_access_token(bad_sub_token)

    with pytest.raises(TokenError, match="Invalid user identifier"):
        create_access_token("not-a-uuid")


def test_jwt_missing_required_claims_rejected(isolated_jwt_settings):
    now = int(datetime.now(timezone.utc).timestamp())
    missing_iat = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": now + 300},
        TEST_JWT_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_access_token(missing_iat)


def test_get_current_user_returns_active_user(isolated_jwt_settings):
    user = User(
        id=uuid.uuid4(),
        email="active@example.com",
        password_hash=hash_password("pw12345678"),
        is_active=True,
    )
    token = create_access_token(user.id)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    db = _mock_db_returning(user)

    result = get_current_user(credentials=creds, db=db)
    assert result is user


def test_get_current_user_rejects_missing_or_invalid_bearer(isolated_jwt_settings):
    db = _mock_db_returning(None)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=None, db=db)
    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    bad_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid")
    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=bad_creds, db=db)
    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


def test_get_current_user_rejects_missing_user_in_db(isolated_jwt_settings):
    token = create_access_token(uuid.uuid4())
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    db = _mock_db_returning(None)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=creds, db=db)
    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


def test_get_current_user_rejects_inactive_user(isolated_jwt_settings):
    inactive_user = User(
        id=uuid.uuid4(),
        email="inactive@example.com",
        password_hash=hash_password("pw12345678"),
        is_active=False,
    )
    token = create_access_token(inactive_user.id)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    db = _mock_db_returning(inactive_user)

    with pytest.raises(HTTPException) as exc_info:
        get_current_user(credentials=creds, db=db)
    assert exc_info.value.status_code == 401
    assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}


def test_production_config_rejects_missing_or_weak_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", DEBUG=False, JWT_SECRET_KEY="")

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="development-secret-change-before-deployment",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="too-short-secret",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ENVIRONMENT="development",
            DEBUG=True,
            JWT_ALGORITHM="none",
        )

    valid_prod = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DEBUG=False,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db",
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        EVAL_TOKEN_ENABLED=False,
    )
    assert valid_prod.is_production is True
    assert valid_prod.JWT_ALGORITHM == "HS256"
