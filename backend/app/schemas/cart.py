"""Pydantic request and response schemas for authenticated cart management."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, StrictInt, field_validator

MAX_ITEM_QUANTITY = 20


class CartItemAddRequest(BaseModel):
    """Add a canonical dish to the authenticated user's active cart.

    Any client-supplied price, subtotal, or user_id fields are ignored.
    """

    dish_id: str = Field(..., max_length=32)
    quantity: StrictInt = Field(default=1, ge=1, le=MAX_ITEM_QUANTITY)

    @field_validator("dish_id", mode="after")
    @classmethod
    def validate_dish_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("dish_id must not be blank")
        return cleaned


class CartItemUpdateRequest(BaseModel):
    """Set the quantity of an existing cart item."""

    quantity: StrictInt = Field(..., ge=1, le=MAX_ITEM_QUANTITY)


class CartRestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    is_open: bool
    availability_status: Literal["open", "closed"]


class CartItemResponse(BaseModel):
    item_id: uuid.UUID
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    allergens_unverified: bool
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    warnings: list[str]


class CartResponse(BaseModel):
    cart_id: uuid.UUID | None = None
    cart_version: int | None = None
    status: Literal["empty", "active"]
    restaurant: CartRestaurantSummary | None = None
    items: list[CartItemResponse]
    item_count: int
    total_quantity: int
    subtotal: Decimal
    budget: Decimal
    remaining_budget: Decimal
    budget_scope: str = (
        "Budget check covers item subtotal only (excludes delivery fees and taxes)."
    )
    warnings: list[str]


class CartClearResponse(BaseModel):
    cleared: bool
    message: str
    cart_id: uuid.UUID | None = None
    cart_version: int | None = None
    item_count: int = 0
    subtotal: Decimal = Decimal("0.00")
