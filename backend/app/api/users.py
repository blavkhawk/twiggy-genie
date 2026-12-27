"""Authenticated user profile management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User, UserProfile
from app.schemas.profile import ProfileResponse, ProfileUpdateRequest

router = APIRouter(prefix="/api/users", tags=["users"])

_UPDATABLE_PROFILE_FIELDS = (
    "city",
    "address",
    "latitude",
    "longitude",
    "diet",
    "allergens",
    "default_budget",
)


def _get_owned_profile(db: Session, current_user: User) -> UserProfile:
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == current_user.id)
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found",
        )
    return profile


@router.get("/me/profile", response_model=ProfileResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    """Return the authenticated user's profile derived strictly from JWT identity."""
    return _get_owned_profile(db, current_user)


@router.put("/me/profile", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    """Update only the supplied fields on the authenticated user's own profile."""
    profile = _get_owned_profile(db, current_user)

    updated = False
    for field_name in _UPDATABLE_PROFILE_FIELDS:
        if field_name in payload.model_fields_set:
            setattr(profile, field_name, getattr(payload, field_name))
            updated = True

    if not updated:
        return profile

    try:
        db.commit()
        db.refresh(profile)
    except (IntegrityError, SQLAlchemyError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update profile",
        ) from exc

    return profile
