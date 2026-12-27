import threading
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, engine, get_db
from app.core.security import hash_password
from app.main import app
from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User, UserProfile
from app.schemas.cart import MAX_ITEM_QUANTITY
from app.services.cart_service import add_cart_item
from app.services.dietary_service import ALLERGEN_UNVERIFIED_WARNING

TEST_JWT_SECRET = "test-cart-route-signing-secret-with-32-plus-chars!"


def _unique_email(prefix: str = "cart") -> str:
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
    budget: float = 1000.0,
    city: str = "Mumbai",
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": _unique_email(),
            "password": "StrongPassword!123",
            "city": city,
            "diet": diet,
            "allergens": allergens or [],
            "default_budget": budget,
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def _seed_test_catalog(db_session: Session) -> dict[str, str]:
    r_open = Restaurant(
        id="R995",
        name="Cart Open Kitchen",
        city="Mumbai",
        cuisine="North Indian",
        description="Open test kitchen",
        latitude=19.076,
        longitude=72.8777,
        rating=4.6,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    r_other = Restaurant(
        id="R994",
        name="Cart Second Kitchen",
        city="Mumbai",
        cuisine="Chinese",
        description="Second open test kitchen",
        latitude=19.08,
        longitude=72.88,
        rating=4.4,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    r_closed = Restaurant(
        id="R993",
        name="Cart Closed Kitchen",
        city="Mumbai",
        cuisine="Desserts",
        description="Closed test kitchen",
        latitude=19.09,
        longitude=72.89,
        rating=4.2,
        open_hours="10:00-20:00",
        is_open=False,
        price_band=1,
    )
    db_session.add_all([r_open, r_other, r_closed])
    db_session.flush()

    dishes = [
        Dish(
            id="D9951",
            restaurant_id="R995",
            name="Jain Dal",
            veg_type="veg",
            jain_friendly=True,
            spice_level=0,
            allergens=[],
            price=Decimal("200.00"),
            prep_minutes=12,
            rating=4.6,
        ),
        Dish(
            id="D9952",
            restaurant_id="R995",
            name="Paneer Makhani",
            veg_type="veg",
            jain_friendly=False,
            spice_level=2,
            allergens=["dairy"],
            price=Decimal("300.00"),
            prep_minutes=18,
            rating=4.7,
        ),
        Dish(
            id="D9953",
            restaurant_id="R995",
            name="Egg Curry",
            veg_type="egg",
            jain_friendly=False,
            spice_level=3,
            allergens=["egg"],
            price=Decimal("180.00"),
            prep_minutes=15,
            rating=4.4,
        ),
        Dish(
            id="D9954",
            restaurant_id="R995",
            name="Chicken Tikka",
            veg_type="nonveg",
            jain_friendly=False,
            spice_level=3,
            allergens=["dairy"],
            price=Decimal("350.00"),
            prep_minutes=20,
            rating=4.5,
        ),
        Dish(
            id="D9955",
            restaurant_id="R995",
            name="Jain Nut Halwa",
            veg_type="veg",
            jain_friendly=True,
            spice_level=0,
            allergens=["tree_nut"],
            price=Decimal("250.00"),
            prep_minutes=10,
            rating=4.8,
        ),
        Dish(
            id="D9956",
            restaurant_id="R995",
            name="Unknown Type Dish",
            veg_type="mystery",
            jain_friendly=True,
            spice_level=0,
            allergens=[],
            price=Decimal("150.00"),
            prep_minutes=10,
            rating=4.0,
        ),
        Dish(
            id="D9957",
            restaurant_id="R994",
            name="Veg Noodles",
            veg_type="veg",
            jain_friendly=False,
            spice_level=2,
            allergens=["gluten"],
            price=Decimal("190.00"),
            prep_minutes=15,
            rating=4.3,
        ),
        Dish(
            id="D9958",
            restaurant_id="R993",
            name="Closed Cake",
            veg_type="veg",
            jain_friendly=False,
            spice_level=0,
            allergens=["dairy"],
            price=Decimal("150.00"),
            prep_minutes=10,
            rating=4.5,
        ),
    ]
    db_session.add_all(dishes)
    db_session.flush()
    return {"open": "R995", "other": "R994", "closed": "R993"}


def test_empty_cart_and_reads_do_not_change_version(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client)

    empty = client.get("/api/cart", headers=headers)
    assert empty.status_code == 200
    body = empty.json()
    assert body["status"] == "empty"
    assert body["cart_id"] is None
    assert body["cart_version"] is None
    assert body["items"] == []
    assert body["item_count"] == 0
    assert Decimal(str(body["subtotal"])) == Decimal("0.00")
    assert Decimal(str(body["budget"])) == Decimal("1000.00")
    assert Decimal(str(body["remaining_budget"])) == Decimal("1000.00")

    add = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 1}, headers=headers
    )
    assert add.status_code == 200
    v_after_add = add.json()["cart_version"]
    assert v_after_add == 1

    # Multiple reads never bump cart_version.
    for _ in range(2):
        r = client.get("/api/cart", headers=headers)
        assert r.status_code == 200
        assert r.json()["cart_version"] == v_after_add


