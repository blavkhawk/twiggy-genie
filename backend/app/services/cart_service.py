"""Shared authenticated cart management service.

Business rules enforced deterministically here (reusable by REST API & MCP):
- Per-user isolation: identity is always the verified `User.id`.
- Single-restaurant cart: adding a dish from another restaurant while the
  active cart contains items raises `CartConflictError` (HTTP 409).
- Restaurant availability: additions and quantity updates on closed restaurants
  raise `CartConflictError` (HTTP 409). Removals and clears remain allowed.
- Dietary & allergen safety: delegates to `dietary_service` on every add/update.
  Empty allergen metadata emits `ALLERGEN_UNVERIFIED_WARNING`.
- Quantity cap: integer `1..MAX_ITEM_QUANTITY` (20 per dish line).
- Budget enforcement: `sum(db_dish_price * quantity) <= profile.default_budget`
  using `Decimal` arithmetic. Client-supplied prices are never accepted.
- Concurrency & versioning: acquires a per-user row lock (`SELECT id FROM users
  WHERE id = :uid FOR UPDATE`) inside the transaction before creating/mutating
  carts, preventing duplicate active carts and lost `cart.version` updates.
  New carts start at `version=1`; every subsequent mutation increments `version`
  by 1. Read-only operations never change `version`.
"""

from __future__ import annotations

import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User, UserProfile
from app.schemas.cart import (
    MAX_ITEM_QUANTITY,
    CartClearResponse,
    CartItemResponse,
    CartResponse,
    CartRestaurantSummary,
)
from app.services.dietary_service import (
    ALLERGEN_UNVERIFIED_WARNING,
    evaluate_dish_eligibility,
)

_TWO_PLACES = Decimal("0.01")
_ZERO = Decimal("0.00")


class CartError(Exception):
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


class CartNotFoundError(CartError):
    pass


class CartConflictError(CartError):
    pass


class CartGuardrailError(CartError):
    pass


def _money(value: Decimal | int | float) -> Decimal:
    return Decimal(str(value)).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)


def _lock_user_for_cart_mutation(db: Session, user_id: uuid.UUID) -> None:
    """Serialize all cart mutations for a user via PostgreSQL row-level locking."""
    db.execute(select(User.id).where(User.id == user_id).with_for_update())


def _get_profile(db: Session, user_id: uuid.UUID) -> UserProfile:
    profile = db.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    ).scalar_one_or_none()
    if profile is None:
        raise CartNotFoundError("profile_not_found", "User profile not found")
    return profile


def _get_active_cart(db: Session, user_id: uuid.UUID) -> Cart | None:
    return (
        db.execute(
            select(Cart)
            .where(Cart.user_id == user_id, Cart.status == "active")
            .options(
                selectinload(Cart.restaurant),
                selectinload(Cart.items).selectinload(CartItem.dish),
            )
            .order_by(Cart.created_at.asc())
            .limit(1)
        )
        .scalars()
        .first()
    )


def _get_dish_with_restaurant(
    db: Session, dish_id: str
) -> tuple[Dish, Restaurant]:
    row = db.execute(
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Dish.id == dish_id)
    ).one_or_none()
    if row is None:
        raise CartNotFoundError(
            "dish_not_found", f"Dish '{dish_id}' was not found"
        )
    return row[0], row[1]


def _validate_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise CartConflictError(
            "restaurant_closed",
            f"Restaurant '{restaurant.name}' is currently closed and cannot accept items.",
            {"restaurant_id": restaurant.id},
        )


def _validate_dish_for_profile(dish: Dish, profile: UserProfile) -> None:
    result = evaluate_dish_eligibility(dish, profile.diet, profile.allergens)
    if not result.allowed:
        raise CartGuardrailError(
            "dish_ineligible",
            f"Dish '{dish.name}' ({dish.id}) is not eligible for your dietary/allergen profile.",
            {
                "dish_id": dish.id,
                "diet": profile.diet,
                "allergen_conflicts": list(result.allergen_conflicts),
                "reasons": list(result.reasons),
            },
        )


def _check_budget(candidate_subtotal: Decimal, profile: UserProfile) -> None:
    budget = _money(profile.default_budget)
    if candidate_subtotal > budget:
        raise CartGuardrailError(
            "budget_exceeded",
            (
                f"Cart subtotal ₹{candidate_subtotal} exceeds your saved budget "
                f"of ₹{budget}."
            ),
            {
                "subtotal": str(candidate_subtotal),
                "budget": str(budget),
                "remaining_budget": str(_money(budget - candidate_subtotal)),
            },
        )


