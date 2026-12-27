"""Offline unit tests for safe menu profile-exclusion feedback (Stage 6.3.5)."""

from __future__ import annotations

from unittest.mock import MagicMock

from app.models.restaurant import Restaurant
from app.models.user import UserProfile
from app.services.menu_service import get_restaurant_menu


def _result(scalar_val=None, list_val=None):
    res = MagicMock()
    res.scalar_one_or_none.return_value = scalar_val
    res.scalar_one.return_value = scalar_val
    scalars = MagicMock()
    scalars.all.return_value = list_val if list_val is not None else []
    res.scalars.return_value = scalars
    return res


def test_menu_reports_excluded_count_without_leaking_dish_details():
    rest = Restaurant(
        id="R024",
        name="Urban Darbar 24",
        city="Chennai",
        cuisine="Seafood",
        description="Fresh seafood",
        is_open=True,
        price_band=2,
    )
    profile = UserProfile(diet="nonveg", allergens=["shellfish"], city="Chennai")

    db = MagicMock()
    # Queries: (1) restaurant lookup, (2) filtered count = 0, (3) pre-profile count = 6, (4) dishes = []
    db.execute.side_effect = [
        _result(scalar_val=rest),
        _result(scalar_val=0),
        _result(scalar_val=6),
        _result(list_val=[]),
    ]

    menu = get_restaurant_menu(db, "R024", search="prawn", user_profile=profile)
    assert menu is not None
    assert menu.total == 0
    assert menu.items == []
    assert menu.excluded_by_profile_count == 6
    assert menu.filter_note is not None
    assert "6 matching dish(es)" in menu.filter_note
    assert "shellfish" in menu.filter_note
    # Never leaks any dish ID or name
    assert "D0581" not in menu.filter_note
    assert "Prawn Curry" not in menu.filter_note


def test_menu_no_profile_exclusion_when_dish_simply_absent():
    rest = Restaurant(
        id="R017",
        name="Masala Kitchen 17",
        city="Pune",
        cuisine="North Indian",
        description="North Indian",
        is_open=True,
        price_band=2,
    )
    profile = UserProfile(diet="veg", allergens=[], city="Pune")

    db = MagicMock()
    # Both filtered and pre-profile counts are 0 -> genuinely absent dish.
    db.execute.side_effect = [
        _result(scalar_val=rest),
        _result(scalar_val=0),
        _result(scalar_val=0),
        _result(list_val=[]),
    ]

    menu = get_restaurant_menu(db, "R017", search="biryani", user_profile=profile)
    assert menu is not None
    assert menu.total == 0
    assert menu.excluded_by_profile_count == 0
    assert menu.filter_note is None