def test_add_increment_multiple_items_update_remove_clear_and_versioning(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client, diet="veg", budget=1500.0)

    # First add creates cart (version 1) with empty-allergen warning.
    r1 = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 1}, headers=headers
    )
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["cart_version"] == 1
    assert b1["restaurant"]["id"] == "R995"
    assert b1["item_count"] == 1
    assert b1["items"][0]["quantity"] == 1
    assert b1["items"][0]["allergens_unverified"] is True
    assert ALLERGEN_UNVERIFIED_WARNING in b1["warnings"]
    assert Decimal(str(b1["subtotal"])) == Decimal("200.00")

    # Adding same dish again increments quantity without duplicating row (version 2).
    r2 = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 2}, headers=headers
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["cart_version"] == 2
    assert b2["item_count"] == 1
    assert b2["total_quantity"] == 3
    assert Decimal(str(b2["subtotal"])) == Decimal("600.00")
    item1_id = b2["items"][0]["item_id"]

    # Add second distinct dish (version 3).
    r3 = client.post(
        "/api/cart/items", json={"dish_id": "D9952", "quantity": 1}, headers=headers
    )
    assert r3.status_code == 200
    b3 = r3.json()
    assert b3["cart_version"] == 3
    assert b3["item_count"] == 2
    assert Decimal(str(b3["subtotal"])) == Decimal("900.00")
    assert Decimal(str(b3["remaining_budget"])) == Decimal("600.00")

    # Update quantity of first item (version 4).
    r4 = client.patch(
        f"/api/cart/items/{item1_id}", json={"quantity": 2}, headers=headers
    )
    assert r4.status_code == 200
    b4 = r4.json()
    assert b4["cart_version"] == 4
    assert Decimal(str(b4["subtotal"])) == Decimal("700.00")

    # Remove first item (version 5).
    r5 = client.delete(f"/api/cart/items/{item1_id}", headers=headers)
    assert r5.status_code == 200
    b5 = r5.json()
    assert b5["cart_version"] == 5
    assert b5["item_count"] == 1
    assert b5["items"][0]["dish_id"] == "D9952"

    # Clear cart (version 6).
    r6 = client.delete("/api/cart", headers=headers)
    assert r6.status_code == 200
    b6 = r6.json()
    assert b6["cleared"] is True
    assert b6["cart_version"] == 6
    assert b6["item_count"] == 0

    # Clearing again is a safe no-op.
    r7 = client.delete("/api/cart", headers=headers)
    assert r7.status_code == 200
    assert r7.json()["cleared"] is False

    # Cart read now shows empty.
    after = client.get("/api/cart", headers=headers)
    assert after.json()["status"] == "empty"


def test_dietary_allergen_closed_restaurant_and_unknown_veg_type(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)

    veg_headers = _create_user_headers(client, diet="veg")
    jain_headers = _create_user_headers(client, diet="jain", allergens=["tree_nut"])
    egg_headers = _create_user_headers(client, diet="eggetarian")

    # Unknown dish returns 404.
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": "D99999", "quantity": 1},
            headers=veg_headers,
        ).status_code
        == 404
    )

    # Closed restaurant returns 409.
    closed_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D9958", "quantity": 1},
        headers=veg_headers,
    )
    assert closed_resp.status_code == 409
    assert closed_resp.json()["detail"]["code"] == "restaurant_closed"

    # Veg user rejects egg and nonveg.
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": "D9953", "quantity": 1},
            headers=veg_headers,
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": "D9954", "quantity": 1},
            headers=veg_headers,
        ).status_code
        == 422
    )

    # Jain user rejects non-Jain veg (D9952) and allergen-conflicting Jain dish (D9955).
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": "D9952", "quantity": 1},
            headers=jain_headers,
        ).status_code
        == 422
    )
    nut_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D9955", "quantity": 1},
        headers=jain_headers,
    )
    assert nut_resp.status_code == 422
    assert nut_resp.json()["detail"]["allergen_conflicts"] == ["tree_nut"]

    # Unknown veg_type fails closed.
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": "D9956", "quantity": 1},
            headers=egg_headers,
        ).status_code
        == 422
    )

    # Eggetarian allows compatible egg dish.
    egg_ok = client.post(
        "/api/cart/items",
        json={"dish_id": "D9953", "quantity": 1},
        headers=egg_headers,
    )
    assert egg_ok.status_code == 200
    assert egg_ok.json()["items"][0]["dish_id"] == "D9953"


