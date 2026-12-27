"""MCP adapter tools for cart management (`add_to_cart`, `view_cart`)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import Field, StrictInt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.mcp.auth import default_db_session
from app.mcp.tools.schemas import load_authenticated_user, raise_tool_error
from app.models.dish import Dish
from app.schemas.cart import MAX_ITEM_QUANTITY, CartResponse
from app.services.cart_service import (
    CartConflictError,
    CartGuardrailError,
    CartNotFoundError,
    add_cart_item,
    get_cart,
)


def _cart_action_hint(code: str) -> str:
    if code in {"dish_ineligible", "restaurant_closed", "budget_exceeded"}:
        return "suggest_alternative"
    if code == "different_restaurant":
        return "ask_user"
    return "stop"


def register_cart_tools(server: MCPServer) -> None:
    """Register `add_to_cart` and `view_cart` delegating to `cart_service`."""

    @server.tool(
        name="add_to_cart",
        description=(
            "Add a dish (by canonical `dish_id`) to the authenticated user's active cart "
            "or increment its existing quantity. Optional `restaurant_id` is verified "
            "against the dish's actual restaurant. Enforces single-restaurant carts, "
            "open restaurant status, dietary/allergen eligibility, DB-backed prices, "
            "budget limit, and max quantity per item (20). Rejects client-supplied "
            "prices or user IDs. Does not silently clear an existing restaurant's cart."
        ),
    )
    def add_to_cart(
        dish_id: str = Field(..., min_length=1, max_length=32),
        quantity: StrictInt = Field(default=1, ge=1, le=MAX_ITEM_QUANTITY),
        restaurant_id: str | None = Field(default=None, max_length=32),
    ) -> CartResponse:
        did = dish_id.strip()
        if not did:
            raise_tool_error(
                "invalid_parameter",
                "Parameter 'dish_id' must not be blank.",
                action_hint="ask_user",
            )
        rid = restaurant_id.strip() if restaurant_id is not None else None
        if restaurant_id is not None and not rid:
            raise_tool_error(
                "invalid_parameter",
                "Parameter 'restaurant_id' must not be blank.",
                action_hint="ask_user",
            )

        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)

                if rid is not None:
                    actual_rid = db.execute(
                        select(Dish.restaurant_id).where(Dish.id == did)
                    ).scalar_one_or_none()
                    if actual_rid is None:
                        raise_tool_error(
                            "dish_not_found",
                            f"Dish '{did}' was not found.",
                            action_hint="suggest_alternative",
                            details={"dish_id": did},
                        )
                    if actual_rid != rid:
                        raise_tool_error(
                            "dish_restaurant_mismatch",
                            (
                                f"Dish '{did}' belongs to restaurant '{actual_rid}', "
                                f"not '{rid}'."
                            ),
                            action_hint="suggest_alternative",
                            details={
                                "dish_id": did,
                                "requested_restaurant_id": rid,
                                "actual_restaurant_id": actual_rid,
                            },
                        )

                try:
                    return add_cart_item(db, user, dish_id=did, quantity=quantity)
                except (CartNotFoundError, CartConflictError, CartGuardrailError) as exc:
                    db.rollback()
                    raise_tool_error(
                        exc.code,
                        exc.message,
                        action_hint=_cart_action_hint(exc.code),
                        details=exc.extra,
                    )
        except (IntegrityError, SQLAlchemyError):
            raise_tool_error(
                "database_error",
                "Could not update cart.",
                action_hint="retry",
            )

    @server.tool(
        name="view_cart",
        description=(
            "Retrieve the authenticated user's active cart with cart ID, version, "
            "restaurant info, items, DB unit prices, line totals, subtotal, budget, "
            "remaining budget, and unverified-allergen warnings. Accepts no user ID args."
        ),
    )
    def view_cart() -> CartResponse:
        try:
            with default_db_session() as db:
                user, _ = load_authenticated_user(db)
                try:
                    return get_cart(db, user)
                except CartNotFoundError as exc:
                    raise_tool_error(exc.code, exc.message, action_hint="stop")
        except SQLAlchemyError:
            raise_tool_error(
                "database_error",
                "Could not retrieve cart.",
                action_hint="retry",
            )
