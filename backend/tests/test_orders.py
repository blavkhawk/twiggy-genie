import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.models.cart import Cart
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.services.dietary_service import ALLERGEN_UNVERIFIED_WARNING
from app.services.order_service import hash_confirmation_id

TEST_JWT_SECRET = "test-order-preview-signing-secret-32-plus-chars!"


def _unique_email(prefix: str = "ord") -> str:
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


def _create_user_headers(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: float = 5000.0,
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": _unique_email(),
            "password": "StrongPassword!123",
            "city": "Mumbai",
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def _seed_order_catalog(db_session: Session) -> None:
    db_session.add(
        Restaurant(
            id="R992",
            name="Order Preview Kitchen",
            city="Mumbai",
            cuisine="North Indian",
            description="Untrusted text",
            latitude=19.076,
            longitude=72.8777,
            rating=4.6,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        )
    )
    db_session.flush()
    db_session.add_all(
        [
            Dish(
                id="D9921",
                restaurant_id="R992",
                name="Veg Thali",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=Decimal("500.00"),
                prep_minutes=20,
                rating=4.7,
            ),
            Dish(
                id="D9922",
                restaurant_id="R992",
                name="Royal Paneer Platter",
                veg_type="veg",
                jain_friendly=False,
                spice_level=2,
                allergens=["dairy"],
                price=Decimal("250.25"),
                prep_minutes=18,
                rating=4.5,
            ),
            Dish(
                id="D9923",
                restaurant_id="R992",
                name="Single Rupee Test Dish",
                veg_type="veg",
                jain_friendly=True,
                spice_level=0,
                allergens=[],
                price=Decimal("1000.00"),
                prep_minutes=15,
                rating=4.8,
            ),
            Dish(
                id="D9924",
                restaurant_id="R992",
                name="Premium Saffron Thali",
                veg_type="veg",
                jain_friendly=True,
                spice_level=0,
                allergens=[],
                price=Decimal("2000.01"),
                prep_minutes=25,
                rating=4.9,
            ),
        ]
    )
    db_session.flush()


def _add_item(client: TestClient, headers: dict[str, str], dish_id: str, qty: int):
    resp = client.post(
        "/api/cart/items", json={"dish_id": dish_id, "quantity": qty}, headers=headers
    )
    assert resp.status_code == 200
    return resp.json()


def test_preview_valid_cart_stores_only_hash_and_returns_decimal_total(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    headers = _create_user_headers(client, budget=1500.0)
    _add_item(client, headers, "D9921", 1)
    _add_item(client, headers, "D9922", 2)

    orders_before = db_session.execute(select(func.count(Order.id))).scalar_one()

    resp = client.post("/api/orders/preview", headers=headers)
    assert resp.status_code == 200
    body = resp.json()

    assert body["is_preview"] is True
    assert body["order_placed"] is False
    assert body["confirmation_complete"] is False
    assert body["status"] == "pending_confirmation"
    assert Decimal(str(body["subtotal"])) == Decimal("1000.50")
    assert Decimal(str(body["total"])) == Decimal("1000.50")
    assert Decimal(str(body["budget"])) == Decimal("1500.00")
    assert Decimal(str(body["remaining_budget"])) == Decimal("499.50")
    assert body["requires_additional_confirmation"] is False
    assert body["restaurant"]["description_untrusted"] is True
    assert ALLERGEN_UNVERIFIED_WARNING in body["unverified_allergen_warnings"]

    raw_id = body["confirmation_id"]
    expected_hash = hash_confirmation_id(raw_id)
    stored = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == expected_hash
        )
    ).scalar_one()

    assert stored.confirmation_hash == expected_hash
    assert stored.confirmation_hash != raw_id
    assert stored.cart_version == body["cart_version"]
    assert stored.preview_total == Decimal("1000.50")
    assert stored.confirmed_at is None
    assert stored.additional_confirmed_at is None
    assert stored.used_at is None

    # Preview must never create an order.
    assert db_session.execute(select(func.count(Order.id))).scalar_one() == orders_before


