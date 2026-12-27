from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.data import DISHES_PATH, INTENTS_PATH, RESTAURANTS_PATH
from app.data.seed import (
    EXPECTED_CITIES,
    EXPECTED_DISH_COUNT,
    EXPECTED_DISHES_PER_RESTAURANT,
    EXPECTED_INTENT_COUNT,
    EXPECTED_RESTAURANT_COUNT,
    load_json_array,
    normalize_allergens,
    parse_dishes,
    parse_restaurants,
    upsert_dishes,
    upsert_restaurants,
    validate_source_counts,
)
from app.models.dish import Dish
from app.models.restaurant import Restaurant


@pytest.fixture()
def db_session():
    """Provide a rolled-back transaction so tests never modify persisted DB data."""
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


def test_source_files_exist_and_parse_with_expected_counts():
    raw_restaurants = load_json_array(RESTAURANTS_PATH)
    raw_dishes = load_json_array(DISHES_PATH)
    raw_intents = load_json_array(INTENTS_PATH)

    restaurants = parse_restaurants(raw_restaurants)
    dishes = parse_dishes(raw_dishes, {r["id"] for r in restaurants})
    validate_source_counts(restaurants, dishes, intents_count=len(raw_intents))

    assert len(restaurants) == EXPECTED_RESTAURANT_COUNT
    assert len(dishes) == EXPECTED_DISH_COUNT
    assert len(raw_intents) == EXPECTED_INTENT_COUNT
    assert {r["city"] for r in restaurants} == EXPECTED_CITIES
    assert restaurants[0]["id"] == "R001"
    assert restaurants[-1]["id"] == "R120"
    assert dishes[0]["id"] == "D0001"
    assert dishes[-1]["id"] == "D3000"


def test_field_mapping_and_spice_zero_preserved():
    raw_restaurants = [
        {
            "id": "R990",
            "name": "Mapping Test Cafe",
            "city": "Mumbai",
            "cuisine": "South Indian",
            "description": "Plain description",
            "lat": 19.076,
            "lng": 72.8777,
            "rating": 4.4,
            "open_hours": "09:00-22:00",
            "is_open": True,
            "price_band": 2,
        }
    ]
    restaurants = parse_restaurants(raw_restaurants)
    assert restaurants[0]["latitude"] == 19.076
    assert restaurants[0]["longitude"] == 72.8777
    assert "lat" not in restaurants[0]
    assert "lng" not in restaurants[0]

    raw_dishes = [
        {
            "id": "D9990",
            "restaurant_id": "R990",
            "name": "Mild Idli",
            "veg_type": "veg",
            "jain_friendly": True,
            "spice_level": 0,
            "allergens": [],
            "price": 120,
            "prep_minutes": 10,
            "rating": 4.2,
        }
    ]
    dishes = parse_dishes(raw_dishes, {"R990"})
    assert dishes[0]["spice_level"] == 0
    assert dishes[0]["price"] == Decimal("120.00")
    assert dishes[0]["allergens"] == []


def test_allergen_normalization():
    assert normalize_allergens(None) == []
    assert normalize_allergens([]) == []
    assert normalize_allergens([" Dairy ", "PEANUT", "dairy", ""]) == ["dairy", "peanut"]

    with pytest.raises(ValueError):
        normalize_allergens("dairy")  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        normalize_allergens([123])  # type: ignore[list-item]


def test_invalid_restaurant_reference_rejected():
    raw_dishes = [
        {
            "id": "D9991",
            "restaurant_id": "R404",
            "name": "Ghost Dish",
            "veg_type": "veg",
            "jain_friendly": False,
            "spice_level": 1,
            "allergens": [],
            "price": 100,
            "prep_minutes": 15,
            "rating": 4.0,
        }
    ]
    with pytest.raises(ValueError, match="unknown restaurant_id"):
        parse_dishes(raw_dishes, {"R001"})


