"""Centralized order status lifecycle, cancellation policy, and time-aware simulator.

Forward delivery lifecycle:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED

Cancellation policy:
    - PLACED, ACCEPTED: cancellation allowed.
    - PREPARING, OUT_FOR_DELIVERY, DELIVERED: cancellation rejected.
    - CANCELLED: terminal (already cancelled).

Terminal states:
    DELIVERED, CANCELLED

IMPORTANT: Simulated progression is derived deterministically from elapsed time
since `order.created_at` using configurable thresholds in `Settings`. These are
NOT real-time external restaurant or delivery-partner acknowledgements.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.order import Order, OrderStatusEvent

FORWARD_ORDER_SEQUENCE: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

CANCELLABLE_ORDER_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})

ALLOWED_STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    "PLACED": frozenset({"ACCEPTED", "CANCELLED"}),
    "ACCEPTED": frozenset({"PREPARING", "CANCELLED"}),
    "PREPARING": frozenset({"OUT_FOR_DELIVERY"}),
    "OUT_FOR_DELIVERY": frozenset({"DELIVERED"}),
    "DELIVERED": frozenset(),
    "CANCELLED": frozenset(),
}

TERMINAL_ORDER_STATUSES: frozenset[str] = frozenset({"DELIVERED", "CANCELLED"})


class InvalidOrderTransitionError(ValueError):
    """Raised when an attempted order status transition is invalid or terminal."""

    def __init__(self, current_status: str, target_status: str):
        self.current_status = current_status
        self.target_status = target_status
        super().__init__(
            f"Invalid order status transition from '{current_status}' to '{target_status}'."
        )


def get_next_order_status(current_status: str) -> str | None:
    """Return the next forward delivery status, or None for terminal states."""
    if current_status in TERMINAL_ORDER_STATUSES:
        return None
    try:
        idx = FORWARD_ORDER_SEQUENCE.index(current_status)
    except ValueError:
        return None
    if idx + 1 >= len(FORWARD_ORDER_SEQUENCE):
        return None
    return FORWARD_ORDER_SEQUENCE[idx + 1]


def is_cancellable_status(status: str) -> bool:
    """Return True iff cancellation is permitted in the given order status."""
    return status in CANCELLABLE_ORDER_STATUSES


def validate_status_transition(current_status: str, target_status: str) -> None:
    """Raise `InvalidOrderTransitionError` if transitioning is not permitted."""
    if current_status not in ALLOWED_STATUS_TRANSITIONS:
        raise InvalidOrderTransitionError(current_status, target_status)
    if target_status not in ALLOWED_STATUS_TRANSITIONS[current_status]:
        raise InvalidOrderTransitionError(current_status, target_status)


def record_status_event(
    db: Session,
    order_id: uuid.UUID,
    previous_status: str | None,
    new_status: str,
    *,
    source: str,
    changed_at: datetime | None = None,
    metadata: dict[str, Any] | None = None,
) -> OrderStatusEvent:
    """Append a status event row without duplicating an existing `(order_id, new_status)`."""
    event = OrderStatusEvent(
        order_id=order_id,
        previous_status=previous_status,
        new_status=new_status,
        changed_at=changed_at or datetime.now(timezone.utc),
        source=source,
        event_metadata=metadata or {},
    )
    db.add(event)
    return event


def get_simulator_thresholds() -> tuple[tuple[str, int], ...]:
    """Return cumulative elapsed-second thresholds from order placement."""
    return (
        ("ACCEPTED", settings.ORDER_SIM_ACCEPTED_AFTER_SECONDS),
        ("PREPARING", settings.ORDER_SIM_PREPARING_AFTER_SECONDS),
        ("OUT_FOR_DELIVERY", settings.ORDER_SIM_OUT_FOR_DELIVERY_AFTER_SECONDS),
        ("DELIVERED", settings.ORDER_SIM_DELIVERED_AFTER_SECONDS),
    )


def compute_simulated_status(created_at: datetime, now: datetime) -> str:
    """Return the furthest forward status reachable at `now` based on elapsed time."""
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    elapsed_seconds = max(0.0, (now - created_at).total_seconds())
    target = "PLACED"
    for status_name, threshold_secs in get_simulator_thresholds():
        if elapsed_seconds >= threshold_secs:
            target = status_name
    return target


def get_order_status_events(db: Session, order_id: uuid.UUID) -> list[OrderStatusEvent]:
    """Return an order's append-only status history in chronological order."""
    return (
        db.execute(
            select(OrderStatusEvent)
            .where(OrderStatusEvent.order_id == order_id)
            .order_by(OrderStatusEvent.changed_at.asc(), OrderStatusEvent.id.asc())
        )
        .scalars()
        .all()
    )


