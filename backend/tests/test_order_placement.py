import threading
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, engine, get_db
from app.core.security import hash_password
from app.main import app
from app.models.cart import Cart
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order, OrderItem
from app.models.restaurant import Restaurant
from app.models.user import User, UserProfile
from app.services.cart_service import add_cart_item
from app.services.order_service import (
    OrderConflictError,
    confirm_order_preview,
    create_order_preview,
    hash_confirmation_id,
    place_order,
)
from app.services.order_status_service import (
    InvalidOrderTransitionError,
    get_next_order_status,
    transition_order_status,
    validate_status_transition,
)

TEST_JWT_SECRET = "test-order-placement-signing-secret-32-plus-chars!"


def _unique_email(prefix: str = "place") -> str:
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
    address: str | None = "42 MG Road, Mumbai",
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
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    if address is not None:
        upd = client.put(
            "/api/users/me/profile", json={"address": address}, headers=headers
        )
        assert upd.status_code == 200
    return headers


def _seed_placement_catalog(db_session: Session) -> None:
    db_session.add(
        Restaurant(
            id="R991",
            name="Placement Test Kitchen",
            city="Mumbai",
            cuisine="North Indian",
            description="Untrusted text",
            latitude=19.076,
            longitude=72.8777,
            rating=4.7,
            open_hours="10:00-23:00",
            is_open=True,
            price_band=2,
        )
    )
    db_session.flush()
    db_session.add_all(
        [
            Dish(
                id="D9911",
                restaurant_id="R991",
                name="Classic Veg Meal",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=Decimal("400.00"),
                prep_minutes=15,
                rating=4.6,
            ),
            Dish(
                id="D9912",
                restaurant_id="R991",
                name="Paneer Butter Masala",
                veg_type="veg",
                jain_friendly=False,
                spice_level=2,
                allergens=["dairy"],
                price=Decimal("300.00"),
                prep_minutes=20,
                rating=4.8,
            ),
            Dish(
                id="D9913",
                restaurant_id="R991",
                name="Exact 1000 Dish",
                veg_type="veg",
                jain_friendly=True,
                spice_level=0,
                allergens=[],
                price=Decimal("1000.00"),
                prep_minutes=15,
                rating=4.7,
            ),
            Dish(
                id="D9914",
                restaurant_id="R991",
                name="Grand Feast 2000.01",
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


def _preview_and_confirm(
    client: TestClient,
    headers: dict[str, str],
    *,
    high_value: bool = False,
) -> str:
    prev = client.post("/api/orders/preview", headers=headers)
    assert prev.status_code == 200
    raw_id = prev.json()["confirmation_id"]
    c1 = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_id, "additional_confirmation": False},
        headers=headers,
    )
    assert c1.status_code == 200
    if high_value:
        c2 = client.post(
            "/api/orders/confirm",
            json={"confirmation_id": raw_id, "additional_confirmation": True},
            headers=headers,
        )
        assert c2.status_code == 200
    return raw_id


def test_place_order_success_snapshots_consumption_and_price_immutability(
    client: TestClient, db_session: Session
):
    _seed_placement_catalog(db_session)
    headers = _create_user_headers(client, address="101 Linking Road")
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 2}, headers=headers
    )
    client.post(
        "/api/cart/items", json={"dish_id": "D9912", "quantity": 1}, headers=headers
    )
    raw_id = _preview_and_confirm(client, headers)

    placed = client.post(
        "/api/orders/place",
        json={"confirmation_id": raw_id, "total": 1, "user_id": str(uuid.uuid4())},
        headers=headers,
    )
    assert placed.status_code == 201
    order_body = placed.json()
    order_id = uuid.UUID(order_body["id"])

    assert order_body["status"] == "PLACED"
    assert order_body["delivery_address"] == "101 Linking Road"
    assert Decimal(str(order_body["subtotal"])) == Decimal("1100.00")
    assert Decimal(str(order_body["delivery_fee"])) == Decimal("0.00")
    assert Decimal(str(order_body["total"])) == Decimal("1100.00")
    assert order_body["item_count"] == 2
    assert order_body["total_quantity"] == 3

    # Confirmation is consumed (used_at set).
    conf = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == hash_confirmation_id(raw_id)
        )
    ).scalar_one()
    assert conf.used_at is not None

    # Cart is checked out and empty on subsequent GET /api/cart.
    cart = db_session.get(Cart, conf.cart_id)
    assert cart is not None and cart.status == "checked_out"
    assert client.get("/api/cart", headers=headers).json()["status"] == "empty"

    # Duplicate placement using same confirmation is rejected without second order.
    dup = client.post(
        "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "confirmation_used"
    assert dup.json()["detail"]["order_id"] == str(order_id)
    assert (
        db_session.execute(
            select(func.count(Order.id)).where(Order.confirmation_id == conf.id)
        ).scalar_one()
        == 1
    )

    # Future dish price & name mutations must NOT alter historical OrderItem snapshots.
    dish = db_session.get(Dish, "D9911")
    assert dish is not None
    dish.price = Decimal("999.00")
    dish.name = "Renamed Dish"
    db_session.flush()

    fetched = client.get(f"/api/orders/{order_id}", headers=headers)
    assert fetched.status_code == 200
    assert Decimal(str(fetched.json()["subtotal"])) == Decimal("1100.00")
    snap = next(i for i in fetched.json()["items"] if i["dish_id"] == "D9911")
    assert snap["dish_name"] == "Classic Veg Meal"
    assert Decimal(str(snap["unit_price"])) == Decimal("400.00")
    assert Decimal(str(snap["total_price"])) == Decimal("800.00")


def test_place_order_confirmation_guards(client: TestClient, db_session: Session):
    _seed_placement_catalog(db_session)
    headers_a = _create_user_headers(client)
    headers_b = _create_user_headers(client)
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=headers_a
    )

    # Incorrect confirmation ID -> 404.
    assert (
        client.post(
            "/api/orders/place",
            json={"confirmation_id": "does-not-exist"},
            headers=headers_a,
        ).status_code
        == 404
    )

    prev = client.post("/api/orders/preview", headers=headers_a).json()
    raw_id = prev["confirmation_id"]
    conf = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == hash_confirmation_id(raw_id)
        )
    ).scalar_one()

    # Cross-user confirmation -> 404.
    assert (
        client.post(
            "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers_b
        ).status_code
        == 404
    )

    # Missing first confirmation -> 409.
    unconfirmed = client.post(
        "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["detail"]["code"] == "confirmation_incomplete"

    # Expired confirmation -> 409.
    orig_exp = conf.expires_at
    conf.confirmed_at = datetime.now(timezone.utc)
    conf.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.flush()
    expired = client.post(
        "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert expired.status_code == 409
    assert expired.json()["detail"]["code"] == "confirmation_expired"
    conf.expires_at = orig_exp
    db_session.flush()

    # Changed live subtotal (dish price changed after preview) -> 409.
    conf.confirmed_at = datetime.now(timezone.utc)
    dish = db_session.get(Dish, "D9911")
    assert dish is not None
    orig_price = dish.price
    dish.price = Decimal("410.00")
    db_session.flush()
    price_changed = client.post(
        "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert price_changed.status_code == 409
    assert price_changed.json()["detail"]["code"] == "preview_total_changed"
    dish.price = orig_price
    db_session.flush()

    # Changed cart version -> 409.
    conf.confirmed_at = datetime.now(timezone.utc)
    db_session.flush()
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=headers_a
    )
    stale = client.post(
        "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers_a
    )
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "cart_version_mismatch"


def test_place_order_high_value_thresholds(client: TestClient, db_session: Session):
    _seed_placement_catalog(db_session)

    # Exact ₹2,000.00 -> one confirmation suffices.
    h_exact = _create_user_headers(client, budget=5000.0)
    client.post(
        "/api/cart/items", json={"dish_id": "D9913", "quantity": 2}, headers=h_exact
    )
    raw_exact = _preview_and_confirm(client, h_exact, high_value=False)
    placed_exact = client.post(
        "/api/orders/place", json={"confirmation_id": raw_exact}, headers=h_exact
    )
    assert placed_exact.status_code == 201
    assert Decimal(str(placed_exact.json()["total"])) == Decimal("2000.00")

    # ₹2,000.01 -> missing additional confirmation rejected, both confirmations succeed.
    h_hv = _create_user_headers(client, budget=5000.0)
    client.post(
        "/api/cart/items", json={"dish_id": "D9914", "quantity": 1}, headers=h_hv
    )
    prev_hv = client.post("/api/orders/preview", headers=h_hv).json()
    raw_hv = prev_hv["confirmation_id"]
    c1 = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_hv, "additional_confirmation": False},
        headers=h_hv,
    )
    assert c1.status_code == 200
    assert c1.json()["confirmation_complete"] is False

    missing_add = client.post(
        "/api/orders/place", json={"confirmation_id": raw_hv}, headers=h_hv
    )
    assert missing_add.status_code == 409
    assert missing_add.json()["detail"]["code"] == "additional_confirmation_required"

    c2 = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": raw_hv, "additional_confirmation": True},
        headers=h_hv,
    )
    assert c2.status_code == 200
    placed_hv = client.post(
        "/api/orders/place", json={"confirmation_id": raw_hv}, headers=h_hv
    )
    assert placed_hv.status_code == 201
    assert Decimal(str(placed_hv.json()["total"])) == Decimal("2000.01")