def _build_cart_response(cart: Cart | None, profile: UserProfile) -> CartResponse:
    budget = _money(profile.default_budget)
    if cart is None:
        return CartResponse(
            cart_id=None,
            cart_version=None,
            status="empty",
            restaurant=None,
            items=[],
            item_count=0,
            total_quantity=0,
            subtotal=_ZERO,
            budget=budget,
            remaining_budget=budget,
            warnings=[],
        )

    cart_warnings: list[str] = []
    if not cart.restaurant.is_open:
        cart_warnings.append(
            f"Restaurant '{cart.restaurant.name}' is currently closed. "
            "Orders cannot be placed while it is closed."
        )

    has_unverified_item = False
    items_out: list[CartItemResponse] = []
    subtotal = _ZERO
    total_qty = 0

    for item in sorted(cart.items, key=lambda i: (i.created_at, str(i.id))):
        dish = item.dish
        eligibility = evaluate_dish_eligibility(dish, profile.diet, profile.allergens)
        unit_price = _money(dish.price)
        line_total = _money(unit_price * item.quantity)
        subtotal += line_total
        total_qty += item.quantity

        item_warnings = list(eligibility.warnings)
        if eligibility.allergens_unverified:
            has_unverified_item = True
        if not eligibility.allowed:
            item_warnings.extend(eligibility.reasons)

        items_out.append(
            CartItemResponse(
                item_id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
                allergens_unverified=eligibility.allergens_unverified,
                quantity=item.quantity,
                unit_price=unit_price,
                line_total=line_total,
                warnings=item_warnings,
            )
        )

    if has_unverified_item:
        cart_warnings.append(ALLERGEN_UNVERIFIED_WARNING)

    subtotal = _money(subtotal)
    remaining = _money(budget - subtotal)

    return CartResponse(
        cart_id=cart.id,
        cart_version=cart.version,
        status="active",
        restaurant=CartRestaurantSummary(
            id=cart.restaurant.id,
            name=cart.restaurant.name,
            city=cart.restaurant.city,
            is_open=cart.restaurant.is_open,
            availability_status="open" if cart.restaurant.is_open else "closed",
        ),
        items=items_out,
        item_count=len(items_out),
        total_quantity=total_qty,
        subtotal=subtotal,
        budget=budget,
        remaining_budget=remaining,
        warnings=cart_warnings,
    )


def get_cart(db: Session, user: User) -> CartResponse:
    """Read-only retrieval of the authenticated user's active cart."""
    profile = _get_profile(db, user.id)
    cart = _get_active_cart(db, user.id)
    return _build_cart_response(cart, profile)


def add_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
) -> CartResponse:
    """Add a canonical dish (or increment existing quantity) inside one transaction."""
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise CartGuardrailError("invalid_quantity", "Quantity must be a positive integer.")
    if quantity > MAX_ITEM_QUANTITY:
        raise CartGuardrailError(
            "max_quantity_exceeded",
            f"Quantity cannot exceed {MAX_ITEM_QUANTITY} per item.",
            {"max_quantity": MAX_ITEM_QUANTITY},
        )

    _lock_user_for_cart_mutation(db, user.id)
    profile = _get_profile(db, user.id)
    dish, restaurant = _get_dish_with_restaurant(db, dish_id)

    _validate_restaurant_open(restaurant)
    _validate_dish_for_profile(dish, profile)

    cart = _get_active_cart(db, user.id)
    existing_item: CartItem | None = None
    is_new_cart = False

    if cart is not None:
        if cart.items and cart.restaurant_id != restaurant.id:
            raise CartConflictError(
                "different_restaurant",
                (
                    f"Your active cart already contains items from '{cart.restaurant.name}' "
                    f"({cart.restaurant_id}). Clear your cart before adding dishes from "
                    f"'{restaurant.name}' ({restaurant.id})."
                ),
                {
                    "active_restaurant_id": cart.restaurant_id,
                    "requested_restaurant_id": restaurant.id,
                },
            )
        if not cart.items and cart.restaurant_id != restaurant.id:
            cart.restaurant_id = restaurant.id
            cart.restaurant = restaurant

        for item in cart.items:
            if item.dish_id == dish.id:
                existing_item = item
                break
    else:
        is_new_cart = True

    new_quantity = (existing_item.quantity + quantity) if existing_item else quantity
    if new_quantity > MAX_ITEM_QUANTITY:
        raise CartGuardrailError(
            "max_quantity_exceeded",
            f"Total quantity for '{dish.name}' cannot exceed {MAX_ITEM_QUANTITY}.",
            {
                "dish_id": dish.id,
                "requested_total_quantity": new_quantity,
                "max_quantity": MAX_ITEM_QUANTITY,
            },
        )

    # Calculate candidate subtotal using authoritative database prices.
    candidate_subtotal = _ZERO
    if cart is not None:
        for item in cart.items:
            if existing_item is not None and item.id == existing_item.id:
                continue
            candidate_subtotal += _money(item.dish.price) * item.quantity
    candidate_subtotal += _money(dish.price) * new_quantity
    candidate_subtotal = _money(candidate_subtotal)

    _check_budget(candidate_subtotal, profile)

    if is_new_cart:
        cart = Cart(
            user_id=user.id,
            restaurant_id=restaurant.id,
            status="active",
            version=1,
        )
        db.add(cart)
        db.flush()
    else:
        assert cart is not None
        cart.version += 1

    if existing_item is not None:
        existing_item.quantity = new_quantity
    else:
        new_item = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=new_quantity)
        db.add(new_item)

    db.commit()
    db.expire_all()
    refreshed_cart = _get_active_cart(db, user.id)
    refreshed_profile = _get_profile(db, user.id)
    return _build_cart_response(refreshed_cart, refreshed_profile)


