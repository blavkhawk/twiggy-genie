"""Restaurant discovery API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_optional_current_user
from app.models.user import User, UserProfile
from app.schemas.restaurant import (
    RestaurantDetailResponse,
    RestaurantListResponse,
    RestaurantSortOption,
)
from app.services.restaurant_service import get_restaurant_detail, list_restaurants

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


def _load_profile(db: Session, current_user: User | None) -> UserProfile | None:
    if current_user is None:
        return None
    return db.execute(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).scalar_one_or_none()


@router.get("", response_model=RestaurantListResponse)
def discover_restaurants(
    city: str | None = Query(default=None, max_length=100),
    cuisine: str | None = Query(default=None, max_length=100),
    veg_only: bool = Query(default=False),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_price_band: int | None = Query(default=None, ge=1, le=3),
    sort_by: RestaurantSortOption = Query(default="rating"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> RestaurantListResponse:
    """List restaurants with SQL filtering, sorting, pagination, and ETA estimates.

    - Supports unauthenticated browsing.
    - When authenticated via Bearer JWT, defaults `city` to the user's saved
      profile city (when omitted) and uses profile coordinates for ETA when set.
    - Client-supplied `user_id` parameters are never used for identity.
    """
    if city is not None and not city.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query parameter 'city' must not be blank",
        )
    if cuisine is not None and not cuisine.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query parameter 'cuisine' must not be blank",
        )

    try:
        user_profile = _load_profile(db, current_user)
        return list_restaurants(
            db,
            city=city,
            cuisine=cuisine,
            veg_only=veg_only,
            min_rating=min_rating,
            max_price_band=max_price_band,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
            user_profile=user_profile,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve restaurants",
        ) from exc


@router.get("/{restaurant_id}", response_model=RestaurantDetailResponse)
def read_restaurant_detail(
    restaurant_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> RestaurantDetailResponse:
    """Return detailed metadata and estimated ETA for a single restaurant."""
    try:
        user_profile = _load_profile(db, current_user)
        detail = get_restaurant_detail(
            db, restaurant_id, user_profile=user_profile
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve restaurant details",
        ) from exc

    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found",
        )
    return detail
