"""Pydantic schemas for authenticated user profile retrieval and updates."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.dietary_service import normalize_allergens, normalize_diet

NON_NULLABLE_PROFILE_FIELDS = ("city", "diet", "allergens", "default_budget")


class ProfileUpdateRequest(BaseModel):
    """Partial/selective profile update payload for PUT /api/users/me/profile.

    - Omitted fields remain unchanged.
    - Nullable fields (`address`, `latitude`, `longitude`) may be cleared by
      passing explicit `null`.
    - Non-nullable fields (`city`, `diet`, `allergens`, `default_budget`)
      reject explicit `null` with HTTP 422.
    """

    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(
        default=None, ge=-180, le=180, allow_inf_nan=False
    )
    diet: str | None = Field(default=None)
    allergens: list[str] | None = Field(default=None)
    default_budget: Decimal | None = Field(default=None, ge=Decimal("0"))

    @field_validator("city", mode="after")
    @classmethod
    def validate_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("City must not be blank")
        return cleaned

    @field_validator("address", mode="after")
    @classmethod
    def normalize_address(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("diet", mode="after")
    @classmethod
    def validate_diet(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_diet(value)

    @field_validator("allergens", mode="after")
    @classmethod
    def clean_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return sorted(normalize_allergens(value))

    @model_validator(mode="after")
    def reject_null_for_non_nullable_fields(self) -> "ProfileUpdateRequest":
        for field_name in NON_NULLABLE_PROFILE_FIELDS:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Field '{field_name}' cannot be null")
        return self


class ProfileResponse(BaseModel):
    """Public profile representation — never includes credentials or password hashes."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    city: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    diet: str
    allergens: list[str]
    default_budget: Decimal
    created_at: datetime
    updated_at: datetime