def test_preview_rejects_no_cart_and_empty_cart(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    headers = _create_user_headers(client)

    # No active cart -> 404.
    assert client.post("/api/orders/preview", headers=headers).status_code == 404

    # Active cart emptied by removing item -> 422.
    added = _add_item(client, headers, "D9921", 1)
    item_id = added["items"][0]["item_id"]
    client.delete(f"/api/cart/items/{item_id}", headers=headers)
    empty_prev = client.post("/api/orders/preview", headers=headers)
    assert empty_prev.status_code == 422
    assert empty_prev.json()["detail"]["code"] == "cart_empty"


def test_preview_revalidates_closed_restaurant_diet_allergen_unknown_and_budget(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)

    # Restaurant closes after item added.
    h_closed = _create_user_headers(client)
    _add_item(client, h_closed, "D9921", 1)
    rest = db_session.get(Restaurant, "R992")
    assert rest is not None
    rest.is_open = False
    db_session.flush()
    r_closed = client.post("/api/orders/preview", headers=h_closed)
    assert r_closed.status_code == 409
    assert r_closed.json()["detail"]["code"] == "restaurant_closed"
    rest.is_open = True
    db_session.flush()

    # Dish becomes incompatible with diet (changed to nonveg).
    h_diet = _create_user_headers(client, diet="veg")
    _add_item(client, h_diet, "D9921", 1)
    dish = db_session.get(Dish, "D9921")
    assert dish is not None
    dish.veg_type = "nonveg"
    db_session.flush()
    assert client.post("/api/orders/preview", headers=h_diet).status_code == 422

    # Dish becomes unknown veg_type -> fails closed.
    dish.veg_type = "unknown_type"
    db_session.flush()
    assert client.post("/api/orders/preview", headers=h_diet).status_code == 422
    dish.veg_type = "veg"
    db_session.flush()

    # Allergen conflict introduced via profile update after cart add.
    h_allergen = _create_user_headers(client, diet="veg", allergens=[])
    _add_item(client, h_allergen, "D9922", 1)
    client.put(
        "/api/users/me/profile", json={"allergens": ["dairy"]}, headers=h_allergen
    )
    r_allergen = client.post("/api/orders/preview", headers=h_allergen)
    assert r_allergen.status_code == 422
    assert r_allergen.json()["detail"]["allergen_conflicts"] == ["dairy"]

    # Budget lowered below cart subtotal.
    h_budget = _create_user_headers(client, budget=1000.0)
    _add_item(client, h_budget, "D9921", 1)
    client.put("/api/users/me/profile", json={"default_budget": 100}, headers=h_budget)
    r_budget = client.post("/api/orders/preview", headers=h_budget)
    assert r_budget.status_code == 422
    assert r_budget.json()["detail"]["code"] == "budget_exceeded"


def test_confirm_ownership_expiry_reuse_version_and_abandoned_cart(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    headers_a = _create_user_headers(client)
    headers_b = _create_user_headers(client)
    _add_item(client, headers_a, "D9921", 1)

    prev = client.post("/api/orders/preview", headers=headers_a).json()
    raw_id = prev["confirmation_id"]
    conf_hash = hash_confirmation_id(raw_id)
    conf = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == conf_hash
        )
    ).scalar_one()

    # Another user cannot use User A's confirmation.
    cross = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_id},
        headers=headers_b,
    )
    assert cross.status_code == 404

    # Expired confirmation rejected.
    orig_expiry = conf.expires_at
    conf.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.flush()
    exp_resp = client.post(
        "/api/orders/confirm", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert exp_resp.status_code == 409
    assert exp_resp.json()["detail"]["code"] == "confirmation_expired"
    conf.expires_at = orig_expiry
    db_session.flush()

    # Already-used confirmation rejected.
    conf.used_at = datetime.now(timezone.utc)
    db_session.flush()
    used_resp = client.post(
        "/api/orders/confirm", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert used_resp.status_code == 409
    assert used_resp.json()["detail"]["code"] == "confirmation_used"
    conf.used_at = None
    db_session.flush()

    # Changed cart version invalidates preview.
    _add_item(client, headers_a, "D9921", 1)
    stale_resp = client.post(
        "/api/orders/confirm", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert stale_resp.status_code == 409
    assert stale_resp.json()["detail"]["code"] == "cart_version_mismatch"

    # Abandoned cart invalidates preview.
    prev2 = client.post("/api/orders/preview", headers=headers_a).json()
    raw_id2 = prev2["confirmation_id"]
    client.delete("/api/cart", headers=headers_a)
    abandoned_resp = client.post(
        "/api/orders/confirm", json={"confirmation_id": raw_id2}, headers=headers_a
    )
    assert abandoned_resp.status_code == 409
    assert abandoned_resp.json()["detail"]["code"] == "cart_inactive"


def test_exact_2000_requires_one_confirmation_and_does_not_place_order(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    headers = _create_user_headers(client, budget=5000.0)
    _add_item(client, headers, "D9923", 2)  # Exactly ₹2,000.00

    orders_before = db_session.execute(select(func.count(Order.id))).scalar_one()

    prev = client.post("/api/orders/preview", headers=headers).json()
    assert Decimal(str(prev["total"])) == Decimal("2000.00")
    assert prev["requires_additional_confirmation"] is False

    # Client-supplied total/user_id are ignored.
    conf_resp = client.post(
        "/api/orders/confirm",
        json={
            "confirmation_id": prev["confirmation_id"],
            "additional_confirmation": False,
            "total": 99999,
            "user_id": str(uuid.uuid4()),
        },
        headers=headers,
    )
    assert conf_resp.status_code == 200
    body = conf_resp.json()
    assert body["status"] == "confirmed"
    assert body["confirmation_complete"] is True
    assert body["order_placed"] is False
    assert body["confirmation_consumed"] is False
    assert body["requires_additional_confirmation"] is False
    assert body["confirmed_at"] is not None
    assert body["additional_confirmed_at"] is None

    # Re-confirming an already confirmed preview fails cleanly.
    reconfirm = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": prev["confirmation_id"]},
        headers=headers,
    )
    assert reconfirm.status_code == 409
    assert reconfirm.json()["detail"]["code"] == "already_confirmed"

    # Confirmation must remain unconsumed and no order row created.
    stored = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash
            == hash_confirmation_id(prev["confirmation_id"])
        )
    ).scalar_one()
    assert stored.used_at is None
    assert db_session.execute(select(func.count(Order.id))).scalar_one() == orders_before


def test_above_2000_requires_genuine_two_step_confirmation(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    headers = _create_user_headers(client, budget=5000.0)
    _add_item(client, headers, "D9924", 1)  # ₹2,000.01

    prev = client.post("/api/orders/preview", headers=headers).json()
    raw_id = prev["confirmation_id"]
    assert Decimal(str(prev["total"])) == Decimal("2000.01")
    assert prev["requires_additional_confirmation"] is True

    # Sending additional_confirmation=true on step 1 MUST NOT bypass two-step approval.
    step1 = client.post(
        "/api/orders/confirm",
        json={
            "confirmation_id": raw_id,
            "additional_confirmation": True,
            "total": 100,  # ignored
        },
        headers=headers,
    )
    assert step1.status_code == 200
    s1 = step1.json()
    assert s1["status"] == "awaiting_additional_confirmation"
    assert s1["confirmation_complete"] is False
    assert s1["confirmed_at"] is not None
    assert s1["additional_confirmed_at"] is None
    assert s1["order_placed"] is False

    # Repeating step 2 without additional_confirmation=true is rejected.
    step2_missing = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_id, "additional_confirmation": False},
        headers=headers,
    )
    assert step2_missing.status_code == 409
    assert step2_missing.json()["detail"]["code"] == "additional_confirmation_required"

    # Separate explicit additional confirmation completes approval (still unconsumed).
    step2 = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_id, "additional_confirmation": True},
        headers=headers,
    )
    assert step2.status_code == 200
    s2 = step2.json()
    assert s2["status"] == "confirmed"
    assert s2["confirmation_complete"] is True
    assert s2["confirmed_at"] is not None
    assert s2["additional_confirmed_at"] is not None
    assert s2["order_placed"] is False
    assert s2["confirmation_consumed"] is False

    stored = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == hash_confirmation_id(raw_id)
        )
    ).scalar_one()
    assert stored.used_at is None

    # Third confirmation attempt rejected.
    step3 = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_id, "additional_confirmation": True},
        headers=headers,
    )
    assert step3.status_code == 409
    assert step3.json()["detail"]["code"] == "already_confirmed"


def test_auth_required_and_failed_confirm_leaves_state_unchanged(
    client: TestClient, db_session: Session
):
    _seed_order_catalog(db_session)
    for url, payload in (
        ("/api/orders/preview", None),
        ("/api/orders/confirm", {"confirmation_id": "abc"}),
    ):
        assert client.post(url, json=payload).status_code == 401
        assert (
            client.post(
                url,
                json=payload,
                headers={"Authorization": "Bearer invalid-jwt"},
            ).status_code
            == 401
        )

    headers = _create_user_headers(client)
    _add_item(client, headers, "D9921", 1)
    assert (
        client.post(
            "/api/orders/confirm", json={"confirmation_id": "   "}, headers=headers
        ).status_code
        == 422
    )
    # Cart untouched after failed operations.
    cart = client.get("/api/cart", headers=headers).json()
    assert cart["cart_version"] == 1
    assert cart["item_count"] == 1
