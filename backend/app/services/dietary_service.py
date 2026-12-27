"""Centralized dietary eligibility and allergen safety rules for Twiggy Genie.

All API routes, Commerce services, MCP tools, and agent guardrails MUST call
these functions instead of duplicating dietary or allergen checks.

Dataset classifications (`Dish.veg_type`):
    - veg
    - egg
    - nonveg

User dietary preferences (`UserProfile.diet`):
    - veg        -> veg only
    - jain       -> veg only AND jain_friendly is True
    - eggetarian -> veg and egg
    - nonveg     -> veg, egg, and nonveg

Safety notes:
    - Allergen checking is evaluated independently of dietary eligibility.
    - An empty `dish.allergens` list is NOT proof of medical allergen safety.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from app.models.user import SUPPORTED_DIETS

DISH_VEG_TYPES: frozenset[str] = frozenset({"veg", "egg", "nonveg"})

DIET_ALLOWED_VEG_TYPES: dict[str, frozenset[str]] = {
    "veg": frozenset({"veg"}),
    "jain": frozenset({"veg"}),
    "eggetarian": frozenset({"veg", "egg"}),
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
}

ALLERGEN_UNVERIFIED_WARNING = (
    "Empty allergen metadata does not confirm this dish is medically verified "
    "allergen-free. Please verify ingredients directly with the restaurant."
)


class DishLike(Protocol):
    veg_type: str
    jain_friendly: bool
    allergens: Iterable[str] | None


@dataclass(frozen=True)
class DishEligibilityResult:
    """Structured outcome of independent dietary and allergen checks."""

    allowed: bool
    diet_compatible: bool
    allergen_conflicts: tuple[str, ...]
    allergens_unverified: bool
    reasons: tuple[str, ...]
    warnings: tuple[str, ...]


def normalize_diet(diet: str) -> str:
    """Validate and normalize a user dietary preference."""
    if not isinstance(diet, str):
        raise ValueError(f"Diet must be a string, got {type(diet).__name__}")
    normalized = diet.strip().lower()
    if normalized not in SUPPORTED_DIETS:
        raise ValueError(
            f"Unsupported diet {diet!r}. Supported values: {', '.join(SUPPORTED_DIETS)}"
        )
    return normalized


def normalize_veg_type(veg_type: str | None) -> str:
    """Normalize a dish `veg_type` classification."""
    if not isinstance(veg_type, str):
        return ""
    return veg_type.strip().lower()


def normalize_allergens(allergens: Iterable[str] | None) -> frozenset[str]:
    """Normalize an iterable of allergen names into a lowercase frozenset."""
    if allergens is None:
        return frozenset()
    if isinstance(allergens, (str, bytes)):
        raise ValueError("Allergens must be an iterable of strings, not a single string")

    cleaned: set[str] = set()
    for item in allergens:
        if not isinstance(item, str):
            raise ValueError(
                f"Each allergen must be a string, got {type(item).__name__}"
            )
        token = item.strip().lower()
        if token:
            cleaned.add(token)
    return frozenset(cleaned)


def has_unverified_allergen_metadata(dish: DishLike) -> bool:
    """Return True when the dish has no recorded allergens.

    An empty allergen list must NOT be treated as medically verified allergen-free.
    """
    return len(normalize_allergens(dish.allergens)) == 0


def is_diet_compatible(dish: DishLike, diet: str) -> bool:
    """Return True if the dish satisfies the user's dietary preference.

    - veg: allows `veg` only
    - jain: allows `veg` only AND requires `jain_friendly=True`
    - eggetarian: allows `veg` and `egg`
    - nonveg: allows `veg`, `egg`, and `nonveg`
    - Unknown/invalid dish `veg_type` values fail closed (return False).
    """
    normalized_diet = normalize_diet(diet)
    veg_type = normalize_veg_type(dish.veg_type)

    if veg_type not in DIET_ALLOWED_VEG_TYPES[normalized_diet]:
        return False
    if normalized_diet == "jain":
        return dish.jain_friendly is True
    return True


def find_allergen_conflicts(
    dish: DishLike, allergens: Iterable[str] | None
) -> list[str]:
    """Return sorted listed allergens present on the dish that conflict with user allergens."""
    dish_allergens = normalize_allergens(dish.allergens)
    user_allergens = normalize_allergens(allergens)
    if not dish_allergens or not user_allergens:
        return []
    return sorted(dish_allergens & user_allergens)


def has_allergen_conflict(
    dish: DishLike, allergens: Iterable[str] | None
) -> bool:
    """Return True if the dish's recorded allergens intersect the user's allergens.

    Evaluated independently of dietary eligibility.
    """
    return bool(find_allergen_conflicts(dish, allergens))


def evaluate_dish_eligibility(
    dish: DishLike,
    diet: str,
    allergens: Iterable[str] | None = None,
) -> DishEligibilityResult:
    """Evaluate dietary compatibility and allergen conflicts independently."""
    normalized_diet = normalize_diet(diet)
    user_allergens = normalize_allergens(allergens)

    diet_ok = is_diet_compatible(dish, normalized_diet)
    conflicts = tuple(find_allergen_conflicts(dish, user_allergens))
    allergens_unverified = has_unverified_allergen_metadata(dish)

    reasons: list[str] = []
    if not diet_ok:
        veg_type = normalize_veg_type(dish.veg_type) or "unknown"
        if normalized_diet == "jain" and veg_type == "veg" and dish.jain_friendly is not True:
            reasons.append("Dish is vegetarian but not marked Jain-friendly.")
        else:
            reasons.append(
                f"Dish classification '{veg_type}' is not compatible with diet '{normalized_diet}'."
            )
    if conflicts:
        reasons.append(
            f"Dish lists conflicting allergen(s): {', '.join(conflicts)}."
        )

    warnings: list[str] = []
    if allergens_unverified:
        warnings.append(ALLERGEN_UNVERIFIED_WARNING)

    return DishEligibilityResult(
        allowed=diet_ok and not conflicts,
        diet_compatible=diet_ok,
        allergen_conflicts=conflicts,
        allergens_unverified=allergens_unverified,
        reasons=tuple(reasons),
        warnings=tuple(warnings),
    )


def is_dish_allowed(
    dish: DishLike,
    diet: str,
    allergens: Iterable[str] | None = None,
) -> bool:
    """Return True iff the dish passes both dietary and listed-allergen checks."""
    return evaluate_dish_eligibility(dish, diet, allergens).allowed
