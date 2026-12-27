"""Pydantic schemas for restaurant discovery and detail responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

RestaurantSortOption = Literal["rating", "price", "eta"]


class RestaurantEtaSchema(BaseModel):
    estimated_eta_mins: int
    prep_time_mins: int
    travel_time_mins: int
    buffer_mins: int
    distance_km: float | None = None
    eta_basis: Literal["distance_and_prep", "fallback_no_coordinates"]
    is_estimate: bool = True
    note: str


class RestaurantSummaryResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str | None = None
    description_untrusted: bool = True
    rating: float | None = None
    price_band: int
    open_hours: str | None = None
    is_open: bool
    availability_status: Literal["open", "closed"]
    is_pure_veg: bool
    has_veg_options: bool
    avg_prep_minutes: int | None = None
    eta: RestaurantEtaSchema


class RestaurantDetailResponse(RestaurantSummaryResponse):
    latitude: float | None = None
    longitude: float | None = None
    dish_count: int
    veg_dish_count: int
    jain_dish_count: int


class RestaurantListResponse(BaseModel):
    items: list[RestaurantSummaryResponse]
    total: int
    limit: int
    offset: int
    applied_city: str | None = None
    city_source: Literal["query", "profile", "none"]