def update_cart_item_quantity(
    db: Session,
    user: User,
    *,
    item_id: uuid.UUID,
    quantity: int,
) -> CartResponse:
    """Update quantity of an owned active cart item with full revalidation."""
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise CartGuardrailError("invalid_quantity", "Quantity must be a positive integer.")
    if quantity > MAX_ITEM_QUANTITY:
        raise CartGuardrailError(
            "max_quantity_exceeded",
            f"Quantity cannot exceed {MAX_ITEM_QUANTITY} per item.",
            {"max_quantity": MAX_ITEM_QUANTITY},
        )

    _lock_user_for_cart_mutation(db, user.id)
    profile = _get_profile(db, user.id)
    cart = _get_active_cart(db, user.id)

    target_item: CartItem | None = None
    if cart is not None:
        for item in cart.items:
            if item.id == item_id:
                target_item = item
                break

    if cart is None or target_item is None:
        raise CartNotFoundError(
            "cart_item_not_found", "Cart item not found in your active cart"
        )

    dish, restaurant = _get_dish_with_restaurant(db, target_item.dish_id)
    _validate_restaurant_open(restaurant)
    _validate_dish_for_profile(dish, profile)

    candidate_subtotal = _ZERO
    for item in cart.items:
        qty = quantity if item.id == target_item.id else item.quantity
        candidate_subtotal += _money(item.dish.price) * qty
    candidate_subtotal = _money(candidate_subtotal)

    _check_budget(candidate_subtotal, profile)

    target_item.quantity = quantity
    cart.version += 1

    db.commit()
    db.expire_all()
    refreshed_cart = _get_active_cart(db, user.id)
    refreshed_profile = _get_profile(db, user.id)
    return _build_cart_response(refreshed_cart, refreshed_profile)


def remove_cart_item(
    db: Session,
    user: User,
    *,
    item_id: uuid.UUID,
) -> CartResponse:
    """Remove an owned active cart item (allowed even if the restaurant is closed)."""
    _lock_user_for_cart_mutation(db, user.id)
    profile = _get_profile(db, user.id)
    cart = _get_active_cart(db, user.id)

    target_item: CartItem | None = None
    if cart is not None:
        for item in cart.items:
            if item.id == item_id:
                target_item = item
                break

    if cart is None or target_item is None:
        raise CartNotFoundError(
            "cart_item_not_found", "Cart item not found in your active cart"
        )

    db.delete(target_item)
    cart.version += 1

    db.commit()
    db.expire_all()
    refreshed_cart = _get_active_cart(db, user.id)
    refreshed_profile = _get_profile(db, user.id)
    return _build_cart_response(refreshed_cart, refreshed_profile)


def clear_cart(db: Session, user: User) -> CartClearResponse:
    """Clear the authenticated user's active cart (allowed even if restaurant closed)."""
    _lock_user_for_cart_mutation(db, user.id)
    cart = _get_active_cart(db, user.id)

    if cart is None:
        return CartClearResponse(
            cleared=False,
            message="Cart is already empty",
            cart_id=None,
            cart_version=None,
            item_count=0,
            subtotal=_ZERO,
        )

    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.status = "abandoned"
    cart.version += 1
    cart_id = cart.id
    cart_version = cart.version

    db.commit()
    return CartClearResponse(
        cleared=True,
        message="Cart cleared",
        cart_id=cart_id,
        cart_version=cart_version,
        item_count=0,
        subtotal=_ZERO,
    )
