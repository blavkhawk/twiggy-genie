import threading
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, engine, get_db
from app.core.security import hash_password
from app.main import app
from app.models.dish import Dish
from app.models.order import Order, OrderStatusEvent
from app.models.restaurant import Restaurant
from app.models.user import User, UserProfile
from app.services.cart_service import add_cart_item
from app.services.order_service import (
    OrderConflictError,
    cancel_order,
    confirm_order_preview,
    create_order_preview,
    place_order,
    track_order,
)
from app.services.order_status_service import (
    advance_simulated_status,
    get_order_status_events,
)

TEST_JWT_SECRET = "test-order-tracking-signing-secret-32-plus-chars!"


def _unique_email(prefix: str = "track") -> str:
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


def _register_and_headers(
    client: TestClient,
    *,
    latitude: float | None = 19.08,
    longitude: float | None = 72.88,
) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": _unique_email(),
            "password": "StrongPassword!123",
            "city": "Mumbai",
            "diet": "veg",
            "allergens": [],
            "default_budget": 2000,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    if latitude is not None and longitude is not None:
        client.put(
            "/api/users/me/profile",
            json={"latitude": latitude, "longitude": longitude, "address": "10 Marine Dr"},
            headers=headers,
        )
    me = client.get("/api/auth/me", headers=headers).json()
    return me["id"], headers


