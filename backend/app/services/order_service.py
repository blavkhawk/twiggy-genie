"""Shared order preview and explicit two-step confirmation service.

Security & concurrency design:
- Confirmation IDs are 256-bit CSPRNG tokens (`secrets.token_urlsafe(32)`).
  Only the SHA-256 hex digest is persisted in `order_confirmations`; raw IDs
  are returned once from `preview_order` and never logged.
- Hash comparison uses `hmac.compare_digest`.
- Consistent lock ordering prevents deadlocks across cart and order workflows:
    1. `users` row (`FOR UPDATE`) — shared root lock with `cart_service`
    2. `order_confirmations` row (`FOR UPDATE`, during confirm)
    3. `carts` row (`FOR UPDATE`)
- `cart.version` binds every preview to an exact cart snapshot; any cart
  mutation invalidates prior confirmations and requires a fresh preview.
- High-value orders (`total > ₹2,000`) require a genuine TWO-step approval:
  first request records `confirmed_at` only (even if `additional_confirmation=true`
  is sent early); a separate subsequent request with `additional_confirmation=true`
  records `additional_confirmed_at`.
- This stage NEVER sets `used_at` and NEVER creates an `Order` row. Atomic
  consumption and order placement belong to Stage 4.5.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.cart import Cart, CartItem
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order, OrderItem, OrderStatusEvent
from app.models.restaurant import Restaurant
from app.models.user import User, UserProfile
from app.schemas.order import (
    OrderCancelResponse,
    OrderConfirmResponse,
    OrderDetailResponse,
    OrderItemSnapshotResponse,
    OrderListResponse,
    OrderPreviewItemResponse,
    OrderPreviewResponse,
    OrderPreviewRestaurantSummary,
    OrderRestaurantSummary,
    OrderStatusEventResponse,
    OrderSummaryResponse,
    OrderTrackingEtaSchema,
    OrderTrackResponse,
)
from app.services.dietary_service import (
    ALLERGEN_UNVERIFIED_WARNING,
    evaluate_dish_eligibility,
)
from app.services.eta_service import calculate_delivery_eta
from app.services.order_status_service import (
    TERMINAL_ORDER_STATUSES,
    advance_simulated_status,
    get_next_order_status,
    get_order_status_events,
    is_cancellable_status,
    record_status_event,
    transition_order_status,
)

_TWO_PLACES = Decimal("0.01")
_ZERO = Decimal("0.00")


class OrderError(Exception):
    """Base domain error carrying a structured payload for HTTP/MCP layers."""

    def __init__(self, code: str, message: str, extra: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra or {}

    def to_detail(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        payload.update(self.extra)
        return payload


class OrderNotFoundError(OrderError):
    pass


class OrderConflictError(OrderError):
    pass


class OrderGuardrailError(OrderError):
    pass


def _money(value: Decimal | int | float) -> Decimal:
    return Decimal(str(value)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def generate_confirmation_id() -> str:
    """Generate a cryptographically secure 256-bit raw confirmation ID."""
    return secrets.token_urlsafe(32)


def hash_confirmation_id(raw_confirmation_id: str) -> str:
    """Return the SHA-256 hex digest of a raw confirmation ID."""
    return hashlib.sha256(raw_confirmation_id.encode("utf-8")).hexdigest()


def _lock_user(db: Session, user_id: uuid.UUID) -> None:
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def _get_profile(db: Session, user_id: uuid.UUID) -> UserProfile:
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    if profile is None:
        raise OrderNotFoundError("profile_not_found", "User profile not found")
    return profile


def _lock_active_cart(db: Session, user_id: uuid.UUID) -> Cart | None:
    cart = (
        db.execute(
            select(Cart)
            .where(Cart.user_id == user_id, Cart.status == "active")
            .order_by(Cart.created_at.asc())
            .limit(1)
            .with_for_update()
        )
        .scalars()
        .first()
    )
    if cart is None:
        return None
    # Load restaurant and items/dishes freshly inside the locked transaction.
    return db.execute(
        select(Cart)
        .where(Cart.id == cart.id)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
    ).scalar_one()


def _lock_cart_by_id(db: Session, cart_id: uuid.UUID, user_id: uuid.UUID) -> Cart | None:
    cart = db.execute(
        select(Cart)
        .where(Cart.id == cart_id, Cart.user_id == user_id)
        .with_for_update()
    ).scalar_one_or_none()
    if cart is None:
        return None
    return db.execute(
        select(Cart)
        .where(Cart.id == cart.id)
        .options(
            selectinload(Cart.restaurant),
            selectinload(Cart.items).selectinload(CartItem.dish),
        )
    ).scalar_one()


def _revalidate_cart_snapshot(
    db: Session, cart: Cart, profile: UserProfile
) -> tuple[Restaurant, list[OrderPreviewItemResponse], Decimal, list[str], list[str]]:
    """Revalidate cart availability, dishes, diet/allergens, prices, and budget."""
    if not cart.items:
        raise OrderGuardrailError("cart_empty", "Your active cart is empty.")

    restaurant = db.execute(
        select(Restaurant).where(Restaurant.id == cart.restaurant_id)
    ).scalar_one_or_none()
    if restaurant is None:
        raise OrderNotFoundError("restaurant_not_found", "Restaurant no longer exists.")
    if not restaurant.is_open:
        raise OrderConflictError(
            "restaurant_closed",
            f"Restaurant '{restaurant.name}' is currently closed and cannot accept orders.",
            {"restaurant_id": restaurant.id},
        )

    items_out: list[OrderPreviewItemResponse] = []
    warnings: list[str] = []
    unverified_warnings: list[str] = []
    subtotal = _ZERO

    for cart_item in sorted(cart.items, key=lambda i: (i.created_at, str(i.id))):
        dish = db.execute(
            select(Dish).where(Dish.id == cart_item.dish_id)
        ).scalar_one_or_none()
        if dish is None:
            raise OrderNotFoundError(
                "dish_not_found",
                f"Dish '{cart_item.dish_id}' is no longer available.",
            )
        if dish.restaurant_id != restaurant.id:
            raise OrderConflictError(
                "dish_restaurant_mismatch",
                f"Dish '{dish.id}' does not belong to restaurant '{restaurant.id}'.",
            )

        eligibility = evaluate_dish_eligibility(dish, profile.diet, profile.allergens)
        if not eligibility.allowed:
            raise OrderGuardrailError(
                "dish_ineligible",
                (
                    f"Dish '{dish.name}' ({dish.id}) is not eligible for your "
                    "current dietary or allergen preferences."
                ),
                {
                    "dish_id": dish.id,
                    "diet": profile.diet,
                    "allergen_conflicts": list(eligibility.allergen_conflicts),
                    "reasons": list(eligibility.reasons),
                },
            )

        unit_price = _money(dish.price)
        line_total = _money(unit_price * cart_item.quantity)
        subtotal += line_total

        item_warnings = list(eligibility.warnings)
        if eligibility.allergens_unverified and ALLERGEN_UNVERIFIED_WARNING not in unverified_warnings:
            unverified_warnings.append(ALLERGEN_UNVERIFIED_WARNING)

        items_out.append(
            OrderPreviewItemResponse(
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
                allergens_unverified=eligibility.allergens_unverified,
                quantity=cart_item.quantity,
                unit_price=unit_price,
                line_total=line_total,
                warnings=item_warnings,
            )
        )

    subtotal = _money(subtotal)
    budget = _money(profile.default_budget)
    if subtotal > budget:
        raise OrderGuardrailError(
            "budget_exceeded",
            (
                f"Order subtotal ₹{subtotal} exceeds your saved budget "
                f"of ₹{budget}."
            ),
            {
                "subtotal": str(subtotal),
                "budget": str(budget),
                "remaining_budget": str(_money(budget - subtotal)),
            },
        )

    warnings.extend(unverified_warnings)
    return restaurant, items_out, subtotal, warnings, unverified_warnings


def create_order_preview(db: Session, user: User) -> OrderPreviewResponse:
    """Validate the active cart, persist a hashed confirmation, and return preview."""
    _lock_user(db, user.id)
    profile = _get_profile(db, user.id)
    cart = _lock_active_cart(db, user.id)
    if cart is None:
        raise OrderNotFoundError("cart_not_found", "No active cart found.")

    restaurant, items_out, subtotal, warnings, unverified_warnings = (
        _revalidate_cart_snapshot(db, cart, profile)
    )

    threshold = _money(settings.HIGH_VALUE_ORDER_THRESHOLD_INR)
    requires_additional = subtotal > threshold
    if requires_additional:
        warnings.append(
            f"Order total ₹{subtotal} exceeds ₹{threshold} and requires two separate "
            "explicit confirmations before placement."
        )

    raw_confirmation_id = generate_confirmation_id()
    confirmation_hash = hash_confirmation_id(raw_confirmation_id)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.ORDER_CONFIRMATION_TTL_MINUTES)

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        preview_total=subtotal,
        requires_additional_confirmation=requires_additional,
        confirmation_hash=confirmation_hash,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    budget = _money(profile.default_budget)
    return OrderPreviewResponse(
        confirmation_id=raw_confirmation_id,
        confirmation_expires_at=expires_at,
        cart_id=cart.id,
        cart_version=cart.version,
        restaurant=OrderPreviewRestaurantSummary(
            id=restaurant.id,
            name=restaurant.name,
            city=restaurant.city,
            is_open=restaurant.is_open,
            availability_status="open" if restaurant.is_open else "closed",
            description_untrusted=True,
        ),
        items=items_out,
        item_count=len(items_out),
        total_quantity=sum(i.quantity for i in items_out),
        subtotal=subtotal,
        total=subtotal,
        budget=budget,
        remaining_budget=_money(budget - subtotal),
        high_value_threshold=threshold,
        requires_additional_confirmation=requires_additional,
        confirmation_complete=False,
        warnings=warnings,
        unverified_allergen_warnings=unverified_warnings,
    )


def confirm_order_preview(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    additional_confirmation: bool = False,
) -> OrderConfirmResponse:
    """Record explicit user approval on an existing confirmation (without placing order)."""
    _lock_user(db, user.id)
    profile = _get_profile(db, user.id)

    computed_hash = hash_confirmation_id(confirmation_id)
    confirmation = db.execute(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_hash == computed_hash,
            OrderConfirmation.user_id == user.id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if confirmation is None or not hmac.compare_digest(
        confirmation.confirmation_hash, computed_hash
    ):
        raise OrderNotFoundError(
            "confirmation_not_found", "Order confirmation was not found."
        )

    if confirmation.used_at is not None:
        raise OrderConflictError(
            "confirmation_used",
            "This order confirmation has already been used.",
        )

    now = datetime.now(timezone.utc)
    if confirmation.expires_at <= now:
        raise OrderConflictError(
            "confirmation_expired",
            "This order confirmation has expired. Please preview your order again.",
        )

    cart = _lock_cart_by_id(db, confirmation.cart_id, user.id)
    if cart is None:
        raise OrderConflictError(
            "cart_not_found",
            "The cart associated with this confirmation no longer exists.",
        )
    if cart.status != "active":
        raise OrderConflictError(
            "cart_inactive",
            "The cart associated with this confirmation is no longer active.",
        )
    if cart.version != confirmation.cart_version:
        raise OrderConflictError(
            "cart_version_mismatch",
            "Your cart changed after this preview. Please generate a new order preview.",
            {
                "expected_cart_version": confirmation.cart_version,
                "current_cart_version": cart.version,
            },
        )

    _, _, subtotal, warnings, _ = _revalidate_cart_snapshot(db, cart, profile)

    if subtotal != _money(confirmation.preview_total):
        raise OrderConflictError(
            "preview_total_changed",
            "Item prices changed since this preview. Please generate a new order preview.",
        )

    threshold = _money(settings.HIGH_VALUE_ORDER_THRESHOLD_INR)
    # Use the server-stored flag AND authoritative subtotal (never client input).
    requires_additional = (
        confirmation.requires_additional_confirmation or subtotal > threshold
    )

    if confirmation.confirmed_at is None:
        # Step 1: always record only the initial approval. Even if a client sends
        # `additional_confirmation=true` early, high-value orders still require a
        # separate second request.
        confirmation.confirmed_at = now
        if requires_additional:
            confirmation_complete = False
            resp_status = "awaiting_additional_confirmation"
            message = (
                f"Initial confirmation recorded. Because your order total ₹{subtotal} "
                f"exceeds ₹{threshold}, a separate additional confirmation is required."
            )
            warnings.append(message)
        else:
            confirmation_complete = True
            resp_status = "confirmed"
            message = "Order preview confirmed and ready for placement."
    else:
        if not requires_additional:
            raise OrderConflictError(
                "already_confirmed",
                "This order preview has already been confirmed.",
            )
        if confirmation.additional_confirmed_at is not None:
            raise OrderConflictError(
                "already_confirmed",
                "This high-value order preview has already completed both confirmations.",
            )
        if not additional_confirmation:
            raise OrderConflictError(
                "additional_confirmation_required",
                (
                    f"Order total ₹{subtotal} exceeds ₹{threshold}. Submit a separate "
                    "confirmation with additional_confirmation=true to complete approval."
                ),
            )
        confirmation.additional_confirmed_at = now
        confirmation_complete = True
        resp_status = "confirmed"
        message = "Additional high-value confirmation recorded. Order is ready for placement."

    db.commit()
    db.refresh(confirmation)

    return OrderConfirmResponse(
        order_placed=False,
        confirmation_consumed=False,
        status=resp_status,
        message=message,
        cart_id=cart.id,
        cart_version=cart.version,
        confirmation_expires_at=confirmation.expires_at,
        confirmed_at=confirmation.confirmed_at,
        additional_confirmed_at=confirmation.additional_confirmed_at,
        subtotal=subtotal,
        total=subtotal,
        high_value_threshold=threshold,
        requires_additional_confirmation=requires_additional,
        confirmation_complete=confirmation_complete,
        warnings=warnings,
    )


def _to_order_detail(order: Order) -> OrderDetailResponse:
    items = [
        OrderItemSnapshotResponse(
            id=item.id,
            dish_id=item.dish_id,
            dish_name=item.dish_name,
            quantity=item.quantity,
            unit_price=_money(item.unit_price),
            total_price=_money(item.total_price),
        )
        for item in sorted(order.items, key=lambda i: str(i.id))
    ]
    return OrderDetailResponse(
        id=order.id,
        status=order.status,
        restaurant=OrderRestaurantSummary(
            id=order.restaurant.id,
            name=order.restaurant.name,
            city=order.restaurant.city,
        ),
        items=items,
        item_count=len(items),
        total_quantity=sum(i.quantity for i in items),
        subtotal=_money(order.subtotal),
        delivery_fee=_money(order.delivery_fee),
        total=_money(order.total),
        delivery_address=order.delivery_address,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
) -> OrderDetailResponse:
    """Atomically place a fully confirmed order, snapshot items, consume confirmation, and checkout cart.

    Preserves the established lock hierarchy:
        users (FOR UPDATE) -> order_confirmations (FOR UPDATE) -> carts (FOR UPDATE)
    """
    _lock_user(db, user.id)
    profile = _get_profile(db, user.id)

    computed_hash = hash_confirmation_id(confirmation_id)
    confirmation = db.execute(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.confirmation_hash == computed_hash,
            OrderConfirmation.user_id == user.id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if confirmation is None or not hmac.compare_digest(
        confirmation.confirmation_hash, computed_hash
    ):
        raise OrderNotFoundError(
            "confirmation_not_found", "Order confirmation was not found."
        )

    if confirmation.used_at is not None:
        existing_order = db.execute(
            select(Order).where(
                Order.confirmation_id == confirmation.id,
                Order.user_id == user.id,
            )
        ).scalar_one_or_none()
        extra = {"order_id": str(existing_order.id)} if existing_order is not None else {}
        raise OrderConflictError(
            "confirmation_used",
            "This order confirmation has already been used to place an order.",
            extra,
        )

    now = datetime.now(timezone.utc)
    if confirmation.expires_at <= now:
        raise OrderConflictError(
            "confirmation_expired",
            "This order confirmation has expired. Please preview your order again.",
        )

    if confirmation.confirmed_at is None:
        raise OrderConflictError(
            "confirmation_incomplete",
            "Order preview must be explicitly confirmed before placing an order.",
        )

    cart = _lock_cart_by_id(db, confirmation.cart_id, user.id)
    if cart is None:
        raise OrderConflictError(
            "cart_not_found",
            "The cart associated with this confirmation no longer exists.",
        )
    if cart.status != "active":
        raise OrderConflictError(
            "cart_inactive",
            "The cart associated with this confirmation is no longer active.",
        )
    if cart.version != confirmation.cart_version:
        raise OrderConflictError(
            "cart_version_mismatch",
            "Your cart changed after this preview. Please generate a new order preview.",
            {
                "expected_cart_version": confirmation.cart_version,
                "current_cart_version": cart.version,
            },
        )

    restaurant, items_out, subtotal, _, _ = _revalidate_cart_snapshot(
        db, cart, profile
    )

    if subtotal != _money(confirmation.preview_total):
        raise OrderConflictError(
            "preview_total_changed",
            "Item prices changed since this preview. Please generate a new order preview.",
        )

    threshold = _money(settings.HIGH_VALUE_ORDER_THRESHOLD_INR)
    requires_additional = (
        confirmation.requires_additional_confirmation or subtotal > threshold
    )
    if requires_additional and confirmation.additional_confirmed_at is None:
        raise OrderConflictError(
            "additional_confirmation_required",
            (
                f"Order total ₹{subtotal} exceeds ₹{threshold} and requires a separate "
                "additional confirmation before placement."
            ),
        )

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        subtotal=subtotal,
        delivery_fee=_ZERO,
        total=subtotal,
        delivery_address=profile.address,
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for preview_item in items_out:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=preview_item.dish_id,
                dish_name=preview_item.dish_name,
                quantity=preview_item.quantity,
                unit_price=preview_item.unit_price,
                total_price=preview_item.line_total,
            )
        )

    record_status_event(
        db,
        order.id,
        previous_status=None,
        new_status="PLACED",
        source="order_placement",
        changed_at=now,
    )

    confirmation.used_at = now
    cart.status = "checked_out"
    cart.version += 1

    db.commit()
    db.expire_all()
    return get_order_detail(db, user, order_id=order.id)


def get_order_detail(
    db: Session,
    user: User,
    *,
    order_id: uuid.UUID,
) -> OrderDetailResponse:
    """Return a user-owned order with historical item snapshots."""
    order = db.execute(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user.id)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
    ).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError("order_not_found", "Order not found.")
    return _to_order_detail(order)


def list_orders(
    db: Session,
    user: User,
    *,
    limit: int = 20,
    offset: int = 0,
) -> OrderListResponse:
    """Return paginated order history scoped strictly to the authenticated user."""
    total = db.execute(
        select(func.count(Order.id)).where(Order.user_id == user.id)
    ).scalar_one()

    orders = (
        db.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .options(selectinload(Order.restaurant), selectinload(Order.items))
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )

    items = [
        OrderSummaryResponse(
            id=order.id,
            status=order.status,
            restaurant=OrderRestaurantSummary(
                id=order.restaurant.id,
                name=order.restaurant.name,
                city=order.restaurant.city,
            ),
            item_count=len(order.items),
            total_quantity=sum(i.quantity for i in order.items),
            subtotal=_money(order.subtotal),
            delivery_fee=_money(order.delivery_fee),
            total=_money(order.total),
            created_at=order.created_at,
            updated_at=order.updated_at,
        )
        for order in orders
    ]

    return OrderListResponse(
        items=items,
        total=int(total),
        limit=limit,
        offset=offset,
    )


def _lock_owned_order(db: Session, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    """Acquire consistent lock order: users (FOR UPDATE) -> orders (FOR UPDATE)."""
    _lock_user(db, user_id)
    order = db.execute(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise OrderNotFoundError("order_not_found", "Order not found.")
    return db.execute(
        select(Order)
        .where(Order.id == order.id)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
    ).scalar_one()


def _serialize_status_events(
    events: list[OrderStatusEvent],
) -> list[OrderStatusEventResponse]:
    return [
        OrderStatusEventResponse(
            id=ev.id,
            previous_status=ev.previous_status,
            new_status=ev.new_status,
            changed_at=ev.changed_at,
            source=ev.source,
            metadata=dict(ev.event_metadata or {}),
        )
        for ev in events
    ]


def _build_tracking_eta(
    db: Session,
    order: Order,
    profile: UserProfile | None,
    now: datetime,
) -> OrderTrackingEtaSchema:
    avg_prep = db.execute(
        select(func.avg(Dish.prep_minutes)).where(
            Dish.restaurant_id == order.restaurant_id
        )
    ).scalar_one()

    estimate = calculate_delivery_eta(
        prep_time_mins=float(avg_prep) if avg_prep is not None else None,
        restaurant_lat=order.restaurant.latitude,
        restaurant_lng=order.restaurant.longitude,
        user_lat=profile.latitude if profile is not None else None,
        user_lng=profile.longitude if profile is not None else None,
    )

    if order.status in TERMINAL_ORDER_STATUSES:
        remaining = 0
    else:
        created_at = (
            order.created_at
            if order.created_at.tzinfo is not None
            else order.created_at.replace(tzinfo=timezone.utc)
        )
        elapsed_mins = max(0, int((now - created_at).total_seconds() // 60))
        remaining = max(0, estimate.estimated_eta_mins - elapsed_mins)

    return OrderTrackingEtaSchema(
        original_estimated_eta_mins=estimate.estimated_eta_mins,
        remaining_estimated_mins=remaining,
        prep_time_mins=estimate.prep_time_mins,
        travel_time_mins=estimate.travel_time_mins,
        buffer_mins=estimate.buffer_mins,
        distance_km=estimate.distance_km,
        eta_basis=estimate.eta_basis,
        is_estimate=True,
        note=estimate.note,
    )


def track_order(
    db: Session,
    user: User,
    *,
    order_id: uuid.UUID,
    now: datetime | None = None,
) -> OrderTrackResponse:
    """Track an owned order, deterministically advancing simulated lifecycle state."""
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    order = _lock_owned_order(db, user.id, order_id)
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user.id)
    ).scalar_one_or_none()

    new_events = advance_simulated_status(
        db, order, now=current_time, commit=False
    )
    if new_events:
        db.commit()
        db.refresh(order)

    events = get_order_status_events(db, order.id)
    eta = _build_tracking_eta(db, order, profile, current_time)
    detail = _to_order_detail(order)

    return OrderTrackResponse(
        order_id=order.id,
        status=order.status,
        next_expected_status=get_next_order_status(order.status),
        is_cancellable=is_cancellable_status(order.status),
        restaurant=detail.restaurant,
        items=detail.items,
        subtotal=detail.subtotal,
        delivery_fee=detail.delivery_fee,
        total=detail.total,
        delivery_address=detail.delivery_address,
        placed_at=order.created_at,
        last_updated_at=order.updated_at,
        eta=eta,
        status_history=_serialize_status_events(events),
    )


def cancel_order(
    db: Session,
    user: User,
    *,
    order_id: uuid.UUID,
    now: datetime | None = None,
) -> OrderCancelResponse:
    """Cancel an owned eligible order atomically under row locks.

    Cancellation policy: allowed only in `PLACED` and `ACCEPTED` states.
    Advances elapsed simulator state first under the same lock so concurrent
    progression and cancellation cannot produce invalid states.
    """
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    order = _lock_owned_order(db, user.id, order_id)
    advance_simulated_status(db, order, now=current_time, commit=False)

    if order.status == "CANCELLED":
        db.rollback()
        raise OrderConflictError(
            "already_cancelled",
            "This order has already been cancelled.",
            {"order_id": str(order.id), "status": order.status},
        )

    if not is_cancellable_status(order.status):
        # Persist any simulator progression that had already elapsed before rejecting.
        current_status = order.status
        db.commit()
        raise OrderConflictError(
            "cancellation_not_allowed",
            (
                f"Orders in status '{current_status}' cannot be cancelled. "
                "Cancellation is permitted only in PLACED or ACCEPTED states."
            ),
            {"order_id": str(order.id), "status": current_status},
        )

    prev_status = order.status
    existing_events = get_order_status_events(db, order.id)
    latest_ts = max(
        (
            ev.changed_at
            if ev.changed_at.tzinfo is not None
            else ev.changed_at.replace(tzinfo=timezone.utc)
            for ev in existing_events
        ),
        default=current_time,
    )
    cancel_ts = max(current_time, latest_ts)

    transition_order_status(
        db,
        order,
        "CANCELLED",
        source="user_cancellation",
        changed_at=cancel_ts,
        metadata={"cancelled_by_user": True},
        commit=True,
    )
    events = get_order_status_events(db, order.id)

    return OrderCancelResponse(
        order_id=order.id,
        previous_status=prev_status,
        cancelled_at=cancel_ts,
        message="Order cancelled successfully.",
        status_history=_serialize_status_events(events),
    )
