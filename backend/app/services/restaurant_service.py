"""Shared restaurant discovery service used by REST API and future MCP tools.

Design notes:
- Performs filtering, dish-metadata aggregation, sorting, and pagination in SQL
  (no full-table loading into memory and no N+1 queries).
- `veg_only=True` uses strict pure-vegetarian semantics: restaurants that have
  at least one dish and zero non-`veg` (`egg` or `nonveg`) dishes.
  Note: In the supplied 120-restaurant dataset, 0 restaurants are pure-veg
  (all 120 serve at least one `veg` dish, 13 serve only `veg`/`egg`).
- Restaurants are NOT automatically hidden based on the user's diet; dish-level
  dietary/allergen enforcement happens at menu retrieval and cart/order stages.
- Restaurant descriptions are always marked untrusted (`description_untrusted=True`).
"""

from __future__ import annotations

from typing import Literal

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.schemas.restaurant import (
    RestaurantDetailResponse,
    RestaurantEtaSchema,
    RestaurantListResponse,
    RestaurantSortOption,
    RestaurantSummaryResponse,
)
from app.services.eta_service import EARTH_RADIUS_KM, calculate_delivery_eta


def _build_dish_stats_subquery():
    return (
        select(
            Dish.restaurant_id.label("restaurant_id"),
            func.count(Dish.id).label("dish_count"),
            func.sum(case((func.lower(Dish.veg_type) == "veg", 1), else_=0)).label(
                "veg_dish_count"
            ),
            func.sum(case((func.lower(Dish.veg_type) != "veg", 1), else_=0)).label(
                "non_veg_dish_count"
            ),
            func.sum(case((Dish.jain_friendly.is_(True), 1), else_=0)).label(
                "jain_dish_count"
            ),
            func.avg(Dish.prep_minutes).label("avg_prep_minutes"),
        )
        .group_by(Dish.restaurant_id)
        .subquery()
    )


def _resolve_city_filter(
    explicit_city: str | None, user_profile: UserProfile | None
) -> tuple[str | None, Literal["query", "profile", "none"]]:
    if explicit_city is not None:
        return explicit_city.strip(), "query"
    if user_profile is not None and user_profile.city and user_profile.city.strip():
        return user_profile.city.strip(), "profile"
    return None, "none"


def _build_eta_schema(
    avg_prep_minutes: float | None,
    restaurant: Restaurant,
    user_profile: UserProfile | None,
) -> RestaurantEtaSchema:
    user_lat = user_profile.latitude if user_profile is not None else None
    user_lng = user_profile.longitude if user_profile is not None else None
    estimate = calculate_delivery_eta(
        prep_time_mins=avg_prep_minutes,
        restaurant_lat=restaurant.latitude,
        restaurant_lng=restaurant.longitude,
        user_lat=user_lat,
        user_lng=user_lng,
    )
    return RestaurantEtaSchema(
        estimated_eta_mins=estimate.estimated_eta_mins,
        prep_time_mins=estimate.prep_time_mins,
        travel_time_mins=estimate.travel_time_mins,
        buffer_mins=estimate.buffer_mins,
        distance_km=estimate.distance_km,
        eta_basis=estimate.eta_basis,
        is_estimate=estimate.is_estimate,
        note=estimate.note,
    )


def _to_summary(
    restaurant: Restaurant,
    dish_count: int,
    veg_dish_count: int,
    non_veg_dish_count: int,
    avg_prep_minutes: float | None,
    user_profile: UserProfile | None,
) -> RestaurantSummaryResponse:
    eta = _build_eta_schema(avg_prep_minutes, restaurant, user_profile)
    prep_display = (
        int(round(float(avg_prep_minutes))) if avg_prep_minutes is not None else None
    )
    is_pure_veg = dish_count > 0 and non_veg_dish_count == 0
    return RestaurantSummaryResponse(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=restaurant.description,
        description_untrusted=True,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        availability_status="open" if restaurant.is_open else "closed",
        is_pure_veg=is_pure_veg,
        has_veg_options=veg_dish_count > 0,
        avg_prep_minutes=prep_display,
        eta=eta,
    )


def _build_eta_order_expr(dish_stats, user_profile: UserProfile | None):
    prep_expr = func.coalesce(
        func.round(dish_stats.c.avg_prep_minutes),
        settings.DEFAULT_PREP_TIME_FALLBACK_MINS,
    )
    if (
        user_profile is not None
        and user_profile.latitude is not None
        and user_profile.longitude is not None
    ):
        user_lat = user_profile.latitude
        user_lng = user_profile.longitude
        dlat = func.radians(Restaurant.latitude - user_lat)
        dlng = func.radians(Restaurant.longitude - user_lng)
        haversine_a = func.least(
            1.0,
            func.greatest(
                0.0,
                func.pow(func.sin(dlat / 2.0), 2)
                + func.cos(func.radians(user_lat))
                * func.cos(func.radians(Restaurant.latitude))
                * func.pow(func.sin(dlng / 2.0), 2),
            ),
        )
        distance_km_expr = EARTH_RADIUS_KM * 2.0 * func.asin(func.sqrt(haversine_a))
        travel_expr = case(
            (
                and_(
                    Restaurant.latitude.is_not(None),
                    Restaurant.longitude.is_not(None),
                ),
                func.ceil(
                    (distance_km_expr / settings.DEFAULT_DELIVERY_SPEED_KMPH) * 60.0
                ),
            ),
            else_=settings.DEFAULT_TRAVEL_TIME_FALLBACK_MINS,
        )
    else:
        travel_expr = settings.DEFAULT_TRAVEL_TIME_FALLBACK_MINS

    return prep_expr + travel_expr + settings.DEFAULT_DELIVERY_BUFFER_MINS


