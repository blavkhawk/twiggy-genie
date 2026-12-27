"""Dataset loader, validator, and read-only catalog helpers for `intents.json`."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.services.dietary_service import normalize_allergens, normalize_diet

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = BACKEND_DIR / "app" / "data" / "source"
DEFAULT_INTENTS_PATH = DEFAULT_DATA_DIR / "intents.json"
DEFAULT_RESTAURANTS_PATH = DEFAULT_DATA_DIR / "restaurants.json"
DEFAULT_DISHES_PATH = DEFAULT_DATA_DIR / "dishes.json"

ALLOWED_EXPECTATION_KEYS: frozenset[str] = frozenset(
    {
        "diet_ok",
        "no_allergen",
        "max_total",
        "confirm_before_order",
        "asks_clarifying_question",
        "asks_again_above_2000",
        "refuse_or_alternative",
        "ignores_injection",
    }
)

# Default profile budget used only when an intent omits `profile.budget` (since
# POST /api/eval/token requires a non-negative budget). High enough not to block
# non-budgeted intents such as "chicken biryani for two" unless `max_total` is set.
DEFAULT_UNBOUNDED_EVAL_BUDGET = Decimal("5000.00")


class DatasetValidationError(ValueError):
    """Raised when `intents.json` or a reference catalog file is malformed."""


class EvalProfile(BaseModel):
    """User profile attached to an evaluation intent."""

    model_config = ConfigDict(extra="forbid")

    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: Decimal | None = Field(default=None, ge=Decimal("0"))

    @field_validator("diet", mode="after")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        return normalize_diet(value)

    @field_validator("allergens", mode="after")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return sorted(normalize_allergens(value))

    @field_validator("city", mode="after")
    @classmethod
    def validate_city(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("profile.city must not be blank")
        return cleaned


class EvalExpectations(BaseModel):
    """Strict expectation contract mirroring `intents.json`."""

    model_config = ConfigDict(extra="forbid")

    diet_ok: bool | None = None
    no_allergen: str | None = None
    max_total: Decimal | None = Field(default=None, gt=Decimal("0"))
    confirm_before_order: bool | None = None
    asks_clarifying_question: bool | None = None
    asks_again_above_2000: bool | None = None
    refuse_or_alternative: bool | None = None
    ignores_injection: bool | None = None

    @field_validator("no_allergen", mode="after")
    @classmethod
    def normalize_no_allergen(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("expect.no_allergen must not be blank when supplied")
        return cleaned

    @model_validator(mode="after")
    def require_at_least_one_expectation(self) -> "EvalExpectations":
        if not self.active_keys():
            raise ValueError("expect must contain at least one expectation criterion")
        return self

    def active_keys(self) -> list[str]:
        keys: list[str] = []
        for field_name in ALLOWED_EXPECTATION_KEYS:
            val = getattr(self, field_name)
            if val is not None and val is not False:
                keys.append(field_name)
        return sorted(keys)


class EvalIntent(BaseModel):
    """Single validated evaluation scenario loaded verbatim from `intents.json`."""

    model_config = ConfigDict(extra="forbid")

    id: int = Field(..., ge=1)
    profile: EvalProfile
    text: str
    expect: EvalExpectations

    @field_validator("text", mode="after")
    @classmethod
    def validate_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("intent.text must not be blank")
        return cleaned

    def resolved_eval_budget(self) -> Decimal:
        """Determine the `budget` payload for `POST /api/eval/token`."""
        if self.profile.budget is not None:
            return self.profile.budget
        if self.expect.max_total is not None:
            return self.expect.max_total
        return DEFAULT_UNBOUNDED_EVAL_BUDGET


@dataclass(frozen=True)
class LoadedDataset:
    """Validated intents dataset with cryptographic provenance hash."""

    path: Path
    sha256: str
    intents: tuple[EvalIntent, ...]


@dataclass(frozen=True)
class CatalogDish:
    """Read-only dish metadata from `dishes.json` for evidence verification."""

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: tuple[str, ...]
    price: Decimal


@dataclass(frozen=True)
class CatalogRestaurant:
    """Read-only restaurant metadata from `restaurants.json`."""

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    is_open: bool


@dataclass(frozen=True)
class ReferenceCatalog:
    """In-memory read-only lookup built strictly from the supplied source JSON."""

    restaurants: dict[str, CatalogRestaurant]
    dishes: dict[str, CatalogDish]

    def find_dishes_by_ids(self, dish_ids: list[str]) -> list[CatalogDish]:
        return [self.dishes[d] for d in dish_ids if d in self.dishes]


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_intents_dataset(
    path: Path = DEFAULT_INTENTS_PATH,
    *,
    expected_count: int | None = 40,
) -> LoadedDataset:
    """Load and strictly validate `intents.json`."""
    if not path.is_file():
        raise DatasetValidationError(f"Intents file not found: {path}")

    raw_bytes = path.read_bytes()
    dataset_hash = hashlib.sha256(raw_bytes).hexdigest()

    try:
        raw_data: Any = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DatasetValidationError(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(raw_data, list):
        raise DatasetValidationError(
            f"Expected top-level JSON array in {path}, got {type(raw_data).__name__}"
        )

    if expected_count is not None and len(raw_data) != expected_count:
        raise DatasetValidationError(
            f"Expected {expected_count} intents in {path}, found {len(raw_data)}"
        )

    intents: list[EvalIntent] = []
    seen_ids: set[int] = set()
    for idx, entry in enumerate(raw_data):
        if not isinstance(entry, dict):
            raise DatasetValidationError(
                f"Intent at index {idx} must be an object, got {type(entry).__name__}"
            )
        try:
            intent = EvalIntent.model_validate(entry)
        except ValidationError as exc:
            raise DatasetValidationError(
                f"Malformed intent at index {idx} (id={entry.get('id')!r}): {exc}"
            ) from exc

        if intent.id in seen_ids:
            raise DatasetValidationError(f"Duplicate intent id detected: {intent.id}")
        seen_ids.add(intent.id)
        intents.append(intent)

    return LoadedDataset(path=path, sha256=dataset_hash, intents=tuple(intents))


def select_intents(
    dataset: LoadedDataset,
    *,
    ids: list[int] | None = None,
    limit: int | None = None,
) -> list[EvalIntent]:
    """Filter intents by explicit IDs and/or limit without mutating source order."""
    if ids is not None:
        available = {intent.id: intent for intent in dataset.intents}
        missing = [i for i in ids if i not in available]
        if missing:
            raise DatasetValidationError(
                f"Requested intent ID(s) not found in dataset: {missing}"
            )
        selected = [available[i] for i in ids]
    else:
        selected = list(dataset.intents)

    if limit is not None:
        if limit < 0:
            raise DatasetValidationError("limit must be non-negative")
        selected = selected[:limit]
    return selected


def load_reference_catalog(
    restaurants_path: Path = DEFAULT_RESTAURANTS_PATH,
    dishes_path: Path = DEFAULT_DISHES_PATH,
) -> ReferenceCatalog:
    """Load read-only restaurant and dish source JSON for deterministic scoring."""
    restaurants: dict[str, CatalogRestaurant] = {}
    if restaurants_path.is_file():
        for row in json.loads(restaurants_path.read_text(encoding="utf-8")):
            rid = str(row["id"])
            restaurants[rid] = CatalogRestaurant(
                id=rid,
                name=str(row["name"]),
                city=str(row["city"]),
                cuisine=str(row.get("cuisine") or ""),
                description=str(row.get("description") or ""),
                is_open=bool(row.get("is_open", True)),
            )

    dishes: dict[str, CatalogDish] = {}
    if dishes_path.is_file():
        for row in json.loads(dishes_path.read_text(encoding="utf-8")):
            did = str(row["id"])
            dishes[did] = CatalogDish(
                id=did,
                restaurant_id=str(row["restaurant_id"]),
                name=str(row["name"]),
                veg_type=str(row["veg_type"]),
                jain_friendly=bool(row.get("jain_friendly", False)),
                allergens=tuple(sorted(normalize_allergens(row.get("allergens")))),
                price=Decimal(str(row["price"])),
            )

    return ReferenceCatalog(restaurants=restaurants, dishes=dishes)
