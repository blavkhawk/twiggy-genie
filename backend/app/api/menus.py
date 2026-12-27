"""Menu retrieval and canonical dish detail endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_optional_current_user
from app.models.user import User, UserProfile
from app.schemas.menu import (
    DishDetailResponse,
    DishVegType,
    MenuResponse,
    MenuSortOption,
)
from app.services.menu_service import get_dish_detail, get_restaurant_menu

router = APIRouter(prefix="/api", tags=["menus"])


def _load_profile(db: Session, current_user: User | None) -> UserProfile | None:
    if current_user is None:
        return None
    return db.execute(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).scalar_one_or_none()


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def read_restaurant_menu(
    restaurant_id: str,
    category: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=100),
    veg_type: DishVegType | None = Query(default=None),
    jain_only: bool = Query(default=False),
    max_price: float | None = Query(default=None, ge=0),
    sort_by: MenuSortOption = Query(default="rating"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> MenuResponse:
    """Return a restaurant's menu with SQL filtering, pagination, and profile safety.

    - Authenticated requests load `diet` and `allergens` strictly from the user's
      saved profile; query parameters can only narrow results, never override.
    - Unauthenticated requests allow general menu browsing and explicitly indicate
      that personalized dietary/allergen filtering was not applied.
    """
    if category is not None and not category.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query parameter 'category' must not be blank",
        )
    if search is not None and not search.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query parameter 'search' must not be blank",
        )

    try:
        user_profile = _load_profile(db, current_user)
        menu = get_restaurant_menu(
            db,
            restaurant_id,
            category=category,
            search=search,
            veg_type=veg_type,
            jain_only=jain_only,
            max_price=max_price,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
            user_profile=user_profile,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve restaurant menu",
        ) from exc

    if menu is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found",
        )
    return menu


@router.get("/dishes/{dish_id}", response_model=DishDetailResponse)
def read_dish_detail(
    dish_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> DishDetailResponse:
    """Return detailed metadata for a single dish using its canonical `dish_id`."""
    try:
        user_profile = _load_profile(db, current_user)
        dish = get_dish_detail(db, dish_id, user_profile=user_profile)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not retrieve dish details",
        ) from exc

    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dish not found",
        )
    return dish