def test_budget_enforcement_and_no_partial_mutation(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client, diet="veg", budget=450.0)

    # Add 1x D9951 (₹200) -> OK (version 1).
    ok = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 1}, headers=headers
    )
    assert ok.status_code == 200
    item_id = ok.json()["items"][0]["item_id"]

    # Attempt to add D9952 (₹300) -> subtotal ₹500 > ₹450 -> rejected 422.
    over_add = client.post(
        "/api/cart/items", json={"dish_id": "D9952", "quantity": 1}, headers=headers
    )
    assert over_add.status_code == 422
    assert over_add.json()["detail"]["code"] == "budget_exceeded"
    assert Decimal(over_add.json()["detail"]["subtotal"]) == Decimal("500.00")
    assert Decimal(over_add.json()["detail"]["budget"]) == Decimal("450.00")

    # Attempt to update D9951 qty to 3 (₹600 > ₹450) -> rejected 422.
    over_upd = client.patch(
        f"/api/cart/items/{item_id}", json={"quantity": 3}, headers=headers
    )
    assert over_upd.status_code == 422
    assert over_upd.json()["detail"]["code"] == "budget_exceeded"

    # Cart remains completely unchanged (still 1x D9951, version 1).
    snapshot = client.get("/api/cart", headers=headers).json()
    assert snapshot["cart_version"] == 1
    assert snapshot["item_count"] == 1
    assert snapshot["items"][0]["quantity"] == 1
    assert Decimal(str(snapshot["subtotal"])) == Decimal("200.00")

    # Client-supplied unit_price/subtotal are ignored; DB price (₹200) is enforced.
    spoof_price = client.post(
        "/api/cart/items",
        json={
            "dish_id": "D9951",
            "quantity": 1,
            "unit_price": 1,
            "subtotal": 1,
        },
        headers=headers,
    )
    assert spoof_price.status_code == 200
    assert Decimal(str(spoof_price.json()["items"][0]["unit_price"])) == Decimal("200.00")
    assert Decimal(str(spoof_price.json()["subtotal"])) == Decimal("400.00")


def test_single_restaurant_rule_rejects_second_restaurant(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client, diet="veg", budget=1000.0)

    r1 = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 1}, headers=headers
    )
    assert r1.status_code == 200

    # Dish from R994 rejected with 409; existing cart preserved untouched.
    r_conflict = client.post(
        "/api/cart/items", json={"dish_id": "D9957", "quantity": 1}, headers=headers
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["detail"]["code"] == "different_restaurant"

    cart = client.get("/api/cart", headers=headers).json()
    assert cart["restaurant"]["id"] == "R995"
    assert cart["item_count"] == 1
    assert cart["cart_version"] == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"dish_id": "   ", "quantity": 1},
        {"dish_id": "D9951", "quantity": 0},
        {"dish_id": "D9951", "quantity": -2},
        {"dish_id": "D9951", "quantity": 1.5},
        {"dish_id": "D9951", "quantity": True},
        {"dish_id": "D9951", "quantity": MAX_ITEM_QUANTITY + 1},
    ],
)
def test_invalid_cart_payloads_rejected_with_422(
    client: TestClient, db_session: Session, payload: dict
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client)
    resp = client.post("/api/cart/items", json=payload, headers=headers)
    assert resp.status_code == 422


