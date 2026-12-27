"""Pydantic schemas for authentication requests and responses."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.user import SUPPORTED_DIETS
from app.services.dietary_service import normalize_allergens


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    city: str = Field(..., min_length=1, max_length=100)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: Decimal = Field(default=Decimal("500.00"), ge=Decimal("0"))

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("city", mode="after")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("City must not be blank")
        return cleaned

    @field_validator("diet", mode="after")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in SUPPORTED_DIETS:
            raise ValueError(
                f"Unsupported diet '{value}'. Supported: {', '.join(SUPPORTED_DIETS)}"
            )
        return normalized

    @field_validator("allergens", mode="after")
    @classmethod
    def clean_allergens(cls, value: list[str]) -> list[str]:
        return sorted(normalize_allergens(value))


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email", mode="after")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    city: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    diet: str
    allergens: list[str]
    default_budget: Decimal


class UserResponse(BaseModel):
    """Public user representation — never includes `password_hash`."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    is_active: bool
    created_at: datetime
    profile: UserProfileResponse | None = None
