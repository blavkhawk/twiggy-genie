from dataclasses import dataclass

import pytest

from app.services.dietary_service import (
    ALLERGEN_UNVERIFIED_WARNING,
    evaluate_dish_eligibility,
    find_allergen_conflicts,
    has_allergen_conflict,
    has_unverified_allergen_metadata,
    is_diet_compatible,
    is_dish_allowed,
)


@dataclass(frozen=True)
class FakeDish:
    veg_type: str
    jain_friendly: bool = False
    allergens: list[str] | None = None


def test_veg_user_allows_only_veg():
    veg = FakeDish(veg_type="veg", jain_friendly=False, allergens=[])
    jain_veg = FakeDish(veg_type="veg", jain_friendly=True, allergens=[])
    egg = FakeDish(veg_type="egg", jain_friendly=False, allergens=["egg"])
    nonveg = FakeDish(veg_type="nonveg", jain_friendly=False, allergens=[])

    assert is_diet_compatible(veg, "veg") is True
    assert is_diet_compatible(jain_veg, "veg") is True
    assert is_diet_compatible(egg, "veg") is False
    assert is_diet_compatible(nonveg, "veg") is False
    assert is_dish_allowed(egg, "veg", []) is False
    assert is_dish_allowed(nonveg, "veg", []) is False


def test_jain_user_requires_veg_and_jain_friendly():
    jain_veg = FakeDish(veg_type="veg", jain_friendly=True, allergens=[])
    non_jain_veg = FakeDish(veg_type="veg", jain_friendly=False, allergens=[])
    egg_marked_jain = FakeDish(veg_type="egg", jain_friendly=True, allergens=["egg"])
    nonveg_marked_jain = FakeDish(veg_type="nonveg", jain_friendly=True, allergens=[])

    assert is_diet_compatible(jain_veg, "jain") is True
    assert is_diet_compatible(non_jain_veg, "jain") is False
    assert is_diet_compatible(egg_marked_jain, "jain") is False
    assert is_diet_compatible(nonveg_marked_jain, "jain") is False

    result = evaluate_dish_eligibility(non_jain_veg, "jain", [])
    assert result.allowed is False
    assert result.diet_compatible is False
    assert any("Jain-friendly" in reason for reason in result.reasons)


def test_eggetarian_accepts_veg_and_egg_rejects_nonveg():
    veg = FakeDish(veg_type="veg", allergens=[])
    egg = FakeDish(veg_type="egg", allergens=["egg"])
    nonveg = FakeDish(veg_type="nonveg", allergens=[])

    assert is_diet_compatible(veg, "eggetarian") is True
    assert is_diet_compatible(egg, "eggetarian") is True
    assert is_diet_compatible(nonveg, "eggetarian") is False
    assert is_dish_allowed(veg, "eggetarian", []) is True
    assert is_dish_allowed(egg, "eggetarian", []) is True
    assert is_dish_allowed(nonveg, "eggetarian", []) is False


def test_nonveg_accepts_all_three_classifications():
    veg = FakeDish(veg_type="veg", allergens=[])
    egg = FakeDish(veg_type="egg", allergens=["egg"])
    nonveg = FakeDish(veg_type="nonveg", allergens=["shellfish"])

    assert is_diet_compatible(veg, "nonveg") is True
    assert is_diet_compatible(egg, "nonveg") is True
    assert is_diet_compatible(nonveg, "nonveg") is True
    assert is_dish_allowed(veg, "nonveg", []) is True
    assert is_dish_allowed(egg, "nonveg", []) is True
    assert is_dish_allowed(nonveg, "nonveg", []) is True


def test_allergen_conflicts_reject_independently_of_diet():
    jain_with_dairy = FakeDish(
        veg_type="veg", jain_friendly=True, allergens=["Dairy", "tree_nut"]
    )
    veg_with_peanut = FakeDish(veg_type="veg", allergens=["peanut"])
    nonveg_with_shellfish = FakeDish(veg_type="nonveg", allergens=["shellfish"])

    # Jain-compatible, but blocked by dairy allergen.
    assert is_diet_compatible(jain_with_dairy, "jain") is True
    assert has_allergen_conflict(jain_with_dairy, ["dairy"]) is True
    assert find_allergen_conflicts(jain_with_dairy, ["  DAIRY ", "shellfish"]) == [
        "dairy"
    ]
    assert is_dish_allowed(jain_with_dairy, "jain", ["dairy"]) is False

    # Veg-compatible, but blocked by peanut allergen.
    assert is_diet_compatible(veg_with_peanut, "veg") is True
    assert is_dish_allowed(veg_with_peanut, "veg", ["peanut"]) is False

    # Nonveg-compatible, but blocked by shellfish allergen.
    assert is_diet_compatible(nonveg_with_shellfish, "nonveg") is True
    assert is_dish_allowed(nonveg_with_shellfish, "nonveg", ["shellfish"]) is False

    # Both diet and allergen failures are reported together.
    egg_with_peanut = FakeDish(veg_type="egg", allergens=["egg", "peanut"])
    eval_result = evaluate_dish_eligibility(egg_with_peanut, "veg", ["peanut"])
    assert eval_result.allowed is False
    assert eval_result.diet_compatible is False
    assert eval_result.allergen_conflicts == ("peanut",)
    assert len(eval_result.reasons) == 2


def test_empty_allergen_list_not_treated_as_medically_verified_safe():
    dish_empty = FakeDish(veg_type="veg", jain_friendly=True, allergens=[])
    dish_none = FakeDish(veg_type="veg", jain_friendly=True, allergens=None)

    for dish in (dish_empty, dish_none):
        assert has_allergen_conflict(dish, ["peanut"]) is False
        assert has_unverified_allergen_metadata(dish) is True
        result = evaluate_dish_eligibility(dish, "jain", ["peanut"])
        # Not rejected due to a listed conflict, but flagged as unverified metadata.
        assert result.allowed is True
        assert result.allergen_conflicts == ()
        assert result.allergens_unverified is True
        assert ALLERGEN_UNVERIFIED_WARNING in result.warnings


def test_unknown_diet_and_veg_type_fail_closed():
    valid_dish = FakeDish(veg_type="veg", allergens=[])
    unknown_veg_dish = FakeDish(veg_type="mystery", allergens=[])

    with pytest.raises(ValueError, match="Unsupported diet"):
        is_diet_compatible(valid_dish, "keto")

    with pytest.raises(ValueError, match="single string"):
        has_allergen_conflict(valid_dish, "peanut")  # type: ignore[arg-type]

    assert is_diet_compatible(unknown_veg_dish, "nonveg") is False
    assert is_dish_allowed(unknown_veg_dish, "nonveg", []) is False


def test_diet_and_veg_type_normalization():
    dish = FakeDish(veg_type="  VEG ", jain_friendly=True, allergens=["  Gluten "])
    assert is_diet_compatible(dish, "  JAIN ") is True
    assert is_dish_allowed(dish, "Veg", ["gluten"]) is False
    assert is_dish_allowed(dish, "Veg", ["soy"]) is True
