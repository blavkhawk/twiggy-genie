"""Centralized delivery ETA estimation service.

Combines restaurant preparation time with distance-based travel time when both
restaurant and user coordinates are available, and falls back to a documented
average travel estimate when coordinates are missing.

All ETA values are estimates — never delivery guarantees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from app.core.config import settings

EARTH_RADIUS_KM = 6371.0

ETA_COORDS_NOTE = (
    "Estimated delivery time based on restaurant preparation time and "
    "geographic distance. Not a guaranteed delivery time."
)
ETA_FALLBACK_NOTE = (
    "Estimated delivery time based on restaurant preparation time and a "
    "default average travel time because coordinates are unavailable. "
    "No exact distance is assumed, and this is not a guaranteed delivery time."
)


@dataclass(frozen=True)
class DeliveryEtaEstimate:
    """Structured ETA estimate returned by discovery and future order services."""

    estimated_eta_mins: int
    prep_time_mins: int
    travel_time_mins: int
    buffer_mins: int
    distance_km: float | None
    eta_basis: Literal["distance_and_prep", "fallback_no_coordinates"]
    is_estimate: bool
    note: str


def haversine_distance_km(
    lat1: float, lng1: float, lat2: float, lng2: float
) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.asin(math.sqrt(a))
    return EARTH_RADIUS_KM * c


def calculate_delivery_eta(
    prep_time_mins: int | float | None,
    restaurant_lat: float | None,
    restaurant_lng: float | None,
    user_lat: float | None,
    user_lng: float | None,
    *,
    speed_kmph: float | None = None,
    fallback_travel_mins: int | None = None,
    fallback_prep_mins: int | None = None,
    buffer_mins: int | None = None,
) -> DeliveryEtaEstimate:
    """Calculate an estimated delivery ETA without inventing missing distances."""
    avg_speed = (
        settings.DEFAULT_DELIVERY_SPEED_KMPH if speed_kmph is None else speed_kmph
    )
    if avg_speed <= 0:
        raise ValueError("Delivery speed must be positive")

    travel_fallback = (
        settings.DEFAULT_TRAVEL_TIME_FALLBACK_MINS
        if fallback_travel_mins is None
        else fallback_travel_mins
    )
    prep_fallback = (
        settings.DEFAULT_PREP_TIME_FALLBACK_MINS
        if fallback_prep_mins is None
        else fallback_prep_mins
    )
    buf_mins = (
        settings.DEFAULT_DELIVERY_BUFFER_MINS if buffer_mins is None else buffer_mins
    )

    prep_mins = (
        prep_fallback
        if prep_time_mins is None
        else max(0, int(round(float(prep_time_mins))))
    )

    has_coords = (
        restaurant_lat is not None
        and restaurant_lng is not None
        and user_lat is not None
        and user_lng is not None
    )

    if has_coords:
        raw_distance = haversine_distance_km(
            restaurant_lat, restaurant_lng, user_lat, user_lng
        )
        distance_km = round(raw_distance, 2)
        travel_mins = (
            0
            if raw_distance == 0
            else max(1, int(math.ceil((raw_distance / avg_speed) * 60.0)))
        )
        return DeliveryEtaEstimate(
            estimated_eta_mins=prep_mins + travel_mins + buf_mins,
            prep_time_mins=prep_mins,
            travel_time_mins=travel_mins,
            buffer_mins=buf_mins,
            distance_km=distance_km,
            eta_basis="distance_and_prep",
            is_estimate=True,
            note=ETA_COORDS_NOTE,
        )

    return DeliveryEtaEstimate(
        estimated_eta_mins=prep_mins + travel_fallback + buf_mins,
        prep_time_mins=prep_mins,
        travel_time_mins=travel_fallback,
        buffer_mins=buf_mins,
        distance_km=None,
        eta_basis="fallback_no_coordinates",
        is_estimate=True,
        note=ETA_FALLBACK_NOTE,
    )