def test_place_order_revalidates_closed_budget_diet_allergen_and_unknown(
    client: TestClient, db_session: Session
):
    _seed_placement_catalog(db_session)

    # Closed restaurant rejected.
    h_closed = _create_user_headers(client)
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=h_closed
    )
    raw_closed = _preview_and_confirm(client, h_closed)
    rest = db_session.get(Restaurant, "R991")
    assert rest is not None
    rest.is_open = False
    db_session.flush()
    assert (
        client.post(
            "/api/orders/place", json={"confirmation_id": raw_closed}, headers=h_closed
        ).status_code
        == 409
    )
    rest.is_open = True
    db_session.flush()

    # Budget lowered below preview total rejected.
    h_budget = _create_user_headers(client, budget=1000.0)
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=h_budget
    )
    raw_budget = _preview_and_confirm(client, h_budget)
    client.put("/api/users/me/profile", json={"default_budget": 100}, headers=h_budget)
    assert (
        client.post(
            "/api/orders/place", json={"confirmation_id": raw_budget}, headers=h_budget
        ).status_code
        == 422
    )

    # Dietary incompatibility & unknown veg_type rejected.
    h_diet = _create_user_headers(client, diet="veg")
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=h_diet
    )
    raw_diet = _preview_and_confirm(client, h_diet)
    dish = db_session.get(Dish, "D9911")
    assert dish is not None
    dish.veg_type = "nonveg"
    db_session.flush()
    assert (
        client.post(
            "/api/orders/place", json={"confirmation_id": raw_diet}, headers=h_diet
        ).status_code
        == 422
    )
    dish.veg_type = "unknown_type"
    db_session.flush()
    assert (
        client.post(
            "/api/orders/place", json={"confirmation_id": raw_diet}, headers=h_diet
        ).status_code
        == 422
    )
    dish.veg_type = "veg"
    db_session.flush()

    # Allergen conflict introduced after confirm rejected.
    h_allergen = _create_user_headers(client, diet="veg", allergens=[])
    client.post(
        "/api/cart/items", json={"dish_id": "D9912", "quantity": 1}, headers=h_allergen
    )
    raw_allergen = _preview_and_confirm(client, h_allergen)
    client.put(
        "/api/users/me/profile", json={"allergens": ["dairy"]}, headers=h_allergen
    )
    assert (
        client.post(
            "/api/orders/place",
            json={"confirmation_id": raw_allergen},
            headers=h_allergen,
        ).status_code
        == 422
    )


