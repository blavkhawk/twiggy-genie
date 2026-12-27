"""Pydantic schemas for order preview and explicit two-step confirmation."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class OrderConfirmRequest(BaseModel):
    """Explicit user approval request for a previously generated preview.

    Any client-supplied total, price, restaurant_id, or user_id fields are ignored.
    """

    confirmation_id: str = Field(..., max_length=256)
    additional_confirmation: bool = False

    @field_validator("confirmation_id", mode="after")
    @classmethod
    def validate_confirmation_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("confirmation_id must not be blank")
        return cleaned


class OrderPreviewRestaurantSummary(BaseModel):
    id: str
    name: str
    city: str
    is_open: bool
    availability_status: Literal["open", "closed"]
    description_untrusted: bool = True


class OrderPreviewItemResponse(BaseModel):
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


class OrderPreviewResponse(BaseModel):
    """Structured order preview response (never represents a placed order)."""

    is_preview: bool = True
    order_placed: bool = False
    confirmation_id: str
    confirmation_expires_at: datetime
    status: Literal["pending_confirmation"] = "pending_confirmation"
    cart_id: uuid.UUID
    cart_version: int
    restaurant: OrderPreviewRestaurantSummary
    items: list[OrderPreviewItemResponse]
    item_count: int
    total_quantity: int
    subtotal: Decimal
    total: Decimal
    total_scope: str = (
        "Total currently reflects item subtotal only (excludes delivery fees and taxes)."
    )
    budget: Decimal
    remaining_budget: Decimal
    high_value_threshold: Decimal
    requires_additional_confirmation: bool
    confirmation_complete: bool = False
    warnings: list[str]
    unverified_allergen_warnings: list[str]


class OrderConfirmResponse(BaseModel):
    """Result of explicit user approval (does NOT place or consume the order)."""

    order_placed: bool = False
    confirmation_consumed: bool = False
    status: Literal["awaiting_additional_confirmation", "confirmed"]
    message: str
    cart_id: uuid.UUID
    cart_version: int
    confirmation_expires_at: datetime
    confirmed_at: datetime
    additional_confirmed_at: datetime | None = None
    subtotal: Decimal
    total: Decimal
    total_scope: str = (
        "Total currently reflects item subtotal only (excludes delivery fees and taxes)."
    )
    high_value_threshold: Decimal
    requires_additional_confirmation: bool
    confirmation_complete: bool
    warnings: list[str]


class OrderPlaceRequest(BaseModel):
    """Place a fully approved order using its confirmation ID.

    Any client-supplied prices, totals, restaurant_id, or user_id fields are ignored.
    """

    confirmation_id: str = Field(..., max_length=256)

    @field_validator("confirmation_id", mode="after")
    @classmethod
    def validate_confirmation_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("confirmation_id must not be blank")
        return cleaned


class OrderRestaurantSummary(BaseModel):
    id: str
    name: str
    city: str


class OrderItemSnapshotResponse(BaseModel):
    id: uuid.UUID
    dish_id: str | None = None
    dish_name: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal


class OrderDetailResponse(BaseModel):
    id: uuid.UUID
    status: str
    restaurant: OrderRestaurantSummary
    items: list[OrderItemSnapshotResponse]
    item_count: int
    total_quantity: int
    subtotal: Decimal
    delivery_fee: Decimal
    total: Decimal
    total_scope: str = (
        "Total currently reflects item subtotal only (delivery_fee is 0.00; excludes taxes)."
    )
    delivery_address: str | None = None
    created_at: datetime
    updated_at: datetime


class OrderSummaryResponse(BaseModel):
    id: uuid.UUID
    status: str
    restaurant: OrderRestaurantSummary
    item_count: int
    total_quantity: int
    subtotal: Decimal
    delivery_fee: Decimal
    total: Decimal
    created_at: datetime
    updated_at: datetime


class OrderListResponse(BaseModel):
    items: list[OrderSummaryResponse]
    total: int
    limit: int
    offset: int


class OrderStatusEventResponse(BaseModel):
    id: uuid.UUID
    previous_status: str | None = None
    new_status: str
    changed_at: datetime
    source: str
    metadata: dict = Field(default_factory=dict)


class OrderTrackingEtaSchema(BaseModel):
    original_estimated_eta_mins: int
    remaining_estimated_mins: int
    prep_time_mins: int
    travel_time_mins: int
    buffer_mins: int
    distance_km: float | None = None
    eta_basis: Literal["distance_and_prep", "fallback_no_coordinates"]
    is_estimate: bool = True
    note: str


class OrderTrackResponse(BaseModel):
    order_id: uuid.UUID
    status: str
    next_expected_status: str | None = None
    is_cancellable: bool
    is_simulated: bool = True
    simulation_note: str = (
        "Order statuses are deterministically simulated from elapsed time since placement "
        "and do NOT represent real-time external restaurant or delivery-partner events."
    )
    restaurant: OrderRestaurantSummary
    items: list[OrderItemSnapshotResponse]
    subtotal: Decimal
    delivery_fee: Decimal
    total: Decimal
    delivery_address: str | None = None
    placed_at: datetime
    last_updated_at: datetime
    eta: OrderTrackingEtaSchema
    status_history: list[OrderStatusEventResponse]


class OrderCancelResponse(BaseModel):
    order_id: uuid.UUID
    previous_status: str
    status: Literal["CANCELLED"] = "CANCELLED"
    cancelled_at: datetime
    message: str
    refund_note: str = (
        "No payment gateway or refund processing is implemented in this environment."
    )
    status_history: list[OrderStatusEventResponse]
