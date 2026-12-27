"""Authenticated order preview, confirmation, placement, and history routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit
from app.models.user import User
from app.schemas.order import (
    OrderCancelResponse,
    OrderConfirmRequest,
    OrderConfirmResponse,
    OrderDetailResponse,
    OrderListResponse,
    OrderPlaceRequest,
    OrderPreviewResponse,
    OrderTrackResponse,
)
from app.services.order_service import (
    OrderConflictError,
    OrderGuardrailError,
    OrderNotFoundError,
    cancel_order,
    confirm_order_preview,
    create_order_preview,
    get_order_detail,
    list_orders,
    place_order,
    track_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])

_order_mutation_rate_limit = rate_limit(
    "order_mutation", lambda: settings.RATE_LIMIT_ORDER_MUTATION_PER_MINUTE
)


def _handle_order_error(exc: Exception, db: Session) -> HTTPException:
    if isinstance(exc, OrderNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=exc.to_detail())
    if isinstance(exc, OrderConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.to_detail())
    if isinstance(exc, OrderGuardrailError):
        return HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.to_detail()
        )
    db.rollback()
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Order operation failed",
    )


@router.post(
    "/preview",
    response_model=OrderPreviewResponse,
    dependencies=[Depends(_order_mutation_rate_limit)],
)
def preview_order(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewResponse:
    """Create a validated order preview and return a one-time confirmation ID."""
    try:
        return create_order_preview(db, current_user)
    except (OrderNotFoundError, OrderConflictError, OrderGuardrailError) as exc:
        db.rollback()
        raise _handle_order_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc


@router.post(
    "/confirm",
    response_model=OrderConfirmResponse,
    dependencies=[Depends(_order_mutation_rate_limit)],
)
def confirm_order(
    payload: OrderConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderConfirmResponse:
    """Record explicit user approval on an active order confirmation."""
    try:
        return confirm_order_preview(
            db,
            current_user,
            confirmation_id=payload.confirmation_id,
            additional_confirmation=payload.additional_confirmation,
        )
    except (OrderNotFoundError, OrderConflictError, OrderGuardrailError) as exc:
        db.rollback()
        raise _handle_order_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc


@router.post(
    "/place",
    response_model=OrderDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_order_mutation_rate_limit)],
)
def place_confirmed_order(
    payload: OrderPlaceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    """Atomically place a fully confirmed order, snapshot items, and consume confirmation."""
    try:
        return place_order(
            db,
            current_user,
            confirmation_id=payload.confirmation_id,
        )
    except (OrderNotFoundError, OrderConflictError, OrderGuardrailError) as exc:
        db.rollback()
        raise _handle_order_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc


@router.get("", response_model=OrderListResponse)
def read_order_history(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListResponse:
    """Return paginated order history scoped strictly to the authenticated user."""
    try:
        return list_orders(db, current_user, limit=limit, offset=offset)
    except SQLAlchemyError as exc:
        raise _handle_order_error(exc, db) from exc


@router.get("/{order_id}", response_model=OrderDetailResponse)
def read_order_detail(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailResponse:
    """Return details and item snapshots for a single user-owned order."""
    try:
        return get_order_detail(db, current_user, order_id=order_id)
    except (OrderNotFoundError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc


@router.get("/{order_id}/track", response_model=OrderTrackResponse)
def track_owned_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderTrackResponse:
    """Return simulated live tracking state, ETA, and chronological status history."""
    try:
        return track_order(db, current_user, order_id=order_id)
    except (OrderNotFoundError, OrderConflictError) as exc:
        db.rollback()
        raise _handle_order_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc


@router.post("/{order_id}/cancel", response_model=OrderCancelResponse)
def cancel_owned_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderCancelResponse:
    """Cancel an eligible owned order (`PLACED` or `ACCEPTED` only)."""
    try:
        return cancel_order(db, current_user, order_id=order_id)
    except (OrderNotFoundError, OrderConflictError) as exc:
        # Note: cancel_order manages commit/rollback carefully when persisting
        # elapsed simulator state prior to rejecting ineligible cancellations.
        raise _handle_order_error(exc, db) from exc
    except (IntegrityError, SQLAlchemyError) as exc:
        raise _handle_order_error(exc, db) from exc
