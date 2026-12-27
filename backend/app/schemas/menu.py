"""Pydantic schemas for restaurant menu retrieval and canonical dish details."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

MenuSortOption = Literal["rating", "price", "price_desc", "prep_time"]
DishVegType = Literal["veg", "egg", "nonveg"]


class DishEligibilitySchema(BaseModel):
    allowed: bool
    diet_compatible: bool
    allergen_conflicts: list[str]
    allergens_unverified: bool
    reasons: list[str]
    warnings: list[str]


class DishResponse(BaseModel):
    """Structured canonical dish response.

    Note: The supplied dataset does not include dish-level `category`,
    `description`, or `popularity` fields; they remain `None` rather than
    being fabricated. Always identify dishes by canonical `id`.
    """

    id: str
    restaurant_id: str
    name: str
    description: str | None = None
    description_untrusted: bool = True
    category: str | None = None
    price: Decimal
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    allergen_metadata_status: Literal["listed", "unverified_empty"]
    allergens_unverified: bool
    spice_level: int
    prep_minutes: int
    rating: float | None = None
    popularity: float | None = None
    eligibility: DishEligibilitySchema | None = None
    warnings: list[str]


class DishDetailResponse(DishResponse):
    restaurant_name: str
    restaurant_city: str
    restaurant_cuisine: str
    restaurant_is_open: bool
    restaurant_availability_status: Literal["open", "closed"]
    restaurant_description_untrusted: bool = True


class MenuRestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str | None = None
    description_untrusted: bool = True
    is_open: bool
    availability_status: Literal["open", "closed"]


class MenuResponse(BaseModel):
    restaurant: MenuRestaurantSummary
    items: list[DishResponse]
    total: int
    limit: int
    offset: int
    personalized_filtering_applied: bool
    applied_diet: str | None = None
    applied_allergens: list[str]
    filtering_note: str
    excluded_by_profile_count: int = 0
    filter_note: str | None = None
