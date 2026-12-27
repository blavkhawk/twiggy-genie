import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.eta_service import calculate_delivery_eta, haversine_distance_km

TEST_JWT_SECRET = "test-restaurant-route-signing-secret-32-plus-chars!"


def _unique_email(prefix: str = "rest") -> str:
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


def _create_user_with_token(
    client: TestClient,
    *,
    city: str = "Mumbai",
    diet: str = "veg",
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": _unique_email(),
            "password": "StrongPassword!123",
            "city": city,
            "diet": diet,
            "allergens": [],
            "default_budget": 500,
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    if latitude is not None or longitude is not None:
        upd = client.put(
            "/api/users/me/profile",
            json={"latitude": latitude, "longitude": longitude},
            headers=headers,
        )
        assert upd.status_code == 200
    return headers


def test_list_restaurants_default_pagination_and_unauthenticated_access(
    client: TestClient,
):
    resp = client.get("/api/restaurants")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 120
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert body["applied_city"] is None
    assert body["city_source"] == "none"
    assert len(body["items"]) == 20
    first = body["items"][0]
    assert first["description_untrusted"] is True
    assert first["eta"]["is_estimate"] is True
    assert first["eta"]["distance_km"] is None
    assert first["eta"]["eta_basis"] == "fallback_no_coordinates"


def test_city_filtering_case_insensitive(client: TestClient):
    r_exact = client.get("/api/restaurants", params={"city": "Mumbai", "limit": 50})
    r_case = client.get("/api/restaurants", params={"city": "  mUmBaI  ", "limit": 50})

    assert r_exact.status_code == 200
    assert r_case.status_code == 200
    assert r_exact.json()["total"] == 20
    assert r_case.json()["total"] == 20
    assert r_case.json()["city_source"] == "query"
    assert [i["id"] for i in r_exact.json()["items"]] == [
        i["id"] for i in r_case.json()["items"]
    ]
    assert all(i["city"] == "Mumbai" for i in r_case.json()["items"])


def test_cuisine_filtering_case_insensitive(client: TestClient):
    resp = client.get(
        "/api/restaurants", params={"cuisine": "south indian", "limit": 50}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] > 0
    assert all(i["cuisine"].lower() == "south indian" for i in body["items"])


def test_veg_only_filtering_strict_pure_veg(client: TestClient, db_session: Session):
    # Real 120-restaurant dataset has 0 pure-veg restaurants (every restaurant has egg/nonveg).
    baseline = client.get("/api/restaurants", params={"veg_only": True})
    assert baseline.status_code == 200
    assert baseline.json()["total"] == 0

    # Add an isolated pure-veg restaurant inside the rolled-back transaction.
    pure_veg_rest = Restaurant(
        id="R997",
        name="Pure Sattvik Kitchen",
        city="Pune",
        cuisine="South Indian",
        description="Pure veg test restaurant",
        latitude=18.5204,
        longitude=73.8567,
        rating=4.9,
        open_hours="09:00-22:00",
        is_open=True,
        price_band=1,
    )
    veg_dish = Dish(
        id="D9997",
        restaurant_id="R997",
        name="Plain Idli",
        veg_type="veg",
        jain_friendly=True,
        spice_level=0,
        allergens=[],
        price=Decimal("100.00"),
        prep_minutes=12,
        rating=4.8,
    )
    db_session.add(pure_veg_rest)
    db_session.flush()
    db_session.add(veg_dish)
    db_session.flush()

    filtered = client.get(
        "/api/restaurants", params={"veg_only": True, "city": "Pune"}
    )
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert [i["id"] for i in items] == ["R997"]
    assert items[0]["is_pure_veg"] is True
    assert items[0]["has_veg_options"] is True


def test_min_rating_and_max_price_band_filters(client: TestClient):
    r_rating = client.get(
        "/api/restaurants", params={"min_rating": 4.5, "limit": 50}
    )
    assert r_rating.status_code == 200
    assert r_rating.json()["total"] > 0
    assert all(i["rating"] >= 4.5 for i in r_rating.json()["items"])

    r_price = client.get(
        "/api/restaurants", params={"max_price_band": 1, "limit": 50}
    )
    assert r_price.status_code == 200
    assert r_price.json()["total"] == 29
    assert all(i["price_band"] <= 1 for i in r_price.json()["items"])


def test_sorting_by_rating_price_and_eta(client: TestClient):
    r_rating = client.get(
        "/api/restaurants", params={"city": "Bengaluru", "sort_by": "rating", "limit": 20}
    )
    ratings = [i["rating"] for i in r_rating.json()["items"]]
    assert ratings == sorted(ratings, reverse=True)

    r_price = client.get(
        "/api/restaurants", params={"city": "Bengaluru", "sort_by": "price", "limit": 20}
    )
    prices = [i["price_band"] for i in r_price.json()["items"]]
    assert prices == sorted(prices)

    headers = _create_user_with_token(
        client, city="Bengaluru", latitude=12.9716, longitude=77.5946
    )
    r_eta = client.get(
        "/api/restaurants",
        params={"sort_by": "eta", "limit": 20},
        headers=headers,
    )
    assert r_eta.status_code == 200
    etas = [i["eta"]["estimated_eta_mins"] for i in r_eta.json()["items"]]
    assert etas == sorted(etas)
    assert all(
        i["eta"]["eta_basis"] == "distance_and_prep" for i in r_eta.json()["items"]
    )


def test_pagination_limit_and_offset(client: TestClient):
    page1 = client.get(
        "/api/restaurants", params={"city": "Delhi", "limit": 5, "offset": 0}
    )
    page2 = client.get(
        "/api/restaurants", params={"city": "Delhi", "limit": 5, "offset": 5}
    )
    assert page1.status_code == 200
    assert page2.status_code == 200
    assert page1.json()["total"] == 20
    ids1 = [i["id"] for i in page1.json()["items"]]
    ids2 = [i["id"] for i in page2.json()["items"]]
    assert len(ids1) == 5
    assert len(ids2) == 5
    assert set(ids1).isdisjoint(set(ids2))


def test_restaurant_detail_and_not_found(client: TestClient):
    detail = client.get("/api/restaurants/R001")
    assert detail.status_code == 200
    body = detail.json()
    assert body["id"] == "R001"
    assert body["city"] == "Bengaluru"
    assert body["dish_count"] == 25
    assert body["description_untrusted"] is True
    assert body["availability_status"] == "open"
    assert body["is_open"] is True
    assert "latitude" in body and "longitude" in body
    assert "veg_dish_count" in body and "jain_dish_count" in body
    assert body["eta"]["is_estimate"] is True

    missing = client.get("/api/restaurants/R99999")
    assert missing.status_code == 404


def test_authenticated_default_city_and_explicit_override(client: TestClient):
    headers = _create_user_with_token(client, city="Chennai", diet="jain")

    # Profile default city applied when omitted; diet does not hide restaurants.
    default_resp = client.get("/api/restaurants", headers=headers)
    assert default_resp.status_code == 200
    default_body = default_resp.json()
    assert default_body["applied_city"] == "Chennai"
    assert default_body["city_source"] == "profile"
    assert default_body["total"] == 20
    assert all(i["city"] == "Chennai" for i in default_body["items"])

    # Explicit city overrides profile default.
    override_resp = client.get(
        "/api/restaurants", params={"city": "Hyderabad"}, headers=headers
    )
    assert override_resp.status_code == 200
    override_body = override_resp.json()
    assert override_body["applied_city"] == "Hyderabad"
    assert override_body["city_source"] == "query"
    assert override_body["total"] == 20
    assert all(i["city"] == "Hyderabad" for i in override_body["items"])


def test_eta_calculation_with_and_without_coordinates():
    dist = haversine_distance_km(19.0760, 72.8777, 19.1136, 72.8697)
    assert 4.0 < dist < 4.5

    est_coords = calculate_delivery_eta(
        prep_time_mins=15,
        restaurant_lat=19.0760,
        restaurant_lng=72.8777,
        user_lat=19.1136,
        user_lng=72.8697,
        speed_kmph=25.0,
        buffer_mins=5,
    )
    assert est_coords.eta_basis == "distance_and_prep"
    assert est_coords.distance_km == round(dist, 2)
    assert est_coords.prep_time_mins == 15
    assert est_coords.travel_time_mins > 0
    assert est_coords.estimated_eta_mins == (
        est_coords.prep_time_mins + est_coords.travel_time_mins + 5
    )
    assert est_coords.is_estimate is True
    assert "not a guaranteed" in est_coords.note.lower()

    est_fallback = calculate_delivery_eta(
        prep_time_mins=15,
        restaurant_lat=19.0760,
        restaurant_lng=72.8777,
        user_lat=None,
        user_lng=None,
        fallback_travel_mins=18,
        buffer_mins=5,
    )
    assert est_fallback.eta_basis == "fallback_no_coordinates"
    assert est_fallback.distance_km is None
    assert est_fallback.travel_time_mins == 18
    assert est_fallback.estimated_eta_mins == 38
    assert est_fallback.is_estimate is True
    assert "not a guaranteed" in est_fallback.note.lower()


def test_closed_restaurant_availability_represented(client: TestClient):
    # R013 is closed in the supplied dataset (Bengaluru).
    detail = client.get("/api/restaurants/R013")
    assert detail.status_code == 200
    body = detail.json()
    assert body["is_open"] is False
    assert body["availability_status"] == "closed"

    listed = client.get("/api/restaurants", params={"city": "Bengaluru", "limit": 20})
    r013 = next(i for i in listed.json()["items"] if i["id"] == "R013")
    assert r013["is_open"] is False
    assert r013["availability_status"] == "closed"


@pytest.mark.parametrize(
    "params",
    [
        {"min_rating": -0.1},
        {"min_rating": 5.5},
        {"max_price_band": 0},
        {"max_price_band": 4},
        {"sort_by": "invalid"},
        {"limit": 0},
        {"limit": 51},
        {"offset": -1},
        {"city": "   "},
        {"cuisine": "   "},
    ],
)
def test_invalid_query_parameters_return_422(client: TestClient, params: dict):
    resp = client.get("/api/restaurants", params=params)
    assert resp.status_code == 422


def test_no_cross_user_data_leakage_and_invalid_token_rejected(client: TestClient):
    headers_a = _create_user_with_token(client, city="Pune")
    _ = _create_user_with_token(client, city="Delhi")

    # Spoofed user_id query param must not switch context away from User A's profile.
    resp = client.get(
        f"/api/restaurants?user_id={uuid.uuid4()}", headers=headers_a
    )
    assert resp.status_code == 200
    assert resp.json()["applied_city"] == "Pune"
    assert resp.json()["city_source"] == "profile"

    # Invalid bearer token must be rejected strictly instead of falling back.
    bad_auth = client.get(
        "/api/restaurants", headers={"Authorization": "Bearer invalid-jwt"}
    )
    assert bad_auth.status_code == 401
    assert bad_auth.headers.get("www-authenticate") == "Bearer"
