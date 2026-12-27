"""Authenticated cart management API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.cart import (
    CartClearResponse,
    CartItemAddRequest,
    CartItemUpdateRequest,
    CartResponse,
)
from app.services.cart_service import (
    CartConflictError,
    CartGuardrailError,
    CartNotFoundError,
    add_cart_item,
    clear_cart,
    get_cart,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


def _handle_cart_error(exc: Exception, db: Session) -> HTTPException:
    if isinstance(exc, CartNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=exc.to_detail())
    if isinstance(exc, CartConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_detail())
    if isinstance(exc, CartGuardrailError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.to_detail()
        )
    db.rollback()
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Cart operation failed",
    )


@router.get("", response_model=CartResponse)
def read_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Return the authenticated user's active cart (or an empty cart summary)."""
    try:
        return get_cart(db, current_user)
    except (CartNotFoundError, SQLAlchemyError) as exc:
        raise _handle_cart_error(exc, db) from exc


@router.post("/items", response_model=CartResponse)
def add_item(
    payload: CartItemAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Add a dish to the active cart (or increment quantity if already present)."""
    try:
        return add_cart_item(
            db,
            current_user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
        )
    except (CartNotFoundError, CartConflictError, CartGuardrailError) as exc:
        db.rollback()
        raise _handle_cart_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_cart_error(exc, db) from exc


@router.patch("/items/{item_id}", response_model=CartResponse)
def update_item(
    item_id: uuid.UUID,
    payload: CartItemUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Update quantity of an owned active cart item with full revalidation."""
    try:
        return update_cart_item_quantity(
            db,
            current_user,
            item_id=item_id,
            quantity=payload.quantity,
        )
    except (CartNotFoundError, CartConflictError, CartGuardrailError) as exc:
        db.rollback()
        raise _handle_cart_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_cart_error(exc, db) from exc


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartResponse:
    """Remove an owned active cart item (allowed even when restaurant is closed)."""
    try:
        return remove_cart_item(db, current_user, item_id=item_id)
    except CartNotFoundError as exc:
        db.rollback()
        raise _handle_cart_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_cart_error(exc, db) from exc


@router.delete("", response_model=CartClearResponse)
def delete_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartClearResponse:
    """Clear the authenticated user's active cart."""
    try:
        return clear_cart(db, current_user)
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_cart_error(exc, db) from exc
