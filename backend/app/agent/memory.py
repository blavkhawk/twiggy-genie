"""Short-term session memory for multi-turn food ordering conversations.

Memory ONLY tracks conversational hints and confirmed tool outputs (selected
restaurant, last dish, active preview confirmation state). It NEVER overrides
the authoritative PostgreSQL `UserProfile` or backend commerce guardrails.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ConfirmationStage = Literal["none", "initial", "additional"]


class SessionMemory(BaseModel):
    """Structured per-conversation state updated from verified MCP results."""

    preferred_cuisine: str | None = None
    preferred_city: str | None = None
    preferred_budget: float | None = None
    selected_restaurant_id: str | None = None
    selected_restaurant_name: str | None = None
    recent_restaurant_ids: list[str] = Field(default_factory=list)
    last_dish_id: str | None = None
    last_dish_name: str | None = None
    last_dish_quantity: int | None = None
    last_cart_version: int | None = None
    last_confirmation_id: str | None = None
    last_confirmation_cart_version: int | None = None
    last_confirmation_total: float | None = None
    requires_additional_confirmation: bool = False
    awaiting_confirmation_stage: ConfirmationStage = "none"
    last_order_id: str | None = None

    def clear_confirmation(self) -> None:
        self.last_confirmation_id = None
        self.last_confirmation_cart_version = None
        self.last_confirmation_total = None
        self.requires_additional_confirmation = False
        self.awaiting_confirmation_stage = "none"

    def update_from_tool_result(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        data: dict[str, Any],
        *,
        is_error: bool = False,
        error_code: str | None = None,
    ) -> None:
        """Update short-term session state strictly from MCP tool outcomes."""
        if is_error:
            if error_code == "additional_confirmation_required":
                self.requires_additional_confirmation = True
                self.awaiting_confirmation_stage = "additional"
            elif error_code in {
                "confirmation_expired",
                "confirmation_used",
                "confirmation_not_found",
                "cart_version_mismatch",
                "preview_total_changed",
            }:
                self.clear_confirmation()
            return

        if tool_name == "search_restaurants":
            cuisine = arguments.get("cuisine")
            if isinstance(cuisine, str) and cuisine.strip():
                self.preferred_cuisine = cuisine.strip()
            city = arguments.get("city")
            if isinstance(city, str) and city.strip():
                self.preferred_city = city.strip()
            items = data.get("items")
            if isinstance(items, list) and items:
                self.recent_restaurant_ids = [
                    str(r.get("id")) for r in items[:10] if isinstance(r, dict) and r.get("id")
                ]
                if len(items) == 1 and isinstance(items[0], dict):
                    self.selected_restaurant_id = items[0].get("id")
                    self.selected_restaurant_name = items[0].get("name")

        elif tool_name == "get_menu":
            restaurant = data.get("restaurant")
            if isinstance(restaurant, dict):
                self.selected_restaurant_id = restaurant.get("id")
                self.selected_restaurant_name = restaurant.get("name")
            elif arguments.get("restaurant_id"):
                self.selected_restaurant_id = str(arguments["restaurant_id"])

        elif tool_name == "add_to_cart":
            # Any cart mutation invalidates a prior preview confirmation.
            new_version = data.get("cart_version")
            if (
                self.last_confirmation_id is not None
                and new_version != self.last_confirmation_cart_version
            ):
                self.clear_confirmation()
            if isinstance(new_version, int):
                self.last_cart_version = new_version
            restaurant = data.get("restaurant")
            if isinstance(restaurant, dict):
                self.selected_restaurant_id = restaurant.get("id")
                self.selected_restaurant_name = restaurant.get("name")
            dish_id = arguments.get("dish_id")
            items = data.get("items")
            if isinstance(items, list) and dish_id:
                for item in items:
                    if isinstance(item, dict) and item.get("dish_id") == dish_id:
                        self.last_dish_id = str(dish_id)
                        self.last_dish_name = item.get("dish_name")
                        self.last_dish_quantity = item.get("quantity")
                        break

        elif tool_name == "view_cart":
            version = data.get("cart_version")
            if isinstance(version, int):
                self.last_cart_version = version
                if (
                    self.last_confirmation_id is not None
                    and version != self.last_confirmation_cart_version
                ):
                    self.clear_confirmation()

        elif tool_name == "preview_order":
            conf_id = data.get("confirmation_id")
            if isinstance(conf_id, str) and conf_id:
                self.last_confirmation_id = conf_id
                self.last_confirmation_cart_version = data.get("cart_version")
                total_raw = data.get("total")
                if total_raw is not None:
                    self.last_confirmation_total = float(total_raw)
                requires_extra = bool(data.get("requires_additional_confirmation"))
                self.requires_additional_confirmation = requires_extra
                self.awaiting_confirmation_stage = "initial"

        elif tool_name == "place_order":
            order_id = data.get("id")
            if order_id:
                self.last_order_id = str(order_id)
            self.clear_confirmation()

        elif tool_name in {"track_order", "cancel_order"}:
            order_id = data.get("order_id") or arguments.get("order_id")
            if order_id:
                self.last_order_id = str(order_id)

    def to_prompt_summary(self) -> dict[str, Any]:
        """Return safe prompt context without exposing raw confirmation secrets."""
        summary: dict[str, Any] = {
            "preferred_cuisine": self.preferred_cuisine,
            "preferred_city_hint": self.preferred_city,
            "selected_restaurant_id": self.selected_restaurant_id,
            "selected_restaurant_name": self.selected_restaurant_name,
            "recent_restaurant_ids": self.recent_restaurant_ids[:5],
            "last_dish_id": self.last_dish_id,
            "last_dish_name": self.last_dish_name,
            "last_dish_quantity": self.last_dish_quantity,
            "last_cart_version": self.last_cart_version,
            "has_pending_preview": self.last_confirmation_id is not None,
            "preview_total": self.last_confirmation_total,
            "requires_additional_confirmation": self.requires_additional_confirmation,
            "awaiting_confirmation_stage": self.awaiting_confirmation_stage,
            "last_order_id": self.last_order_id,
        }
        return {k: v for k, v in summary.items() if v is not None}
