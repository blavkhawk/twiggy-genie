"""MCP adapter tools for order preview, placement, tracking, and cancellation."""

from __future__ import annotations

import uuid

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.mcp.auth import default_db_session
from app.mcp.tools.schemas import load_authenticated_user, raise_tool_error
from app.models.confirmation import OrderConfirmation
from app.schemas.order import (
    OrderCancelResponse,
    OrderDetailResponse,
    OrderPreviewResponse,
    OrderTrackResponse,
)
from app.services.order_service import (
    OrderConflictError,
    OrderGuardrailError,
    OrderNotFoundError,
    cancel_order as service_cancel_order,
    confirm_order_preview,
    create_order_preview,
    hash_confirmation_id,
    place_order as service_place_order,
    track_order as service_track_order,
)


def _order_action_hint(code: str) -> str:
    if code in {
        "confirmation_expired",
        "cart_version_mismatch",
        "preview_total_changed",
    }:
        return "preview_again"
    if code == "additional_confirmation_required":
        return "ask_additional_confirmation"
    if code == "confirmation_incomplete" or code == "confirmation_required":
        return "ask_user_confirmation"
    if code in {"dish_ineligible", "restaurant_closed", "budget_exceeded"}:
        return "suggest_alternative"
    return "stop"


def _parse_order_uuid(order_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(order_id.strip())
    except ValueError:
        raise_tool_error(
            "invalid_order_id",
            "Parameter 'order_id' must be a valid UUID.",
            action_hint="ask_user",
        )


def register_order_tools(server: MCPServer) -> None:
    """Register `preview_order`, `place_order`, `track_order`, and `cancel_order`."""

    @server.tool(
        name="preview_order",
        description=(
            "Generate a validated order preview from the authenticated user's active "
            "cart without placing an order. Revalidates restaurant open status, diet, "
            "allergens, DB prices, and budget. Returns a one-time expiring "
            "`confirmation_id` bound to user and cart version, and indicates whether "
            "orders above ₹2,000 require a separate additional confirmation."
        ),
    )
    def preview_order() -> OrderPreviewResponse:
        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)
                try:
                    return create_order_preview(db, user)
                except (
                    OrderNotFoundError,
                    OrderConflictError,
                    OrderGuardrailError,
                ) as exc:
                    db.rollback()
                    raise_tool_error(
                        exc.code,
                        exc.message,
                        action_hint=_order_action_hint(exc.code),
                        details=exc.extra,
                    )
        except (IntegrityError, SQLAlchemyError):
            raise_tool_error(
                "database_error",
                "Could not create order preview.",
                action_hint="retry",
            )

    @server.tool(
        name="place_order",
        description=(
            "Place an order ONLY after obtaining explicit user confirmation of the "
            "preview. Requires `confirmation_id` returned by `preview_order`. Never "
            "call this tool without user approval. For orders exceeding ₹2,000, the "
            "first call records initial confirmation only and returns "
            "`additional_confirmation_required`; a separate second call with "
            "`additional_confirmation=true` after explicit user re-confirmation is "
            "required to place the order. Never bypasses expiration, cart-version "
            "binding, dietary/allergen, budget, or open-restaurant checks."
        ),
    )
    def place_order(
        confirmation_id: str = Field(..., min_length=1, max_length=256),
        additional_confirmation: bool = False,
        confirmed: bool = True,
    ) -> OrderDetailResponse:
        raw_confirmation_id = confirmation_id.strip()
        if not raw_confirmation_id:
            raise_tool_error(
                "confirmation_required",
                "A valid confirmation_id from preview_order is required.",
                action_hint="preview_again",
            )
        if not confirmed:
            raise_tool_error(
                "confirmation_required",
                "Explicit user confirmation is required before placing an order.",
                action_hint="ask_user_confirmation",
            )

        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)

                try:
                    conf_hash = hash_confirmation_id(raw_confirmation_id)
                    conf = db.execute(
                        select(OrderConfirmation).where(
                            OrderConfirmation.confirmation_hash == conf_hash,
                            OrderConfirmation.user_id == user.id,
                        )
                    ).scalar_one_or_none()

                    if conf is None:
                        raise_tool_error(
                            "confirmation_not_found",
                            "Order confirmation was not found.",
                            action_hint="preview_again",
                        )

                    # Genuine two-step approval: never collapse step 1 & step 2 into
                    # one call for high-value orders (> ₹2,000).
                    if conf.confirmed_at is None:
                        step1 = confirm_order_preview(
                            db,
                            user,
                            confirmation_id=raw_confirmation_id,
                            additional_confirmation=False,
                        )
                        if step1.requires_additional_confirmation:
                            raise_tool_error(
                                "additional_confirmation_required",
                                step1.message,
                                action_hint="ask_additional_confirmation",
                                details={
                                    "subtotal": str(step1.subtotal),
                                    "total": str(step1.total),
                                    "high_value_threshold": str(
                                        step1.high_value_threshold
                                    ),
                                    "confirmation_complete": False,
                                },
                            )
                    elif (
                        conf.requires_additional_confirmation
                        and conf.additional_confirmed_at is None
                    ):
                        if not additional_confirmation:
                            raise_tool_error(
                                "additional_confirmation_required",
                                (
                                    "This order exceeds ₹2,000 and requires a separate "
                                    "explicit confirmation with additional_confirmation=true."
                                ),
                                action_hint="ask_additional_confirmation",
                                details={
                                    "high_value_threshold": "2000.00",
                                    "confirmation_complete": False,
                                },
                            )
                        confirm_order_preview(
                            db,
                            user,
                            confirmation_id=raw_confirmation_id,
                            additional_confirmation=True,
                        )

                    return service_place_order(
                        db, user, confirmation_id=raw_confirmation_id
                    )
                except (
                    OrderNotFoundError,
                    OrderConflictError,
                    OrderGuardrailError,
                ) as exc:
                    db.rollback()
                    raise_tool_error(
                        exc.code,
                        exc.message,
                        action_hint=_order_action_hint(exc.code),
                        details=exc.extra,
                    )
        except (IntegrityError, SQLAlchemyError):
            raise_tool_error(
                "database_error",
                "Could not place order.",
                action_hint="retry",
            )

    @server.tool(
        name="track_order",
        description=(
            "Retrieve simulated delivery tracking status, remaining ETA, next expected "
            "status, cancellability flag, and chronological status history for an order "
            "owned by the authenticated user. Statuses are deterministically simulated "
            "from elapsed time (`is_simulated=true`), not real-time external events."
        ),
    )
    def track_order(
        order_id: str = Field(..., min_length=1, max_length=64),
    ) -> OrderTrackResponse:
        parsed_order_id = _parse_order_uuid(order_id)
        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)
                try:
                    return service_track_order(db, user, order_id=parsed_order_id)
                except (OrderNotFoundError, OrderConflictError) as exc:
                    db.rollback()
                    raise_tool_error(
                        exc.code,
                        exc.message,
                        action_hint=_order_action_hint(exc.code),
                        details=exc.extra,
                    )
        except (IntegrityError, SQLAlchemyError):
            raise_tool_error(
                "database_error",
                "Could not track order.",
                action_hint="retry",
            )

    @server.tool(
        name="cancel_order",
        description=(
            "Cancel an order owned by the authenticated user. Allowed ONLY while the "
            "order is in `PLACED` or `ACCEPTED` state; rejected after `PREPARING` "
            "begins or if already delivered/cancelled. No payment refund is processed."
        ),
    )
    def cancel_order(
        order_id: str = Field(..., min_length=1, max_length=64),
    ) -> OrderCancelResponse:
        parsed_order_id = _parse_order_uuid(order_id)
        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)
                try:
                    return service_cancel_order(db, user, order_id=parsed_order_id)
                except (OrderNotFoundError, OrderConflictError) as exc:
                    raise_tool_error(
                        exc.code,
                        exc.message,
                        action_hint=_order_action_hint(exc.code),
                        details=exc.extra,
                    )
        except (IntegrityError, SQLAlchemyError):
            raise_tool_error(
                "database_error",
                "Could not cancel order.",
                action_hint="retry",
            )
