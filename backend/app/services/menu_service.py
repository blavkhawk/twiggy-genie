"""Shared menu retrieval service backed by centralized dietary/allergen rules.

Design notes:
- Reuses `dietary_service` constants and functions as the single source of truth;
  never duplicates dietary mappings or allergen rules.
- Applies restaurant scoping, search, price, `veg_type`, `jain_only`, profile diet,
  profile allergen exclusion, sorting, and pagination at the SQL level so all
  3,000 dishes are never loaded into Python memory.
- Unknown `veg_type` values fail closed (excluded for authenticated profiles and
  only eligible when allowed by `dietary_service.is_diet_compatible`).
- Empty allergen metadata is explicitly flagged as unverified with
  `ALLERGEN_UNVERIFIED_WARNING` — never claimed medically verified allergen-free.
- Dataset descriptions are always flagged as untrusted data.
"""

from __future__ import annotations

from sqlalchemy import and_, false, func, not_, select
from sqlalchemy.orm import Session

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.schemas.menu import (
    DishDetailResponse,
    DishEligibilitySchema,
    DishResponse,
    MenuResponse,
    MenuRestaurantSummary,
    MenuSortOption,
)
from app.services.dietary_service import (
    ALLERGEN_UNVERIFIED_WARNING,
    DIET_ALLOWED_VEG_TYPES,
    DISH_VEG_TYPES,
    evaluate_dish_eligibility,
    has_unverified_allergen_metadata,
    normalize_allergens,
    normalize_diet,
)

_AUTHENTICATED_NOTE = (
    "Menu filtered using your saved profile diet and allergen preferences. "
    "Dishes with empty allergen lists are flagged as unverified metadata."
)
_UNAUTHENTICATED_NOTE = (
    "General menu browsing without an authenticated user profile. "
    "Personalized dietary and allergen safety filtering was NOT applied."
)