def test_order_history_detail_ownership_pagination_and_auth(
    client: TestClient, db_session: Session
):
    _seed_placement_catalog(db_session)
    h_a = _create_user_headers(client)
    h_b = _create_user_headers(client)

    placed_ids = []
    for _ in range(3):
        client.post(
            "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=h_a
        )
        raw = _preview_and_confirm(client, h_a)
        resp = client.post(
            "/api/orders/place", json={"confirmation_id": raw}, headers=h_a
        )
        assert resp.status_code == 201
        placed_ids.append(resp.json()["id"])

    # Pagination works and returns strictly User A's orders.
    p1 = client.get("/api/orders", params={"limit": 2, "offset": 0}, headers=h_a)
    p2 = client.get("/api/orders", params={"limit": 2, "offset": 2}, headers=h_a)
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["total"] == 3
    assert len(p1.json()["items"]) == 2
    assert len(p2.json()["items"]) == 1

    # User B sees empty order history and 404 on User A's order ID.
    assert client.get("/api/orders", headers=h_b).json()["total"] == 0
    assert client.get(f"/api/orders/{placed_ids[0]}", headers=h_b).status_code == 404

    # Missing & invalid auth rejected on all Stage 4.5 endpoints.
    for method, url, kwargs in (
        (client.post, "/api/orders/place", {"json": {"confirmation_id": "x"}}),
        (client.get, "/api/orders", {}),
        (client.get, f"/api/orders/{placed_ids[0]}", {}),
    ):
        assert method(url, **kwargs).status_code == 401
        assert (
            method(url, headers={"Authorization": "Bearer bad-jwt"}, **kwargs).status_code
            == 401
        )


