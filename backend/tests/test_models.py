import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import engine
from app.main import app
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)


EXPECTED_TABLES = {
    "users",
    "user_profiles",
    "restaurants",
    "dishes",
    "carts",
    "cart_items",
    "orders",
    "order_items",
    "order_confirmations",
}


@pytest.fixture()
def db_session():
    """Provide an isolated SQLAlchemy session backed by a rolled-back transaction.

    Guarantees tests never leave rows behind or modify existing database records.
    """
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


def _make_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid.uuid4().hex}@example.com"


def _create_restaurant(session: Session, restaurant_id: str | None = None) -> Restaurant:
    rid = restaurant_id or f"RT-{uuid.uuid4().hex[:8]}"
    restaurant = Restaurant(
        id=rid,
        name="Test Spice Kitchen",
        city="Mumbai",
        cuisine="North Indian",
        description="Untrusted text for testing",
        latitude=19.076,
        longitude=72.8777,
        rating=4.3,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    session.add(restaurant)
    session.flush()
    return restaurant


def _create_dish(
    session: Session,
    restaurant_id: str,
    dish_id: str | None = None,
    *,
    spice_level: int = 2,
    price: Decimal = Decimal("250.00"),
) -> Dish:
    did = dish_id or f"DT-{uuid.uuid4().hex[:8]}"
    dish = Dish(
        id=did,
        restaurant_id=restaurant_id,
        name="Paneer Tikka",
        veg_type="veg",
        jain_friendly=False,
        spice_level=spice_level,
        allergens=[],
        price=price,
        prep_minutes=20,
        rating=4.5,
    )
    session.add(dish)
    session.flush()
    return dish


def _create_user(session: Session, email: str | None = None) -> User:
    user = User(
        email=email or _make_email(),
        password_hash="hashed-password-placeholder",
    )
    session.add(user)
    session.flush()
    return user


def test_migration_creates_all_nine_tables_and_indexes():
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables

    alembic_cfg = Config("alembic.ini")
    script = ScriptDirectory.from_config(alembic_cfg)
    head_revision = script.get_current_head()
    with engine.connect() as conn:
        current_revision = conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert current_revision == head_revision

    dish_indexed_cols = {
        col
        for idx in inspector.get_indexes("dishes")
        for col in (idx.get("column_names") or [])
    }
    assert {"restaurant_id", "veg_type", "price", "jain_friendly"}.issubset(
        dish_indexed_cols
    )


def test_restaurant_and_dish_string_ids_preserved(db_session: Session):
    # Use test-scoped dataset-format IDs; outer transaction rolls back after test.
    r_id = "R999"
    d_id = "D9999"
    restaurant = _create_restaurant(db_session, restaurant_id=r_id)
    dish = _create_dish(db_session, restaurant.id, dish_id=d_id, spice_level=0)

    loaded_restaurant = db_session.get(Restaurant, r_id)
    loaded_dish = db_session.get(Dish, d_id)

    assert loaded_restaurant is not None
    assert loaded_restaurant.id == "R999"
    assert isinstance(loaded_restaurant.id, str)
    assert loaded_dish is not None
    assert loaded_dish.id == "D9999"
    assert isinstance(loaded_dish.id, str)
    assert loaded_dish.restaurant_id == "R999"
    assert loaded_dish.spice_level == 0
    assert loaded_dish.allergens == []


def test_duplicate_user_email_rejected(db_session: Session):
    email = _make_email("dup")
    _create_user(db_session, email=email)

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _create_user(db_session, email=email)


def test_duplicate_user_profile_rejected(db_session: Session):
    user = _create_user(db_session)
    profile1 = UserProfile(user_id=user.id, city="Mumbai")
    db_session.add(profile1)
    db_session.flush()
    assert profile1.diet == "veg"
    assert profile1.allergens == []
    assert profile1.default_budget == Decimal("500.00")

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(UserProfile(user_id=user.id, city="Delhi"))
            db_session.flush()


def test_duplicate_dish_in_same_cart_rejected(db_session: Session):
    user = _create_user(db_session)
    restaurant = _create_restaurant(db_session)
    dish = _create_dish(db_session, restaurant.id)

    cart = Cart(user_id=user.id, restaurant_id=restaurant.id)
    db_session.add(cart)
    db_session.flush()
    assert cart.status == "active"
    assert cart.version == 1

    db_session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=1))
    db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=2))
            db_session.flush()


@pytest.mark.parametrize("bad_qty", [0, -3])
def test_non_positive_cart_item_quantity_rejected(db_session: Session, bad_qty: int):
    user = _create_user(db_session)
    restaurant = _create_restaurant(db_session)
    dish = _create_dish(db_session, restaurant.id)
    cart = Cart(user_id=user.id, restaurant_id=restaurant.id)
    db_session.add(cart)
    db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                CartItem(cart_id=cart.id, dish_id=dish.id, quantity=bad_qty)
            )
            db_session.flush()