def _escape_like_pattern(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_dish_response(
    dish: Dish,
    user_profile: UserProfile | None,
) -> DishResponse:
    unverified = has_unverified_allergen_metadata(dish)
    eligibility_schema: DishEligibilitySchema | None = None
    warnings: list[str] = []

    if user_profile is not None:
        result = evaluate_dish_eligibility(
            dish, user_profile.diet, user_profile.allergens
        )
        eligibility_schema = DishEligibilitySchema(
            allowed=result.allowed,
            diet_compatible=result.diet_compatible,
            allergen_conflicts=list(result.allergen_conflicts),
            allergens_unverified=result.allergens_unverified,
            reasons=list(result.reasons),
            warnings=list(result.warnings),
        )
        warnings.extend(result.warnings)
    elif unverified:
        warnings.append(ALLERGEN_UNVERIFIED_WARNING)

    return DishResponse(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        description=None,
        description_untrusted=True,
        category=None,
        price=dish.price,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        allergens=list(dish.allergens or []),
        allergen_metadata_status="unverified_empty" if unverified else "listed",
        allergens_unverified=unverified,
        spice_level=dish.spice_level,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        popularity=None,
        eligibility=eligibility_schema,
        warnings=warnings,
    )


def _build_profile_sql_filters(user_profile: UserProfile):
    """Translate centralized dietary & allergen rules into SQL predicates."""
    normalized_diet = normalize_diet(user_profile.diet)
    allowed_veg_types = sorted(DIET_ALLOWED_VEG_TYPES[normalized_diet])
    predicates = [func.lower(Dish.veg_type).in_(allowed_veg_types)]

    if normalized_diet == "jain":
        predicates.append(Dish.jain_friendly.is_(True))

    user_allergens = sorted(normalize_allergens(user_profile.allergens))
    if user_allergens:
        allergen_tbl = (
            func.jsonb_array_elements_text(Dish.allergens)
            .table_valued("value")
            .alias("a")
        )
        allergen_elem = (
            select(1)
            .select_from(allergen_tbl)
            .where(func.lower(allergen_tbl.c.value).in_(user_allergens))
            .exists()
        )
        # Keep only dishes with NO listed allergen intersecting the user's list.
        # Uses SQL correlation against Dish.allergens inside jsonb_array_elements_text.
        predicates.append(not_(allergen_elem))

    return predicates, normalized_diet, user_allergens


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    category: str | None = None,
    search: str | None = None,
    veg_type: str | None = None,
    jain_only: bool = False,
    max_price: float | None = None,
    sort_by: MenuSortOption = "rating",
    limit: int = 20,
    offset: int = 0,
    user_profile: UserProfile | None = None,
) -> MenuResponse | None:
    """Return a paginated, filtered menu for a restaurant, or None if missing."""
    restaurant = db.execute(
        select(Restaurant).where(Restaurant.id == restaurant_id)
    ).scalar_one_or_none()
    if restaurant is None:
        return None

    filters = [Dish.restaurant_id == restaurant.id]

    # Always fail closed on unknown veg_type values in the catalog.
    filters.append(func.lower(Dish.veg_type).in_(sorted(DISH_VEG_TYPES)))

    if category is not None:
        # The supplied dataset has no dish-level `category` column. Rather than
        # silently ignoring an explicit category filter, return zero matches.
        filters.append(false())

    if search is not None:
        escaped = _escape_like_pattern(search.strip().lower())
        filters.append(func.lower(Dish.name).like(f"%{escaped}%", escape="\\"))

    if veg_type is not None:
        filters.append(func.lower(Dish.veg_type) == veg_type.strip().lower())

    if jain_only:
        filters.append(Dish.jain_friendly.is_(True))

    if max_price is not None:
        filters.append(Dish.price <= max_price)

    applied_diet: str | None = None
    applied_allergens: list[str] = []
    personalized = user_profile is not None
    base_filters = list(filters)

    if user_profile is not None:
        profile_filters, applied_diet, applied_allergens = _build_profile_sql_filters(
            user_profile
        )
        # Profile filters combine via AND, so query parameters can only narrow
        # results further — never widen or override the user's saved preferences.
        filters.extend(profile_filters)

    total = db.execute(
        select(func.count(Dish.id)).where(and_(*filters))
    ).scalar_one()

    excluded_by_profile_count = 0
    filter_note: str | None = None
    if personalized and int(total) == 0:
        # Count matching dishes excluded solely by saved diet/allergen profile
        # WITHOUT ever exposing excluded dish names, IDs, or prices.
        pre_profile_total = db.execute(
            select(func.count(Dish.id)).where(and_(*base_filters))
        ).scalar_one()
        excluded_by_profile_count = max(0, int(pre_profile_total) - int(total))
        if excluded_by_profile_count > 0:
            restrictions = [f"diet '{applied_diet}'"]
            if applied_allergens:
                restrictions.append(
                    f"allergen exclusion(s) ({', '.join(applied_allergens)})"
                )
            filter_note = (
                f"{excluded_by_profile_count} matching dish(es) were excluded by your "
                f"saved profile {' and '.join(restrictions)}. Excluded dish details are "
                "not returned for safety."
            )

    if sort_by == "price":
        order_clauses = (Dish.price.asc(), Dish.id.asc())
    elif sort_by == "price_desc":
        order_clauses = (Dish.price.desc(), Dish.id.asc())
    elif sort_by == "prep_time":
        order_clauses = (Dish.prep_minutes.asc(), Dish.id.asc())
    else:
        order_clauses = (Dish.rating.desc().nullslast(), Dish.id.asc())

    dishes = (
        db.execute(
            select(Dish)
            .where(and_(*filters))
            .order_by(*order_clauses)
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )

    items = [_build_dish_response(dish, user_profile) for dish in dishes]

    return MenuResponse(
        restaurant=MenuRestaurantSummary(
            id=restaurant.id,
            name=restaurant.name,
            city=restaurant.city,
            cuisine=restaurant.cuisine,
            description=restaurant.description,
            description_untrusted=True,
            is_open=restaurant.is_open,
            availability_status="open" if restaurant.is_open else "closed",
        ),
        items=items,
        total=int(total),
        limit=limit,
        offset=offset,
        personalized_filtering_applied=personalized,
        applied_diet=applied_diet,
        applied_allergens=applied_allergens,
        filtering_note=_AUTHENTICATED_NOTE if personalized else _UNAUTHENTICATED_NOTE,
        excluded_by_profile_count=excluded_by_profile_count,
        filter_note=filter_note,
    )


def get_dish_detail(
    db: Session,
    dish_id: str,
    *,
    user_profile: UserProfile | None = None,
) -> DishDetailResponse | None:
    """Return canonical dish details joined with restaurant status, or None if missing."""
    row = db.execute(
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Dish.id == dish_id)
    ).one_or_none()
    if row is None:
        return None

    dish, restaurant = row
    base = _build_dish_response(dish, user_profile)

    return DishDetailResponse(
        **base.model_dump(),
        restaurant_name=restaurant.name,
        restaurant_city=restaurant.city,
        restaurant_cuisine=restaurant.cuisine,
        restaurant_is_open=restaurant.is_open,
        restaurant_availability_status="open" if restaurant.is_open else "closed",
        restaurant_description_untrusted=True,
    )
