import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, get_db
from app.core.security import decode_access_token
from app.main import app
from app.models.user import User, UserProfile

TEST_JWT_SECRET = "test-auth-route-signing-secret-with-32-plus-chars!"


def _unique_email(prefix: str = "auth") -> str:
    return f"{prefix}-{uuid.uuid4().hex}@example.com"


@pytest.fixture()
def db_session():
    """Isolated session backed by an outer transaction rolled back on teardown."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setattr(settings, "JWT_ALGORITHM", "HS256")
    monkeypatch.setattr(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 30)

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _register_payload(email: str, **overrides) -> dict:
    base = {
        "email": email,
        "password": "StrongPassword!123",
        "city": "Mumbai",
        "diet": "jain",
        "allergens": [" Dairy ", "PEANUT", "dairy"],
        "default_budget": 650,
    }
    base.update(overrides)
    return base


def test_register_success_creates_user_and_profile(
    client: TestClient, db_session: Session
):
    email = _unique_email("reg")
    response = client.post("/api/auth/register", json=_register_payload(email))

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert "password_hash" not in body

    user_id = decode_access_token(body["access_token"])
    user = db_session.execute(select(User).where(User.id == user_id)).scalar_one()
    profile = db_session.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one()

    assert user.email == email.lower()
    assert user.password_hash.startswith("$argon2id$")
    assert user.password_hash != "StrongPassword!123"
    assert user.is_active is True
    assert profile.city == "Mumbai"
    assert profile.diet == "jain"
    assert profile.allergens == ["dairy", "peanut"]
    assert profile.default_budget == Decimal("650.00")


def test_register_duplicate_email_rejected(client: TestClient):
    email = _unique_email("dup")
    first = client.post("/api/auth/register", json=_register_payload(email))
    assert first.status_code == 201

    second = client.post(
        "/api/auth/register", json=_register_payload(email.upper())
    )
    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()


def test_register_integrity_error_hides_raw_sql_and_rolls_back(
    client: TestClient, db_session: Session
):
    email = _unique_email("race")
    with patch.object(
        db_session,
        "commit",
        side_effect=IntegrityError("INSERT INTO users ...", {}, Exception("dup")),
    ):
        response = client.post("/api/auth/register", json=_register_payload(email))

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "INSERT INTO" not in detail
    assert "dup" not in detail
    assert (
        db_session.execute(select(User).where(User.email == email)).scalar_one_or_none()
        is None
    )


def test_register_invalid_email_rejected(client: TestClient):
    response = client.post(
        "/api/auth/register", json=_register_payload("not-an-email")
    )
    assert response.status_code == 422


def test_register_short_password_rejected(client: TestClient):
    response = client.post(
        "/api/auth/register",
        json=_register_payload(_unique_email("short"), password="short"),
    )
    assert response.status_code == 422


def test_register_invalid_diet_and_negative_budget_rejected(client: TestClient):
    bad_diet = client.post(
        "/api/auth/register",
        json=_register_payload(_unique_email("diet"), diet="keto"),
    )
    assert bad_diet.status_code == 422

    bad_budget = client.post(
        "/api/auth/register",
        json=_register_payload(_unique_email("budget"), default_budget=-10),
    )
    assert bad_budget.status_code == 422


def test_login_success_returns_token(client: TestClient):
    email = _unique_email("login")
    reg = client.post("/api/auth/register", json=_register_payload(email))
    assert reg.status_code == 201
    expected_user_id = decode_access_token(reg.json()["access_token"])

    login = client.post(
        "/api/auth/login",
        json={"email": email.upper(), "password": "StrongPassword!123"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert decode_access_token(body["access_token"]) == expected_user_id


def test_login_incorrect_password_and_unknown_email_return_generic_401(
    client: TestClient,
):
    email = _unique_email("known")
    client.post("/api/auth/register", json=_register_payload(email))

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": email, "password": "WrongPassword!999"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": _unique_email("unknown"), "password": "WrongPassword!999"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json()["detail"] == unknown_email.json()["detail"]
    assert wrong_pw.headers.get("www-authenticate") == "Bearer"
    assert unknown_email.headers.get("www-authenticate") == "Bearer"


def test_login_inactive_user_rejected(client: TestClient, db_session: Session):
    email = _unique_email("inactive")
    reg = client.post("/api/auth/register", json=_register_payload(email))
    user_id = decode_access_token(reg.json()["access_token"])

    user = db_session.execute(select(User).where(User.id == user_id)).scalar_one()
    user.is_active = False
    db_session.flush()

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert login.status_code == 401
    assert "inactive" in login.json()["detail"].lower()


def test_me_returns_authenticated_user_without_password_hash(client: TestClient):
    email = _unique_email("me")
    reg = client.post("/api/auth/register", json=_register_payload(email))
    token = reg.json()["access_token"]
    expected_user_id = str(decode_access_token(token))

    # Include a spoofed user_id query param; identity must still come from the JWT.
    fake_id = str(uuid.uuid4())
    response = client.get(
        f"/api/auth/me?user_id={fake_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == expected_user_id
    assert body["id"] != fake_id
    assert body["email"] == email
    assert body["is_active"] is True
    assert "password_hash" not in body
    assert "password" not in body
    assert body["profile"]["city"] == "Mumbai"
    assert body["profile"]["diet"] == "jain"
    assert body["profile"]["allergens"] == ["dairy", "peanut"]
    assert Decimal(str(body["profile"]["default_budget"])) == Decimal("650.00")


def test_me_rejects_missing_and_invalid_tokens(client: TestClient):
    missing = client.get("/api/auth/me")
    assert missing.status_code == 401
    assert missing.headers.get("www-authenticate") == "Bearer"

    invalid = client.get(
        "/api/auth/me", headers={"Authorization": "Bearer not-a-valid-token"}
    )
    assert invalid.status_code == 401
    assert invalid.headers.get("www-authenticate") == "Bearer"