def _seed_catalog_and_place(
    client: TestClient, db_session: Session, headers: dict[str, str]
) -> uuid.UUID:
    if db_session.get(Restaurant, "R990") is None:
        db_session.add(
            Restaurant(
                id="R990",
                name="Tracking Test Kitchen",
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
        db_session.add(
            Dish(
                id="D9901",
                restaurant_id="R990",
                name="Tracking Dal",
                veg_type="veg",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=Decimal("300.00"),
                prep_minutes=15,
                rating=4.6,
            )
        )
        db_session.flush()

    client.post(
        "/api/cart/items", json={"dish_id": "D9901", "quantity": 1}, headers=headers
    )
    prev = client.post("/api/orders/preview", headers=headers).json()
    client.post(
        "/api/orders/confirm",
        json={"confirmation_id": prev["confirmation_id"]},
        headers=headers,
    )
    placed = client.post(
        "/api/orders/place",
        json={"confirmation_id": prev["confirmation_id"]},
        headers=headers,
    )
    assert placed.status_code == 201
    return uuid.UUID(placed.json()["id"])


def test_track_valid_owned_order_and_initial_placed_history(
    client: TestClient, db_session: Session
):
    _, headers = _register_and_headers(client)
    order_id = _seed_catalog_and_place(client, db_session, headers)

    resp = client.get(f"/api/orders/{order_id}/track", headers=headers)
    assert resp.status_code == 200
    body = resp.json()

    assert body["order_id"] == str(order_id)
    assert body["status"] == "PLACED"
    assert body["next_expected_status"] == "ACCEPTED"
    assert body["is_cancellable"] is True
    assert body["is_simulated"] is True
    assert "not represent real-time" in body["simulation_note"].lower()
    assert body["restaurant"]["id"] == "R990"
    assert len(body["items"]) == 1
    assert body["eta"]["is_estimate"] is True
    assert body["eta"]["eta_basis"] == "distance_and_prep"
    assert body["eta"]["original_estimated_eta_mins"] >= body["eta"]["remaining_estimated_mins"]

    history = body["status_history"]
    assert len(history) == 1
    assert history[0]["previous_status"] is None
    assert history[0]["new_status"] == "PLACED"
    assert history[0]["source"] == "order_placement"


def test_track_and_cancel_ownership_404_and_auth_401(
    client: TestClient, db_session: Session
):
    _, headers_a = _register_and_headers(client)
    _, headers_b = _register_and_headers(client)
    order_id = _seed_catalog_and_place(client, db_session, headers_a)
    unknown_id = uuid.uuid4()

    # Unknown order and another user's order return 404.
    assert client.get(f"/api/orders/{unknown_id}/track", headers=headers_a).status_code == 404
    assert client.get(f"/api/orders/{order_id}/track", headers=headers_b).status_code == 404
    assert client.post(f"/api/orders/{unknown_id}/cancel", headers=headers_a).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers_b).status_code == 404

    # Missing and invalid auth rejected with 401.
    for method, url in (
        (client.get, f"/api/orders/{order_id}/track"),
        (client.post, f"/api/orders/{order_id}/cancel"),
    ):
        assert method(url).status_code == 401
        assert method(url, headers={"Authorization": "Bearer bad-token"}).status_code == 401


def test_deterministic_simulator_progression_idempotency_and_terminal_delivered(
    client: TestClient, db_session: Session
):
    user_id_str, headers = _register_and_headers(client)
    order_id = _seed_catalog_and_place(client, db_session, headers)
    user = db_session.get(User, uuid.UUID(user_id_str))
    order = db_session.get(Order, order_id)
    assert user is not None and order is not None

    placed_at = order.created_at
    if placed_at.tzinfo is None:
        placed_at = placed_at.replace(tzinfo=timezone.utc)

    # +35s -> ACCEPTED
    t_acc = placed_at + timedelta(seconds=settings.ORDER_SIM_ACCEPTED_AFTER_SECONDS + 5)
    r1 = track_order(db_session, user, order_id=order_id, now=t_acc)
    assert r1.status == "ACCEPTED"
    assert r1.next_expected_status == "PREPARING"
    assert r1.is_cancellable is True
    assert [e.new_status for e in r1.status_history] == ["PLACED", "ACCEPTED"]

    # Repeated tracking at same time does NOT duplicate events.
    r1_dup = track_order(db_session, user, order_id=order_id, now=t_acc)
    assert r1_dup.status == "ACCEPTED"
    assert [e.new_status for e in r1_dup.status_history] == ["PLACED", "ACCEPTED"]

    # Earlier clock NEVER moves status backward.
    r_back = track_order(
        db_session, user, order_id=order_id, now=placed_at + timedelta(seconds=5)
    )
    assert r_back.status == "ACCEPTED"
    assert [e.new_status for e in r_back.status_history] == ["PLACED", "ACCEPTED"]

    # Jump past DELIVERED threshold -> records all intermediate transitions in order.
    t_del = placed_at + timedelta(seconds=settings.ORDER_SIM_DELIVERED_AFTER_SECONDS + 60)
    r_del = track_order(db_session, user, order_id=order_id, now=t_del)
    assert r_del.status == "DELIVERED"
    assert r_del.next_expected_status is None
    assert r_del.is_cancellable is False
    assert r_del.eta.remaining_estimated_mins == 0
    assert [e.new_status for e in r_del.status_history] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
    # Verify chronological order.
    timestamps = [e.changed_at for e in r_del.status_history]
    assert timestamps == sorted(timestamps)

    # Further tracking on DELIVERED changes nothing.
    r_del2 = track_order(db_session, user, order_id=order_id, now=t_del + timedelta(hours=1))
    assert r_del2.status == "DELIVERED"
    assert len(r_del2.status_history) == 5


def test_cancellation_policy_across_all_lifecycle_states(
    client: TestClient, db_session: Session
):
    # 1. Cancel from PLACED -> succeeds.
    uid1, h1 = _register_and_headers(client)
    o1 = _seed_catalog_and_place(client, db_session, h1)
    u1 = db_session.get(User, uuid.UUID(uid1))
    ord1 = db_session.get(Order, o1)
    assert u1 is not None and ord1 is not None
    c1 = cancel_order(db_session, u1, order_id=o1, now=ord1.created_at + timedelta(seconds=5))
    assert c1.previous_status == "PLACED"
    assert c1.status == "CANCELLED"
    assert [e.new_status for e in c1.status_history] == ["PLACED", "CANCELLED"]
    assert c1.status_history[-1].source == "user_cancellation"

    # Repeated cancellation rejected safely without duplicating history.
    with pytest.raises(OrderConflictError) as exc_info:
        cancel_order(db_session, u1, order_id=o1, now=ord1.created_at + timedelta(seconds=10))
    assert exc_info.value.code == "already_cancelled"
    assert len(get_order_status_events(db_session, o1)) == 2

    # Tracking a cancelled order keeps it CANCELLED forever.
    tracked_cancelled = track_order(
        db_session,
        u1,
        order_id=o1,
        now=ord1.created_at + timedelta(seconds=settings.ORDER_SIM_DELIVERED_AFTER_SECONDS + 100),
    )
    assert tracked_cancelled.status == "CANCELLED"
    assert tracked_cancelled.next_expected_status is None
    assert tracked_cancelled.is_cancellable is False
    assert tracked_cancelled.eta.remaining_estimated_mins == 0

    # 2. Cancel from ACCEPTED -> succeeds.
    uid2, h2 = _register_and_headers(client)
    o2 = _seed_catalog_and_place(client, db_session, h2)
    u2 = db_session.get(User, uuid.UUID(uid2))
    ord2 = db_session.get(Order, o2)
    assert u2 is not None and ord2 is not None
    c2 = cancel_order(
        db_session,
        u2,
        order_id=o2,
        now=ord2.created_at + timedelta(seconds=settings.ORDER_SIM_ACCEPTED_AFTER_SECONDS + 5),
    )
    assert c2.previous_status == "ACCEPTED"
    assert c2.status == "CANCELLED"
    assert [e.new_status for e in c2.status_history] == ["PLACED", "ACCEPTED", "CANCELLED"]

    # 3. Cancel from PREPARING, OUT_FOR_DELIVERY, DELIVERED -> all rejected.
    for offset_secs, expected_status in (
        (settings.ORDER_SIM_PREPARING_AFTER_SECONDS + 5, "PREPARING"),
        (settings.ORDER_SIM_OUT_FOR_DELIVERY_AFTER_SECONDS + 5, "OUT_FOR_DELIVERY"),
        (settings.ORDER_SIM_DELIVERED_AFTER_SECONDS + 5, "DELIVERED"),
    ):
        uid, hdr = _register_and_headers(client)
        oid = _seed_catalog_and_place(client, db_session, hdr)
        usr = db_session.get(User, uuid.UUID(uid))
        ord_obj = db_session.get(Order, oid)
        assert usr is not None and ord_obj is not None
        with pytest.raises(OrderConflictError) as exc_info:
            cancel_order(
                db_session,
                usr,
                order_id=oid,
                now=ord_obj.created_at + timedelta(seconds=offset_secs),
            )
        assert exc_info.value.code == "cancellation_not_allowed"
        assert exc_info.value.extra["status"] == expected_status
        db_session.expire_all()
        assert db_session.get(Order, oid).status == expected_status


def test_concurrent_tracking_and_cancel_vs_progression_safety():
    """Verify real PostgreSQL row locks + unique (order_id, new_status) prevent races."""
    user_id = uuid.uuid4()
    setup_db = SessionLocal()
    try:
        user = User(
            id=user_id,
            email=_unique_email("conctrack"),
            password_hash=hash_password("StrongPassword!123"),
            is_active=True,
        )
        setup_db.add(user)
        setup_db.flush()
        setup_db.add(
            UserProfile(
                user_id=user_id,
                city="Bengaluru",
                address="99 MG Road",
                diet="veg",
                allergens=[],
                default_budget=Decimal("2000.00"),
            )
        )
        setup_db.commit()

        add_cart_item(setup_db, user, dish_id="D0001", quantity=1)
        prev = create_order_preview(setup_db, user)
        confirm_order_preview(setup_db, user, confirmation_id=prev.confirmation_id)
        order = place_order(setup_db, user, confirmation_id=prev.confirmation_id)
        order_id = order.id
        placed_at = order.created_at
        if placed_at.tzinfo is None:
            placed_at = placed_at.replace(tzinfo=timezone.utc)

        # Part A: two concurrent track calls past ACCEPTED -> no duplicate events.
        t_acc = placed_at + timedelta(seconds=settings.ORDER_SIM_ACCEPTED_AFTER_SECONDS + 5)
        barrier_track = threading.Barrier(2)
        track_errors: list[Exception] = []

        def _track_worker():
            wdb = SessionLocal()
            try:
                wuser = wdb.execute(select(User).where(User.id == user_id)).scalar_one()
                barrier_track.wait()
                track_order(wdb, wuser, order_id=order_id, now=t_acc)
            except Exception as exc:  # pragma: no cover
                wdb.rollback()
                track_errors.append(exc)
            finally:
                wdb.close()

        tt1 = threading.Thread(target=_track_worker)
        tt2 = threading.Thread(target=_track_worker)
        tt1.start()
        tt2.start()
        tt1.join(timeout=30)
        tt2.join(timeout=30)
        assert not track_errors, f"Concurrent tracking errors: {track_errors}"

        verify_db = SessionLocal()
        try:
            events = get_order_status_events(verify_db, order_id)
            assert [e.new_status for e in events] == ["PLACED", "ACCEPTED"]
        finally:
            verify_db.close()

        # Part B: concurrent cancel vs track advancing past PREPARING.
        # Whichever acquires the lock first wins cleanly — never both!
        t_prep = placed_at + timedelta(seconds=settings.ORDER_SIM_PREPARING_AFTER_SECONDS + 5)
        barrier_race = threading.Barrier(2)
        outcomes: list[str] = []
        race_errors: list[Exception] = []

        def _race_track():
            wdb = SessionLocal()
            try:
                wuser = wdb.execute(select(User).where(User.id == user_id)).scalar_one()
                barrier_race.wait()
                res = track_order(wdb, wuser, order_id=order_id, now=t_prep)
                outcomes.append(f"track:{res.status}")
            except Exception as exc:  # pragma: no cover
                wdb.rollback()
                race_errors.append(exc)
            finally:
                wdb.close()

        def _race_cancel():
            wdb = SessionLocal()
            try:
                wuser = wdb.execute(select(User).where(User.id == user_id)).scalar_one()
                barrier_race.wait()
                res = cancel_order(wdb, wuser, order_id=order_id, now=t_prep)
                outcomes.append(f"cancel:{res.status}")
            except OrderConflictError as exc:
                outcomes.append(f"cancel_rejected:{exc.code}")
            except Exception as exc:  # pragma: no cover
                wdb.rollback()
                race_errors.append(exc)
            finally:
                wdb.close()

        tr1 = threading.Thread(target=_race_track)
        tr2 = threading.Thread(target=_race_cancel)
        tr1.start()
        tr2.start()
        tr1.join(timeout=30)
        tr2.join(timeout=30)
        assert not race_errors, f"Race errors: {race_errors}"

        verify_db2 = SessionLocal()
        try:
            final_order = verify_db2.get(Order, order_id)
            assert final_order is not None
            final_statuses = [
                e.new_status for e in get_order_status_events(verify_db2, order_id)
            ]
            # Because cancel_order evaluates elapsed time (t_prep -> PREPARING) under
            # lock, the order MUST end cleanly in PREPARING with cancellation rejected
            # — never CANCELLED after PREPARING!
            assert final_order.status == "PREPARING"
            assert final_statuses == ["PLACED", "ACCEPTED", "PREPARING"]
            assert "cancel_rejected:cancellation_not_allowed" in outcomes
        finally:
            verify_db2.close()
    finally:
        cleanup_db = SessionLocal()
        try:
            cleanup_db.execute(delete(Order).where(Order.user_id == user_id))
            cleanup_db.execute(delete(User).where(User.id == user_id))
            cleanup_db.commit()
        finally:
            cleanup_db.close()
        setup_db.close()