@pytest.mark.parametrize("bad_qty", [0, -1])
def test_non_positive_order_item_quantity_rejected(db_session: Session, bad_qty: int):
    user = _create_user(db_session)
    restaurant = _create_restaurant(db_session)
    dish = _create_dish(db_session, restaurant.id)
    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        status="PLACED",
        subtotal=Decimal("250.00"),
        delivery_fee=Decimal("30.00"),
        total=Decimal("280.00"),
    )
    db_session.add(order)
    db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=dish.id,
                    dish_name=dish.name,
                    quantity=bad_qty,
                    unit_price=dish.price,
                    total_price=Decimal("0.00"),
                )
            )
            db_session.flush()


def test_negative_prices_and_invalid_domain_values_rejected(db_session: Session):
    restaurant = _create_restaurant(db_session)
    user = _create_user(db_session)

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _create_dish(db_session, restaurant.id, price=Decimal("-10.00"))

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                UserProfile(user_id=user.id, city="Pune", default_budget=Decimal("-1"))
            )
            db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(UserProfile(user_id=user.id, city="Pune", diet="keto"))
            db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Order(
                    user_id=user.id,
                    restaurant_id=restaurant.id,
                    status="UNKNOWN_STATUS",
                    subtotal=Decimal("100.00"),
                    delivery_fee=Decimal("0.00"),
                    total=Decimal("100.00"),
                )
            )
            db_session.flush()

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _create_dish(db_session, restaurant.id, spice_level=6)

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Restaurant(
                    id=f"RB-{uuid.uuid4().hex[:6]}",
                    name="Bad Band",
                    city="Delhi",
                    cuisine="Indian",
                    price_band=4,
                    is_open=True,
                )
            )
            db_session.flush()


def test_foreign_keys_and_historical_order_protection(db_session: Session):
    # Nonexistent FK rejected.
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            _create_dish(db_session, f"MISSING-{uuid.uuid4().hex[:6]}")

    user = _create_user(db_session)
    restaurant = _create_restaurant(db_session)
    dish = _create_dish(db_session, restaurant.id)

    cart = Cart(user_id=user.id, restaurant_id=restaurant.id)
    db_session.add(cart)
    db_session.flush()
    db_session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=2))
    db_session.flush()

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        status="PLACED",
        subtotal=Decimal("500.00"),
        delivery_fee=Decimal("40.00"),
        total=Decimal("540.00"),
        delivery_address="123 MG Road",
    )
    db_session.add(order)
    db_session.flush()
    order_item = OrderItem(
        order_id=order.id,
        dish_id=dish.id,
        dish_name="Paneer Tikka Snapshot",
        quantity=2,
        unit_price=Decimal("250.00"),
        total_price=Decimal("500.00"),
    )
    db_session.add(order_item)
    db_session.flush()

    # Deleting a cart cascades to its cart items.
    cart_id = cart.id
    db_session.execute(text("DELETE FROM carts WHERE id = :id"), {"id": cart_id})
    assert (
        db_session.execute(
            select(CartItem).where(CartItem.cart_id == cart_id)
        ).fetchall()
        == []
    )

    # Deleting a user or restaurant with historical orders must be restricted.
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("DELETE FROM users WHERE id = :id"), {"id": user.id}
            )

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.execute(
                text("DELETE FROM restaurants WHERE id = :id"), {"id": restaurant.id}
            )

    # Deleting a dish nullifies order_items.dish_id while keeping snapshots.
    order_item_id = order_item.id
    db_session.execute(text("DELETE FROM dishes WHERE id = :id"), {"id": dish.id})
    db_session.expire_all()
    preserved = db_session.get(OrderItem, order_item_id)
    assert preserved is not None
    assert preserved.dish_id is None
    assert preserved.dish_name == "Paneer Tikka Snapshot"
    assert preserved.unit_price == Decimal("250.00")
    assert preserved.total_price == Decimal("500.00")


def test_order_confirmation_unique_hash_and_timestamps(db_session: Session):
    user = _create_user(db_session)
    restaurant = _create_restaurant(db_session)
    cart = Cart(user_id=user.id, restaurant_id=restaurant.id, version=2)
    db_session.add(cart)
    db_session.flush()

    conf_hash = f"sha256-{uuid.uuid4().hex}"
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        confirmation_hash=conf_hash,
        expires_at=expires,
    )
    db_session.add(confirmation)
    db_session.flush()

    assert confirmation.used_at is None
    assert confirmation.created_at is not None
    assert confirmation.expires_at.tzinfo is not None

    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                OrderConfirmation(
                    user_id=user.id,
                    cart_id=cart.id,
                    cart_version=cart.version,
                    confirmation_hash=conf_hash,
                    expires_at=expires,
                )
            )
            db_session.flush()


def test_existing_fastapi_endpoints_preserved():
    client = TestClient(app)
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "running"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"
