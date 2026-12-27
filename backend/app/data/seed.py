"""Idempotent dataset ingestion pipeline for Twiggy Genie.

Usage (from backend/):
    python -m app.data.seed

Imports:
    - restaurants.json (120 restaurants, IDs R001-R120)
    - dishes.json (3,000 dishes, IDs D0001-D3000)

Notes:
    - intents.json (40 evaluation intents) is intentionally NOT imported into DB tables.
    - Restaurant descriptions are preserved verbatim as untrusted data.
    - Empty allergen arrays are normalized to [] and do NOT represent medically
      verified allergen-free status.
    - spice_level=0 is preserved verbatim.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Sequence

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.data import DISHES_PATH, INTENTS_PATH, RESTAURANTS_PATH
from app.models.dish import Dish
from app.models.restaurant import Restaurant

EXPECTED_RESTAURANT_COUNT = 120
EXPECTED_DISH_COUNT = 3000
EXPECTED_DISHES_PER_RESTAURANT = 25
EXPECTED_INTENT_COUNT = 40
EXPECTED_CITIES = frozenset(
    {"Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"}
)

REQUIRED_RESTAURANT_FIELDS = frozenset(
    {
        "id",
        "name",
        "city",
        "cuisine",
        "description",
        "lat",
        "lng",
        "rating",
        "open_hours",
        "is_open",
        "price_band",
    }
)

REQUIRED_DISH_FIELDS = frozenset(
    {
        "id",
        "restaurant_id",
        "name",
        "veg_type",
        "jain_friendly",
        "spice_level",
        "allergens",
        "price",
        "prep_minutes",
        "rating",
    }
)

DEFAULT_BATCH_SIZE = 250


@dataclass
class UpsertStats:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0


@dataclass
class SeedReport:
    restaurants: UpsertStats = field(default_factory=UpsertStats)
    dishes: UpsertStats = field(default_factory=UpsertStats)
    intents_count: int = 0
    validation_summary: dict[str, Any] = field(default_factory=dict)


def normalize_allergens(raw: Any) -> list[str]:
    """Normalize allergen values to a list of clean lowercase strings.

    IMPORTANT: An empty list [] does NOT mean a dish is medically verified
    allergen-free.
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError(f"Expected allergens to be a list or None, got {type(raw).__name__}")

    normalized: list[str] = []
    seen: set[str] = set()
    for entry in raw:
        if not isinstance(entry, str):
            raise ValueError(
                f"Expected allergen entries to be strings, got {type(entry).__name__}"
            )
        cleaned = entry.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return normalized


def _require_fields(
    record: dict[str, Any], required: frozenset[str], label: str, index: int
) -> None:
    if not isinstance(record, dict):
        raise ValueError(f"{label}[{index}] must be a JSON object")
    missing = sorted(required - record.keys())
    if missing:
        raise ValueError(f"{label}[{index}] is missing required fields: {missing}")