def test_duplicate_ids_in_source_rejected():
    sample_restaurant = {
        "id": "R991",
        "name": "Dup Cafe",
        "city": "Pune",
        "cuisine": "Fast Food",
        "description": "Desc",
        "lat": 18.5,
        "lng": 73.8,
        "rating": 4.0,
        "open_hours": "10:00-22:00",
        "is_open": True,
        "price_band": 1,
    }
    with pytest.raises(ValueError, match="Duplicate restaurant id"):
        parse_restaurants([sample_restaurant, sample_restaurant])

    sample_dish = {
        "id": "D9992",
        "restaurant_id": "R991",
        "name": "Dup Dish",
        "veg_type": "veg",
        "jain_friendly": False,
        "spice_level": 2,
        "allergens": ["gluten"],
        "price": 150,
        "prep_minutes": 12,
        "rating": 4.1,
    }
    with pytest.raises(ValueError, match="Duplicate dish id"):
        parse_dishes([sample_dish, sample_dish], {"R991"})


def test_idempotent_upsert_insert_unchanged_and_update(db_session: Session):
    rest_rows = parse_restaurants(
        [
            {
                "id": "R998",
                "name": "Idempotent Bistro",
                "city": "Delhi",
                "cuisine": "North Indian",
                "description": "Initial description",
                "lat": 28.6139,
                "lng": 77.209,
                "rating": 4.5,
                "open_hours": "11:00-23:00",
                "is_open": True,
                "price_band": 2,
            }
        ]
    )
    dish_rows = parse_dishes(
        [
            {
                "id": "D9998",
                "restaurant_id": "R998",
                "name": "Dal Makhani",
                "veg_type": "veg",
                "jain_friendly": False,
                "spice_level": 0,
                "allergens": ["dairy"],
                "price": 240,
                "prep_minutes": 20,
                "rating": 4.6,
            }
        ],
        {"R998"},
    )

    # First run inserts both.
    r1 = upsert_restaurants(db_session, rest_rows)
    d1 = upsert_dishes(db_session, dish_rows)
    assert (r1.inserted, r1.updated, r1.unchanged) == (1, 0, 0)
    assert (d1.inserted, d1.updated, d1.unchanged) == (1, 0, 0)

    # Second run with identical data makes zero updates and creates no duplicates.
    r2 = upsert_restaurants(db_session, rest_rows)
    d2 = upsert_dishes(db_session, dish_rows)
    assert (r2.inserted, r2.updated, r2.unchanged) == (0, 0, 1)
    assert (d2.inserted, d2.updated, d2.unchanged) == (0, 0, 1)

    # Third run with a changed price reports exactly one updated dish.
    dish_rows[0]["price"] = Decimal("260.00")
    d3 = upsert_dishes(db_session, dish_rows)
    assert (d3.inserted, d3.updated, d3.unchanged) == (0, 1, 0)

    stored = db_session.execute(select(Dish).where(Dish.id == "D9998")).scalar_one()
    assert stored.price == Decimal("260.00")
    assert stored.spice_level == 0
    assert (
        db_session.execute(
            select(Restaurant).where(Restaurant.id == "R998")
        ).scalar_one().latitude
        == 28.6139
    )


def test_source_per_restaurant_count_validation():
    raw_restaurants = load_json_array(RESTAURANTS_PATH)
    raw_dishes = load_json_array(DISHES_PATH)
    restaurants = parse_restaurants(raw_restaurants)
    dishes = parse_dishes(raw_dishes, {r["id"] for r in restaurants})

    # Dropping one dish must fail validation.
    with pytest.raises(ValueError, match="Expected 3000 dishes"):
        validate_source_counts(restaurants, dishes[:-1])

    # Confirm actual source has exactly 25 dishes per restaurant.
    counts: dict[str, int] = {}
    for d in dishes:
        counts[d["restaurant_id"]] = counts.get(d["restaurant_id"], 0) + 1
    assert all(cnt == EXPECTED_DISHES_PER_RESTAURANT for cnt in counts.values())
