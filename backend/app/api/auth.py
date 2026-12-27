"""Authentication API routes: register, login, and current user."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import (
    TokenError,
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User, UserProfile
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])

_register_rate_limit = rate_limit(
    "auth_register", lambda: settings.RATE_LIMIT_REGISTER_PER_MINUTE
)
_login_rate_limit = rate_limit(
    "auth_login", lambda: settings.RATE_LIMIT_AUTH_PER_MINUTE
)

# Precomputed Argon2id hash used to equalize login verification work when an email
# does not exist, reducing timing-based account enumeration.
_DUMMY_PASSWORD_HASH = hash_password("twiggy-genie-dummy-timing-check")
_INVALID_CREDENTIALS_DETAIL = "Invalid email or password"


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_register_rate_limit)],
)
def register_user(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new user and profile atomically and return a Bearer JWT."""
    email = str(payload.email).strip().lower()

    existing_user = db.execute(
        select(User.id).where(User.email == email)
    ).scalar_one_or_none()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    try:
        db.add(user)
        db.flush()

        profile = UserProfile(
            user_id=user.id,
            city=payload.city,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
        )
        db.add(profile)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not complete registration",
        ) from exc

    try:
        access_token = create_access_token(user.id)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication token could not be issued",
        ) from exc

    return TokenResponse(access_token=access_token)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(_login_rate_limit)],
)
def login_user(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing user and return a Bearer JWT."""
    email = str(payload.email).strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_valid = verify_password(payload.password, password_hash)

    if user is None or not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=_INVALID_CREDENTIALS_DETAIL,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        access_token = create_access_token(user.id)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication token could not be issued",
        ) from exc

    return TokenResponse(access_token=access_token)


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
) -> User:
    """Return the authenticated user and profile derived strictly from the Bearer JWT."""
    return current_user
