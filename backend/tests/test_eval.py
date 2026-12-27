import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, get_db
from app.core.security import decode_access_token
from app.main import app
from app.models.user import User, UserProfile

TEST_JWT_SECRET = "test-eval-route-signing-secret-with-32-plus-chars!"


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


def _valid_payload(**overrides) -> dict:
    base = {
        "diet": "veg",
        "allergens": [" Peanuts ", "SHELLFISH", "peanuts"],
        "city": "  Mumbai  ",
        "budget": 500,
    }
    base.update(overrides)
    return base


def test_eval_token_creates_user_profile_and_returns_bearer_jwt(
    client: TestClient, db_session: Session
):
    resp = client.post("/api/eval/token", json=_valid_payload())
    assert resp.status_code == 201
    body = resp.json()

    # Exact TokenResponse contract — generated credentials are never exposed.
    assert set(body.keys()) == {"access_token", "token_type"}
    assert body["token_type"] == "bearer"
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert "email" not in body
    assert "password" not in body
    assert "password_hash" not in body

    user_id = decode_access_token(body["access_token"])
    user = db_session.execute(select(User).where(User.id == user_id)).scalar_one()
    profile = db_session.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one()

    assert user.is_active is True
    assert user.password_hash.startswith("$argon2id$")
    assert user.email.startswith(f"eval-{user_id}@")
    assert profile.diet == "veg"
    assert profile.allergens == ["peanuts", "shellfish"]
    assert profile.city == "Mumbai"
    assert profile.default_budget == Decimal("500.00")


def test_eval_token_authenticates_with_auth_me_and_user_profile(client: TestClient):
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": "  JAIN ",
            "allergens": ["Dairy", "tree_nut"],
            "city": "Bengaluru",
            "budget": 750.25,
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    expected_user_id = str(decode_access_token(token))
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    me_body = me_resp.json()
    assert me_body["id"] == expected_user_id
    assert me_body["is_active"] is True
    assert "password_hash" not in me_body
    assert me_body["profile"]["diet"] == "jain"
    assert me_body["profile"]["allergens"] == ["dairy", "tree_nut"]
    assert me_body["profile"]["city"] == "Bengaluru"
    assert Decimal(str(me_body["profile"]["default_budget"])) == Decimal("750.25")

    prof_resp = client.get("/api/users/me/profile", headers=headers)
    assert prof_resp.status_code == 200
    prof_body = prof_resp.json()
    assert prof_body["user_id"] == expected_user_id
    assert prof_body["diet"] == "jain"
    assert prof_body["allergens"] == ["dairy", "tree_nut"]
    assert prof_body["city"] == "Bengaluru"
    assert Decimal(str(prof_body["default_budget"])) == Decimal("750.25")


def test_each_request_creates_distinct_user_and_ignores_supplied_user_id(
    client: TestClient,
):
    spoofed_id = str(uuid.uuid4())
    r1 = client.post("/api/eval/token", json=_valid_payload(user_id=spoofed_id))
    r2 = client.post("/api/eval/token", json=_valid_payload(user_id=spoofed_id))

    assert r1.status_code == 201
    assert r2.status_code == 201

    t1 = r1.json()["access_token"]
    t2 = r2.json()["access_token"]
    uid1 = str(decode_access_token(t1))
    uid2 = str(decode_access_token(t2))

    assert t1 != t2
    assert uid1 != uid2
    assert uid1 != spoofed_id
    assert uid2 != spoofed_id


@pytest.mark.parametrize(
    "payload",
    [
        {"diet": "keto", "allergens": [], "city": "Mumbai", "budget": 500},
        {"allergens": [], "city": "Mumbai", "budget": 500},  # missing diet
        {"diet": "veg", "allergens": [], "budget": 500},  # missing city
        {"diet": "veg", "allergens": [], "city": "   ", "budget": 500},  # blank city
        {"diet": "veg", "allergens": [], "city": "Mumbai", "budget": -1},  # negative
        {"diet": "veg", "allergens": [], "city": "Mumbai"},  # missing budget
        {"diet": "veg", "allergens": "peanuts", "city": "Mumbai", "budget": 500},
        {"diet": "veg", "allergens": [123], "city": "Mumbai", "budget": 500},
        {"diet": "veg", "allergens": None, "city": "Mumbai", "budget": 500},
    ],
)
def test_invalid_eval_token_requests_return_422(client: TestClient, payload: dict):
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 422


def test_eval_token_supports_zero_budget_and_empty_allergens(client: TestClient):
    resp = client.post(
        "/api/eval/token",
        json={"diet": "eggetarian", "allergens": [], "city": "Pune", "budget": 0},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    prof = client.get(
        "/api/users/me/profile", headers={"Authorization": f"Bearer {token}"}
    )
    assert prof.status_code == 200
    assert prof.json()["diet"] == "eggetarian"
    assert prof.json()["allergens"] == []
    assert Decimal(str(prof.json()["default_budget"])) == Decimal("0.00")


def test_eval_token_db_failure_rolls_back_and_hides_sql(
    client: TestClient, db_session: Session
):
    captured_users_before = set(db_session.execute(select(User.id)).scalars().all())

    with patch.object(
        db_session,
        "commit",
        side_effect=SQLAlchemyError("INSERT INTO user_profiles SECRET"),
    ):
        resp = client.post("/api/eval/token", json=_valid_payload())

    assert resp.status_code == 500
    detail = resp.json()["detail"]
    assert "INSERT INTO" not in detail
    assert "SECRET" not in detail

    captured_users_after = set(db_session.execute(select(User.id)).scalars().all())
    assert captured_users_after == captured_users_before
