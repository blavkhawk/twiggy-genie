"""Pydantic request schema for POST /api/eval/token."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.services.dietary_service import normalize_allergens, normalize_diet


class EvalTokenRequest(BaseModel):
    """Request payload for creating an isolated evaluation user and Bearer JWT.

    - `diet` must belong to `SUPPORTED_DIETS`.
    - `allergens` is normalized via `dietary_service.normalize_allergens`.
    - `city` must be non-empty after trimming.
    - `budget` must be >= 0.
    - Client-supplied user IDs are never accepted or used for identity.
    """

    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(..., max_length=100)
    budget: Decimal = Field(..., ge=Decimal("0"))

    @field_validator("diet", mode="after")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        return normalize_diet(value)

    @field_validator("allergens", mode="after")
    @classmethod
    def clean_allergens(cls, value: list[str]) -> list[str]:
        return sorted(normalize_allergens(value))

    @field_validator("city", mode="after")
    @classmethod
    def validate_city(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("City must not be blank")
        return cleaned