def test_order_status_lifecycle_transitions_and_terminal_delivered(
    db_session: Session,
):
    _seed_placement_catalog(db_session)
    user = User(
        email=_unique_email("status"),
        password_hash="placeholder-hash",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    order = Order(
        user_id=user.id,
        restaurant_id="R991",
        status="PLACED",
        subtotal=Decimal("400.00"),
        delivery_fee=Decimal("0.00"),
        total=Decimal("400.00"),
    )
    db_session.add(order)
    db_session.flush()

    # Invalid skip and backward transitions rejected.
    with pytest.raises(InvalidOrderTransitionError):
        validate_status_transition("PLACED", "DELIVERED")
    with pytest.raises(InvalidOrderTransitionError):
        validate_status_transition("PREPARING", "ACCEPTED")

    for target in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        assert get_next_order_status(order.status) == target
        transition_order_status(db_session, order, target, commit=False)
        assert order.status == target

    # DELIVERED is terminal.
    assert get_next_order_status("DELIVERED") is None
    with pytest.raises(InvalidOrderTransitionError):
        transition_order_status(db_session, order, "PLACED", commit=False)
    with pytest.raises(InvalidOrderTransitionError):
        transition_order_status(db_session, order, "CANCELLED", commit=False)


def test_db_failure_rolls_back_order_items_cart_and_confirmation(
    client: TestClient, db_session: Session
):
    _seed_placement_catalog(db_session)
    headers = _create_user_headers(client)
    client.post(
        "/api/cart/items", json={"dish_id": "D9911", "quantity": 1}, headers=headers
    )
    raw_id = _preview_and_confirm(client, headers)
    conf_hash = hash_confirmation_id(raw_id)
    conf_before = db_session.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.confirmation_hash == conf_hash
        )
    ).scalar_one()
    cart_id = conf_before.cart_id
    orders_before = db_session.execute(select(func.count(Order.id))).scalar_one()

    with patch.object(
        db_session,
        "commit",
        side_effect=SQLAlchemyError("INSERT INTO orders FAILED"),
    ):
        resp = client.post(
            "/api/orders/place", json={"confirmation_id": raw_id}, headers=headers
        )

    assert resp.status_code == 500
    assert "INSERT INTO" not in resp.json()["detail"]

    db_session.expire_all()
    assert db_session.execute(select(func.count(Order.id))).scalar_one() == orders_before
    assert db_session.get(OrderConfirmation, conf_before.id).used_at is None
    assert db_session.get(Cart, cart_id).status == "active"


def test_concurrent_placement_creates_at_most_one_order():
    """Verify real PostgreSQL row locks + unique confirmation_id prevent duplicates."""
    user_id = uuid.uuid4()
    setup_db = SessionLocal()
    try:
        user = User(
            id=user_id,
            email=_unique_email("concplace"),
            password_hash=hash_password("StrongPassword!123"),
            is_active=True,
        )
        setup_db.add(user)
        setup_db.flush()
        setup_db.add(
            UserProfile(
                user_id=user_id,
                city="Bengaluru",
                address="12 Indiranagar",
                diet="veg",
                allergens=[],
                default_budget=Decimal("2000.00"),
            )
        )
        setup_db.commit()

        add_cart_item(setup_db, user, dish_id="D0001", quantity=1)
        prev = create_order_preview(setup_db, user)
        confirm_order_preview(
            setup_db, user, confirmation_id=prev.confirmation_id
        )
        raw_id = prev.confirmation_id

        barrier = threading.Barrier(2)
        successes: list[str] = []
        conflicts: list[str] = []
        unexpected: list[Exception] = []

        def _worker():
            worker_db = SessionLocal()
            try:
                worker_user = worker_db.execute(
                    select(User).where(User.id == user_id)
                ).scalar_one()
                barrier.wait()
                order = place_order(worker_db, worker_user, confirmation_id=raw_id)
                successes.append(str(order.id))
            except OrderConflictError as exc:
                worker_db.rollback()
                conflicts.append(exc.code)
            except Exception as exc:  # pragma: no cover
                worker_db.rollback()
                unexpected.append(exc)
            finally:
                worker_db.close()

        t1 = threading.Thread(target=_worker)
        t2 = threading.Thread(target=_worker)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not unexpected, f"Unexpected errors: {unexpected}"
        assert len(successes) == 1
        assert conflicts == ["confirmation_used"]
    finally:
        # Remove orders first (RESTRICT FK on users), then user (cascades rest).
        cleanup_db = SessionLocal()
        try:
            cleanup_db.execute(delete(Order).where(Order.user_id == user_id))
            cleanup_db.execute(delete(User).where(User.id == user_id))
            cleanup_db.commit()
        finally:
            cleanup_db.close()
        setup_db.close()