def advance_simulated_status(
    db: Session,
    order: Order,
    *,
    now: datetime | None = None,
    commit: bool = False,
) -> list[OrderStatusEvent]:
    """Advance an order forward through elapsed simulator states idempotently.

    - Assumes caller holds row lock on `order` (`FOR UPDATE`).
    - Never moves backward and never modifies `DELIVERED` or `CANCELLED` orders.
    - Records every intermediate transition exactly once (guarded by both existing
      history check and DB `UNIQUE(order_id, new_status)`).
    """
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    created_at = order.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    existing_events = get_order_status_events(db, order.id)
    recorded_statuses = {ev.new_status for ev in existing_events}
    new_events: list[OrderStatusEvent] = []

    # Defensively ensure initial PLACED event exists for pre-Stage-4.6 orders.
    if "PLACED" not in recorded_statuses:
        placed_ev = record_status_event(
            db,
            order.id,
            previous_status=None,
            new_status="PLACED",
            source="order_placement_backfill",
            changed_at=created_at,
            metadata={"backfilled": True},
        )
        recorded_statuses.add("PLACED")
        new_events.append(placed_ev)

    if order.status in TERMINAL_ORDER_STATUSES:
        if new_events:
            db.flush()
            if commit:
                db.commit()
        return new_events

    target_status = compute_simulated_status(created_at, current_time)
    current_idx = FORWARD_ORDER_SEQUENCE.index(order.status)
    target_idx = FORWARD_ORDER_SEQUENCE.index(target_status)
    threshold_map = dict(get_simulator_thresholds())

    # Only advance forward — never backward!
    if target_idx > current_idx:
        for idx in range(current_idx + 1, target_idx + 1):
            next_status = FORWARD_ORDER_SEQUENCE[idx]
            prev_status = order.status
            validate_status_transition(prev_status, next_status)
            threshold_secs = threshold_map[next_status]
            event_time = min(
                current_time,
                created_at + timedelta(seconds=threshold_secs),
            )
            order.status = next_status
            order.updated_at = event_time

            if next_status not in recorded_statuses:
                ev = record_status_event(
                    db,
                    order.id,
                    previous_status=prev_status,
                    new_status=next_status,
                    source="status_simulator",
                    changed_at=event_time,
                    metadata={
                        "simulated": True,
                        "threshold_seconds": threshold_secs,
                    },
                )
                recorded_statuses.add(next_status)
                new_events.append(ev)

    if new_events:
        db.flush()
        if commit:
            db.commit()
            db.refresh(order)

    return new_events


def transition_order_status(
    db: Session,
    order: Order,
    target_status: str,
    *,
    source: str = "system",
    changed_at: datetime | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> Order:
    """Validate and apply a status transition, recording an append-only history row."""
    prev_status = order.status
    validate_status_transition(prev_status, target_status)
    ts = changed_at or datetime.now(timezone.utc)
    order.status = target_status
    order.updated_at = ts
    record_status_event(
        db,
        order.id,
        previous_status=prev_status,
        new_status=target_status,
        source=source,
        changed_at=ts,
        metadata=metadata,
    )
    if commit:
        db.commit()
        db.refresh(order)
    else:
        db.flush()
    return order
