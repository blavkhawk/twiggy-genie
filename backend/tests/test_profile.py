import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, get_db
from app.core.security import decode_access_token
from app.main import app
from app.models.user import UserProfile

TEST_JWT_SECRET = "test-profile-route-signing-secret-32-plus-chars!"


def _unique_email(prefix: str = "prof") -> str:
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


def _register_and_auth(client: TestClient, **overrides) -> tuple[str, dict[str, str]]:
    payload = {
        "email": _unique_email(),
        "password": "StrongPassword!123",
        "city": "Mumbai",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 500,
    }
    payload.update(overrides)
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    user_id = str(decode_access_token(token))
    return user_id, {"Authorization": f"Bearer {token}"}


def test_get_my_profile_success_without_sensitive_fields(client: TestClient):
    user_id, headers = _register_and_auth(
        client, city="Bengaluru", diet="eggetarian", allergens=["dairy"], default_budget=750
    )

    resp = client.get("/api/users/me/profile", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["user_id"] == user_id
    assert body["city"] == "Bengaluru"
    assert body["diet"] == "eggetarian"
    assert body["allergens"] == ["dairy"]
    assert Decimal(str(body["default_budget"])) == Decimal("750.00")
    assert body["address"] is None
    assert body["latitude"] is None
    assert body["longitude"] is None
    assert "password_hash" not in body
    assert "password" not in body
    assert "created_at" in body
    assert "updated_at" in body


def test_update_city_preserves_other_fields(client: TestClient):
    _, headers = _register_and_auth(
        client, city="Mumbai", diet="jain", allergens=["dairy"], default_budget=600
    )

    resp = client.put(
        "/api/users/me/profile", json={"city": "  Hyderabad  "}, headers=headers
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["city"] == "Hyderabad"
    assert body["diet"] == "jain"
    assert body["allergens"] == ["dairy"]
    assert Decimal(str(body["default_budget"])) == Decimal("600.00")


def test_update_diet_allergens_and_budget(client: TestClient):
    _, headers = _register_and_auth(client)

    r_diet = client.put(
        "/api/users/me/profile", json={"diet": "  NONVEG "}, headers=headers
    )
    assert r_diet.status_code == 200
    assert r_diet.json()["diet"] == "nonveg"
    assert r_diet.json()["city"] == "Mumbai"

    r_allergens = client.put(
        "/api/users/me/profile",
        json={"allergens": [" Shellfish ", "DAIRY", "dairy"]},
        headers=headers,
    )
    assert r_allergens.status_code == 200
    assert r_allergens.json()["allergens"] == ["dairy", "shellfish"]
    assert r_allergens.json()["diet"] == "nonveg"

    r_budget = client.put(
        "/api/users/me/profile", json={"default_budget": 1250.5}, headers=headers
    )
    assert r_budget.status_code == 200
    assert Decimal(str(r_budget.json()["default_budget"])) == Decimal("1250.50")

    r_zero_budget = client.put(
        "/api/users/me/profile", json={"default_budget": 0}, headers=headers
    )
    assert r_zero_budget.status_code == 200
    assert Decimal(str(r_zero_budget.json()["default_budget"])) == Decimal("0.00")


def test_update_address_coordinates_and_clear_nullable_fields(client: TestClient):
    _, headers = _register_and_auth(client)

    r_set = client.put(
        "/api/users/me/profile",
        json={
            "address": "  42 Marine Drive  ",
            "latitude": 18.9432,
            "longitude": 72.8235,
        },
        headers=headers,
    )
    assert r_set.status_code == 200
    data = r_set.json()
    assert data["address"] == "42 Marine Drive"
    assert data["latitude"] == 18.9432
    assert data["longitude"] == 72.8235

    # Omitted fields stay unchanged on partial update / empty body.
    r_noop = client.put("/api/users/me/profile", json={}, headers=headers)
    assert r_noop.status_code == 200
    assert r_noop.json()["address"] == "42 Marine Drive"
    assert r_noop.json()["latitude"] == 18.9432
    assert r_noop.json()["longitude"] == 72.8235

    # Explicitly null nullable fields clear them.
    r_clear = client.put(
        "/api/users/me/profile",
        json={"address": None, "latitude": None, "longitude": None},
        headers=headers,
    )
    assert r_clear.status_code == 200
    cleared = r_clear.json()
    assert cleared["address"] is None
    assert cleared["latitude"] is None
    assert cleared["longitude"] is None

    # Whitespace-only address normalizes to None as well.
    client.put(
        "/api/users/me/profile", json={"address": "Temp Street"}, headers=headers
    )
    r_blank_addr = client.put(
        "/api/users/me/profile", json={"address": "   "}, headers=headers
    )
    assert r_blank_addr.status_code == 200
    assert r_blank_addr.json()["address"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {"diet": "keto"},
        {"diet": None},
        {"city": ""},
        {"city": "   "},
        {"city": None},
        {"allergens": None},
        {"default_budget": -1},
        {"default_budget": None},
        {"latitude": -90.1},
        {"latitude": 90.1},
        {"longitude": -180.1},
        {"longitude": 180.1},
    ],
)
def test_invalid_profile_updates_rejected_with_422(client: TestClient, payload: dict):
    _, headers = _register_and_auth(client)
    resp = client.put("/api/users/me/profile", json=payload, headers=headers)
    assert resp.status_code == 422


def test_missing_and_invalid_auth_rejected(client: TestClient):
    for method in (client.get, client.put):
        kwargs = {"json": {"city": "Pune"}} if method == client.put else {}
        missing = method("/api/users/me/profile", **kwargs)
        assert missing.status_code == 401
        assert missing.headers.get("www-authenticate") == "Bearer"

        invalid = method(
            "/api/users/me/profile",
            headers={"Authorization": "Bearer invalid-token"},
            **kwargs,
        )
        assert invalid.status_code == 401
        assert invalid.headers.get("www-authenticate") == "Bearer"


def test_user_cannot_access_or_modify_another_users_profile(client: TestClient):
    user_a_id, headers_a = _register_and_auth(client, city="Delhi", diet="veg")
    user_b_id, headers_b = _register_and_auth(client, city="Chennai", diet="nonveg")

    # Spoofed user_id in query param cannot read User B's profile.
    get_a = client.get(
        f"/api/users/me/profile?user_id={user_b_id}", headers=headers_a
    )
    assert get_a.status_code == 200
    assert get_a.json()["user_id"] == user_a_id
    assert get_a.json()["city"] == "Delhi"

    # Spoofed user_id in query param and body cannot modify User B's profile.
    put_a = client.put(
        f"/api/users/me/profile?user_id={user_b_id}",
        json={"user_id": user_b_id, "city": "Pune"},
        headers=headers_a,
    )
    assert put_a.status_code == 200
    assert put_a.json()["user_id"] == user_a_id
    assert put_a.json()["city"] == "Pune"

    # Confirm User B remains untouched.
    get_b = client.get("/api/users/me/profile", headers=headers_b)
    assert get_b.status_code == 200
    assert get_b.json()["user_id"] == user_b_id
    assert get_b.json()["city"] == "Chennai"
    assert get_b.json()["diet"] == "nonveg"


def test_missing_profile_handled_safely(client: TestClient, db_session: Session):
    user_id, headers = _register_and_auth(client)
    db_session.execute(
        delete(UserProfile).where(UserProfile.user_id == uuid.UUID(user_id))
    )
    db_session.flush()

    assert client.get("/api/users/me/profile", headers=headers).status_code == 404
    assert (
        client.put(
            "/api/users/me/profile", json={"city": "Pune"}, headers=headers
        ).status_code
        == 404
    )