def test_remove_and_clear_allowed_after_restaurant_closes(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers = _create_user_headers(client)

    added = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 2}, headers=headers
    )
    assert added.status_code == 200
    item_id = added.json()["items"][0]["item_id"]

    # Restaurant closes after item was added.
    rest = db_session.get(Restaurant, "R995")
    assert rest is not None
    rest.is_open = False
    db_session.flush()

    # Further PATCH rejected with 409.
    upd = client.patch(
        f"/api/cart/items/{item_id}", json={"quantity": 1}, headers=headers
    )
    assert upd.status_code == 409

    # DELETE item and DELETE cart still succeed.
    rem = client.delete(f"/api/cart/items/{item_id}", headers=headers)
    assert rem.status_code == 200
    assert rem.json()["item_count"] == 0

    clr = client.delete("/api/cart", headers=headers)
    assert clr.status_code == 200
    assert clr.json()["cleared"] is True


def test_cross_user_cart_isolation_and_auth_required(
    client: TestClient, db_session: Session
):
    _seed_test_catalog(db_session)
    headers_a = _create_user_headers(client)
    headers_b = _create_user_headers(client)

    add_a = client.post(
        "/api/cart/items", json={"dish_id": "D9951", "quantity": 1}, headers=headers_a
    )
    assert add_a.status_code == 200
    item_a_id = add_a.json()["items"][0]["item_id"]

    # User B sees empty cart and cannot modify or delete User A's item.
    assert client.get("/api/cart", headers=headers_b).json()["status"] == "empty"
    assert (
        client.patch(
            f"/api/cart/items/{item_a_id}", json={"quantity": 2}, headers=headers_b
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/cart/items/{item_a_id}", headers=headers_b).status_code
        == 404
    )

    # Missing and invalid auth rejected with 401.
    for method, url, kwargs in (
        (client.get, "/api/cart", {}),
        (client.post, "/api/cart/items", {"json": {"dish_id": "D9951", "quantity": 1}}),
        (client.patch, f"/api/cart/items/{item_a_id}", {"json": {"quantity": 2}}),
        (client.delete, f"/api/cart/items/{item_a_id}", {}),
        (client.delete, "/api/cart", {}),
    ):
        assert method(url, **kwargs).status_code == 401
        assert (
            method(
                url,
                headers={"Authorization": "Bearer bad-token"},
                **kwargs,
            ).status_code
            == 401
        )


def test_concurrent_first_cart_creation_prevents_duplicates():
    """Verify real PostgreSQL per-user FOR UPDATE lock serializes parallel adds."""
    # D0001 belongs to open restaurant R001 in Bengaluru (veg, price 343).
    user_id = uuid.uuid4()
    setup_db = SessionLocal()
    try:
        user = User(
            id=user_id,
            email=_unique_email("conc"),
            password_hash=hash_password("StrongPassword!123"),
            is_active=True,
        )
        setup_db.add(user)
        setup_db.flush()
        setup_db.add(
            UserProfile(
                user_id=user_id,
                city="Bengaluru",
                diet="veg",
                allergens=[],
                default_budget=Decimal("2000.00"),
            )
        )
        setup_db.commit()

        barrier = threading.Barrier(2)
        errors: list[Exception] = []

        def _worker():
            worker_db = SessionLocal()
            try:
                worker_user = worker_db.execute(
                    select(User).where(User.id == user_id)
                ).scalar_one()
                barrier.wait()
                add_cart_item(worker_db, worker_user, dish_id="D0001", quantity=1)
            except Exception as exc:  # pragma: no cover - asserted below
                worker_db.rollback()
                errors.append(exc)
            finally:
                worker_db.close()

        t1 = threading.Thread(target=_worker)
        t2 = threading.Thread(target=_worker)
        t1.start()
        t2.start()
        t1.join(timeout=30)
        t2.join(timeout=30)

        assert not errors, f"Concurrent cart errors: {errors}"

        verify_db = SessionLocal()
        try:
            active_carts = (
                verify_db.execute(
                    select(Cart).where(Cart.user_id == user_id, Cart.status == "active")
                )
                .scalars()
                .all()
            )
            assert len(active_carts) == 1
            assert active_carts[0].version == 2
            items = (
                verify_db.execute(
                    select(CartItem).where(CartItem.cart_id == active_carts[0].id)
                )
                .scalars()
                .all()
            )
            assert len(items) == 1
            assert items[0].quantity == 2
        finally:
            verify_db.close()
    finally:
        # Clean up only this test's committed user (CASCADE removes profile/cart/items).
        cleanup_db = SessionLocal()
        try:
            cleanup_db.execute(delete(User).where(User.id == user_id))
            cleanup_db.commit()
        finally:
            cleanup_db.close()
        setup_db.close()