def _to_decimal_price(value: Any, dish_id: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise ValueError(f"Dish {dish_id} has invalid price: {value!r}")
    try:
        price = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Dish {dish_id} has invalid price: {value!r}") from exc
    if price < 0:
        raise ValueError(f"Dish {dish_id} has negative price: {price}")
    return price


def load_json_array(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Required dataset file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"Expected a JSON array in {path}, got {type(raw).__name__}")
    return raw


def parse_restaurants(raw_records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and map restaurant JSON records to Restaurant model columns."""
    mapped: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, rec in enumerate(raw_records):
        _require_fields(rec, REQUIRED_RESTAURANT_FIELDS, "restaurants", idx)
        rid = rec["id"]
        if not isinstance(rid, str) or not rid.strip():
            raise ValueError(f"restaurants[{idx}] has invalid id: {rid!r}")
        if rid in seen_ids:
            raise ValueError(f"Duplicate restaurant id in source data: {rid}")
        seen_ids.add(rid)

        price_band = rec["price_band"]
        if not isinstance(price_band, int) or isinstance(price_band, bool) or not (1 <= price_band <= 3):
            raise ValueError(f"Restaurant {rid} has invalid price_band: {price_band!r}")

        rating = rec["rating"]
        if rating is not None and not (0 <= float(rating) <= 5):
            raise ValueError(f"Restaurant {rid} has invalid rating: {rating!r}")

        is_open = rec["is_open"]
        if not isinstance(is_open, bool):
            raise ValueError(f"Restaurant {rid} has non-boolean is_open: {is_open!r}")

        mapped.append(
            {
                "id": rid,
                "name": str(rec["name"]),
                "city": str(rec["city"]),
                "cuisine": str(rec["cuisine"]),
                # Preserved verbatim as untrusted data.
                "description": rec["description"],
                "latitude": float(rec["lat"]) if rec["lat"] is not None else None,
                "longitude": float(rec["lng"]) if rec["lng"] is not None else None,
                "rating": float(rating) if rating is not None else None,
                "open_hours": rec["open_hours"],
                "is_open": is_open,
                "price_band": price_band,
            }
        )

    return mapped


def parse_dishes(
    raw_records: Sequence[dict[str, Any]],
    valid_restaurant_ids: set[str],
) -> list[dict[str, Any]]:
    """Validate and map dish JSON records to Dish model columns."""
    mapped: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, rec in enumerate(raw_records):
        _require_fields(rec, REQUIRED_DISH_FIELDS, "dishes", idx)
        did = rec["id"]
        if not isinstance(did, str) or not did.strip():
            raise ValueError(f"dishes[{idx}] has invalid id: {did!r}")
        if did in seen_ids:
            raise ValueError(f"Duplicate dish id in source data: {did}")
        seen_ids.add(did)

        restaurant_id = rec["restaurant_id"]
        if restaurant_id not in valid_restaurant_ids:
            raise ValueError(
                f"Dish {did} references unknown restaurant_id: {restaurant_id!r}"
            )

        jain_friendly = rec["jain_friendly"]
        if not isinstance(jain_friendly, bool):
            raise ValueError(
                f"Dish {did} has non-boolean jain_friendly: {jain_friendly!r}"
            )

        spice_level = rec["spice_level"]
        if (
            not isinstance(spice_level, int)
            or isinstance(spice_level, bool)
            or not (0 <= spice_level <= 5)
        ):
            raise ValueError(f"Dish {did} has invalid spice_level: {spice_level!r}")

        prep_minutes = rec["prep_minutes"]
        if (
            not isinstance(prep_minutes, int)
            or isinstance(prep_minutes, bool)
            or prep_minutes < 0
        ):
            raise ValueError(f"Dish {did} has invalid prep_minutes: {prep_minutes!r}")

        rating = rec["rating"]
        if rating is not None and not (0 <= float(rating) <= 5):
            raise ValueError(f"Dish {did} has invalid rating: {rating!r}")

        mapped.append(
            {
                "id": did,
                "restaurant_id": restaurant_id,
                "name": str(rec["name"]),
                "veg_type": str(rec["veg_type"]),
                "jain_friendly": jain_friendly,
                # Preserves spice_level=0 explicitly.
                "spice_level": spice_level,
                # Empty list does NOT imply medically verified allergen-free.
                "allergens": normalize_allergens(rec["allergens"]),
                "price": _to_decimal_price(rec["price"], did),
                "prep_minutes": prep_minutes,
                "rating": float(rating) if rating is not None else None,
            }
        )

    return mapped


def validate_source_counts(
    restaurants: Sequence[dict[str, Any]],
    dishes: Sequence[dict[str, Any]],
    intents_count: int | None = None,
) -> None:
    """Enforce expected dataset record counts and structural invariants."""
    if len(restaurants) != EXPECTED_RESTAURANT_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_RESTAURANT_COUNT} restaurants, found {len(restaurants)}"
        )
    if len(dishes) != EXPECTED_DISH_COUNT:
        raise ValueError(f"Expected {EXPECTED_DISH_COUNT} dishes, found {len(dishes)}")

    cities = {r["city"] for r in restaurants}
    if cities != EXPECTED_CITIES:
        raise ValueError(
            f"Expected cities {sorted(EXPECTED_CITIES)}, found {sorted(cities)}"
        )

    counts_per_restaurant = Counter(d["restaurant_id"] for d in dishes)
    if set(counts_per_restaurant.keys()) != {r["id"] for r in restaurants}:
        raise ValueError("Dish restaurant_id set does not match restaurant IDs")
    bad_counts = {
        rid: cnt
        for rid, cnt in counts_per_restaurant.items()
        if cnt != EXPECTED_DISHES_PER_RESTAURANT
    }
    if bad_counts:
        raise ValueError(
            f"Expected {EXPECTED_DISHES_PER_RESTAURANT} dishes per restaurant; mismatches: {bad_counts}"
        )

    if intents_count is not None and intents_count != EXPECTED_INTENT_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_INTENT_COUNT} intents in intents.json, found {intents_count}"
        )


def _iter_batches(items: Sequence[dict[str, Any]], batch_size: int):
    for start in range(0, len(items), batch_size):
        yield items[start : start + batch_size]


def upsert_restaurants(
    session: Session,
    rows: Sequence[dict[str, Any]],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> UpsertStats:
    """Batch-upsert restaurants using PostgreSQL ON CONFLICT DO UPDATE."""
    stats = UpsertStats()
    table = Restaurant.__table__
    update_cols = [c.name for c in table.columns if c.name != "id"]

    for batch in _iter_batches(rows, batch_size):
        stmt = pg_insert(table).values(list(batch))
        changed_predicate = or_(
            *[table.c[col].is_distinct_from(stmt.excluded[col]) for col in update_cols]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={col: stmt.excluded[col] for col in update_cols},
            where=changed_predicate,
        ).returning(text("(xmax = 0) AS inserted"))

        results = session.execute(stmt).all()
        batch_inserted = sum(1 for row in results if row[0])
        batch_updated = len(results) - batch_inserted
        stats.inserted += batch_inserted
        stats.updated += batch_updated
        stats.unchanged += len(batch) - len(results)

    return stats


def upsert_dishes(
    session: Session,
    rows: Sequence[dict[str, Any]],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> UpsertStats:
    """Batch-upsert dishes using PostgreSQL ON CONFLICT DO UPDATE."""
    stats = UpsertStats()
    table = Dish.__table__
    update_cols = [c.name for c in table.columns if c.name != "id"]

    for batch in _iter_batches(rows, batch_size):
        stmt = pg_insert(table).values(list(batch))
        changed_predicate = or_(
            *[table.c[col].is_distinct_from(stmt.excluded[col]) for col in update_cols]
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={col: stmt.excluded[col] for col in update_cols},
            where=changed_predicate,
        ).returning(text("(xmax = 0) AS inserted"))

        results = session.execute(stmt).all()
        batch_inserted = sum(1 for row in results if row[0])
        batch_updated = len(results) - batch_inserted
        stats.inserted += batch_inserted
        stats.updated += batch_updated
        stats.unchanged += len(batch) - len(results)

    return stats


def _float_equal(a: float | None, b: float | None, tol: float = 1e-6) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(a - b) <= tol


def validate_imported_data(
    session: Session,
    source_restaurants: Sequence[dict[str, Any]],
    source_dishes: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Validate database contents and compare every record against source files."""
    db_restaurants = session.execute(select(Restaurant)).scalars().all()
    db_dishes = session.execute(select(Dish)).scalars().all()

    restaurant_count = len(db_restaurants)
    dish_count = len(db_dishes)
    if restaurant_count != EXPECTED_RESTAURANT_COUNT:
        raise ValueError(
            f"DB restaurant count mismatch: expected {EXPECTED_RESTAURANT_COUNT}, got {restaurant_count}"
        )
    if dish_count != EXPECTED_DISH_COUNT:
        raise ValueError(
            f"DB dish count mismatch: expected {EXPECTED_DISH_COUNT}, got {dish_count}"
        )

    db_rest_by_id = {r.id: r for r in db_restaurants}
    db_dish_by_id = {d.id: d for d in db_dishes}

    if len(db_rest_by_id) != restaurant_count:
        raise ValueError("Duplicate restaurant IDs detected in DB")
    if len(db_dish_by_id) != dish_count:
        raise ValueError("Duplicate dish IDs detected in DB")

    # Orphan check (defensive even with FK constraint).
    orphan_count = session.execute(
        select(func.count(Dish.id)).where(
            ~Dish.restaurant_id.in_(select(Restaurant.id))
        )
    ).scalar_one()
    if orphan_count != 0:
        raise ValueError(f"Found {orphan_count} orphan dish references in DB")

    db_cities = {r.city for r in db_restaurants}
    if db_cities != EXPECTED_CITIES:
        raise ValueError(
            f"DB cities mismatch: expected {sorted(EXPECTED_CITIES)}, got {sorted(db_cities)}"
        )

    counts_per_restaurant = Counter(d.restaurant_id for d in db_dishes)
    if any(c != EXPECTED_DISHES_PER_RESTAURANT for c in counts_per_restaurant.values()):
        raise ValueError("Not every restaurant has exactly 25 dishes in DB")

    # Compare every restaurant row against source.
    expected_rest_ids = {r["id"] for r in source_restaurants}
    if set(db_rest_by_id.keys()) != expected_rest_ids:
        raise ValueError("DB restaurant IDs do not match source restaurant IDs")

    for src in source_restaurants:
        row = db_rest_by_id[src["id"]]
        if (
            row.name != src["name"]
            or row.city != src["city"]
            or row.cuisine != src["cuisine"]
            or row.description != src["description"]
            or not _float_equal(row.latitude, src["latitude"])
            or not _float_equal(row.longitude, src["longitude"])
            or not _float_equal(row.rating, src["rating"])
            or row.open_hours != src["open_hours"]
            or row.is_open != src["is_open"]
            or row.price_band != src["price_band"]
        ):
            raise ValueError(f"DB restaurant {src['id']} does not match source record")

    # Compare every dish row against source and check allergen JSON arrays.
    expected_dish_ids = {d["id"] for d in source_dishes}
    if set(db_dish_by_id.keys()) != expected_dish_ids:
        raise ValueError("DB dish IDs do not match source dish IDs")

    spice_zero_count = 0
    empty_allergen_count = 0
    for src in source_dishes:
        row = db_dish_by_id[src["id"]]
        if not isinstance(row.allergens, list) or not all(
            isinstance(a, str) for a in row.allergens
        ):
            raise ValueError(f"DB dish {src['id']} has invalid allergens JSON array")
        if row.spice_level == 0:
            spice_zero_count += 1
        if len(row.allergens) == 0:
            empty_allergen_count += 1
        if (
            row.restaurant_id != src["restaurant_id"]
            or row.name != src["name"]
            or row.veg_type != src["veg_type"]
            or row.jain_friendly != src["jain_friendly"]
            or row.spice_level != src["spice_level"]
            or row.allergens != src["allergens"]
            or row.price != src["price"]
            or row.prep_minutes != src["prep_minutes"]
            or not _float_equal(row.rating, src["rating"])
        ):
            raise ValueError(f"DB dish {src['id']} does not match source record")

    source_spice_zero_count = sum(1 for d in source_dishes if d["spice_level"] == 0)
    if spice_zero_count != source_spice_zero_count:
        raise ValueError(
            f"spice_level=0 count mismatch: expected {source_spice_zero_count}, got {spice_zero_count}"
        )

    return {
        "restaurants": restaurant_count,
        "dishes": dish_count,
        "cities": sorted(db_cities),
        "dishes_per_restaurant": EXPECTED_DISHES_PER_RESTAURANT,
        "orphan_dishes": orphan_count,
        "spice_level_zero_dishes": spice_zero_count,
        "empty_allergen_dishes": empty_allergen_count,
        "source_match": True,
    }


def run_seed(
    *,
    restaurants_path: Path = RESTAURANTS_PATH,
    dishes_path: Path = DISHES_PATH,
    intents_path: Path = INTENTS_PATH,
    batch_size: int = DEFAULT_BATCH_SIZE,
    session: Session | None = None,
) -> SeedReport:
    """Load, validate, upsert, and verify dataset files inside a single transaction."""
    raw_restaurants = load_json_array(restaurants_path)
    raw_dishes = load_json_array(dishes_path)
    raw_intents = load_json_array(intents_path)

    restaurants = parse_restaurants(raw_restaurants)
    restaurant_ids = {r["id"] for r in restaurants}
    dishes = parse_dishes(raw_dishes, restaurant_ids)
    validate_source_counts(restaurants, dishes, intents_count=len(raw_intents))

    report = SeedReport(intents_count=len(raw_intents))

    owns_session = session is None
    db = session or SessionLocal()
    try:
        # Import restaurants first, dishes second, within one transaction.
        report.restaurants = upsert_restaurants(db, restaurants, batch_size=batch_size)
        report.dishes = upsert_dishes(db, dishes, batch_size=batch_size)
        report.validation_summary = validate_imported_data(db, restaurants, dishes)
        if owns_session:
            db.commit()
        else:
            db.flush()
    except Exception:
        if owns_session:
            db.rollback()
        raise
    finally:
        if owns_session:
            db.close()

    return report


def main() -> int:
    try:
        report = run_seed()
    except Exception as exc:
        print(f"Dataset ingestion FAILED: {exc}", file=sys.stderr)
        return 1

    print("Dataset ingestion SUCCEEDED")
    print(
        f"Restaurants: inserted={report.restaurants.inserted}, "
        f"updated={report.restaurants.updated}, "
        f"unchanged={report.restaurants.unchanged}"
    )
    print(
        f"Dishes: inserted={report.dishes.inserted}, "
        f"updated={report.dishes.updated}, "
        f"unchanged={report.dishes.unchanged}"
    )
    print(
        f"Intents verified (not imported to DB): {report.intents_count} "
        f"({INTENTS_PATH})"
    )
    print(f"Validation summary: {json.dumps(report.validation_summary, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