def list_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    sort_by: RestaurantSortOption = "rating",
    limit: int = 20,
    offset: int = 0,
    user_profile: UserProfile | None = None,
) -> RestaurantListResponse:
    """Query restaurants with SQL filtering, sorting, aggregation, and pagination."""
    applied_city, city_source = _resolve_city_filter(city, user_profile)
    dish_stats = _build_dish_stats_subquery()

    dish_count_col = func.coalesce(dish_stats.c.dish_count, 0)
    veg_count_col = func.coalesce(dish_stats.c.veg_dish_count, 0)
    non_veg_count_col = func.coalesce(dish_stats.c.non_veg_dish_count, 0)

    filters = []
    if applied_city is not None:
        filters.append(func.lower(Restaurant.city) == applied_city.lower())
    if cuisine is not None:
        filters.append(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if min_rating is not None:
        filters.append(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        filters.append(Restaurant.price_band <= max_price_band)
    if veg_only:
        filters.append(and_(dish_count_col > 0, non_veg_count_col == 0))

    base_from = Restaurant.__table__.outerjoin(
        dish_stats, Restaurant.id == dish_stats.c.restaurant_id
    )

    total = db.execute(
        select(func.count(Restaurant.id)).select_from(base_from).where(*filters)
    ).scalar_one()

    if sort_by == "price":
        order_clauses = (
            Restaurant.price_band.asc(),
            Restaurant.rating.desc().nullslast(),
            Restaurant.id.asc(),
        )
    elif sort_by == "eta":
        eta_expr = _build_eta_order_expr(dish_stats, user_profile)
        order_clauses = (
            eta_expr.asc(),
            Restaurant.rating.desc().nullslast(),
            Restaurant.id.asc(),
        )
    else:
        order_clauses = (
            Restaurant.rating.desc().nullslast(),
            Restaurant.id.asc(),
        )

    stmt = (
        select(
            Restaurant,
            dish_count_col.label("dish_count"),
            veg_count_col.label("veg_dish_count"),
            non_veg_count_col.label("non_veg_dish_count"),
            dish_stats.c.avg_prep_minutes.label("avg_prep_minutes"),
        )
        .select_from(base_from)
        .where(*filters)
        .order_by(*order_clauses)
        .limit(limit)
        .offset(offset)
    )

    rows = db.execute(stmt).all()
    items = [
        _to_summary(
            restaurant=row[0],
            dish_count=int(row[1]),
            veg_dish_count=int(row[2]),
            non_veg_dish_count=int(row[3]),
            avg_prep_minutes=float(row[4]) if row[4] is not None else None,
            user_profile=user_profile,
        )
        for row in rows
    ]

    return RestaurantListResponse(
        items=items,
        total=int(total),
        limit=limit,
        offset=offset,
        applied_city=applied_city,
        city_source=city_source,
    )


def get_restaurant_detail(
    db: Session,
    restaurant_id: str,
    *,
    user_profile: UserProfile | None = None,
) -> RestaurantDetailResponse | None:
    """Return detailed metadata and ETA for a single restaurant, or None if missing."""
    dish_stats = _build_dish_stats_subquery()
    base_from = Restaurant.__table__.outerjoin(
        dish_stats, Restaurant.id == dish_stats.c.restaurant_id
    )

    stmt = (
        select(
            Restaurant,
            func.coalesce(dish_stats.c.dish_count, 0).label("dish_count"),
            func.coalesce(dish_stats.c.veg_dish_count, 0).label("veg_dish_count"),
            func.coalesce(dish_stats.c.non_veg_dish_count, 0).label(
                "non_veg_dish_count"
            ),
            func.coalesce(dish_stats.c.jain_dish_count, 0).label("jain_dish_count"),
            dish_stats.c.avg_prep_minutes.label("avg_prep_minutes"),
        )
        .select_from(base_from)
        .where(Restaurant.id == restaurant_id)
    )

    row = db.execute(stmt).one_or_none()
    if row is None:
        return None

    restaurant = row[0]
    dish_count = int(row[1])
    veg_dish_count = int(row[2])
    non_veg_dish_count = int(row[3])
    jain_dish_count = int(row[4])
    avg_prep = float(row[5]) if row[5] is not None else None

    summary = _to_summary(
        restaurant=restaurant,
        dish_count=dish_count,
        veg_dish_count=veg_dish_count,
        non_veg_dish_count=non_veg_dish_count,
        avg_prep_minutes=avg_prep,
        user_profile=user_profile,
    )

    return RestaurantDetailResponse(
        **summary.model_dump(),
        latitude=restaurant.latitude,
        longitude=restaurant.longitude,
        dish_count=dish_count,
        veg_dish_count=veg_dish_count,
        jain_dish_count=jain_dish_count,
    )
