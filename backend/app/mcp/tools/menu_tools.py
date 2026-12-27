"""MCP adapter tool for restaurant menu retrieval (`get_menu`)."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from app.mcp.auth import default_db_session
from app.mcp.tools.schemas import load_authenticated_user, raise_tool_error
from app.schemas.menu import DishVegType, MenuResponse, MenuSortOption
from app.services.menu_service import get_restaurant_menu


def register_menu_tools(server: MCPServer) -> None:
    """Register `get_menu` delegating to `menu_service`."""

    @server.tool(
        name="get_menu",
        description=(
            "Retrieve a restaurant's menu filtered by the authenticated user's saved "
            "diet and allergen preferences (query params can only narrow results, never "
            "override profile safety). Inputs: restaurant_id (required), optional "
            "search, category, veg_type ('veg' | 'egg' | 'nonveg'), jain_only, "
            "max_price (>=0), sort_by ('rating' | 'price' | 'price_desc' | 'prep_time'), "
            "limit (1-50), offset (>=0). When total=0 because saved filters excluded "
            "matching dishes, returns safe counts in excluded_by_profile_count and "
            "filter_note (never exposing excluded dish names or IDs). Returns canonical "
            "dish IDs, prices, unverified empty-allergen warnings (never claim medically "
            "verified allergen-free), and description_untrusted=true. Accepts no user "
            "identity args."
        ),
    )
    def get_menu(
        restaurant_id: str = Field(..., min_length=1, max_length=32),
        search: str | None = Field(default=None, max_length=100),
        category: str | None = Field(default=None, max_length=100),
        veg_type: DishVegType | None = None,
        jain_only: bool = False,
        max_price: float | None = Field(default=None, ge=0),
        sort_by: MenuSortOption = "rating",
        limit: int = Field(default=20, ge=1, le=50),
        offset: int = Field(default=0, ge=0),
    ) -> MenuResponse:
        rid = restaurant_id.strip()
        if not rid:
            raise_tool_error(
                "invalid_parameter",
                "Parameter 'restaurant_id' must not be blank.",
                action_hint="ask_user",
            )
        if search is not None and not search.strip():
            raise_tool_error(
                "invalid_parameter",
                "Parameter 'search' must not be blank.",
                action_hint="ask_user",
            )
        if category is not None and not category.strip():
            raise_tool_error(
                "invalid_parameter",
                "Parameter 'category' must not be blank.",
                action_hint="ask_user",
            )

        try:
            with default_db_session() as db:
                _, profile = load_authenticated_user(db)
                menu = get_restaurant_menu(
                    db,
                    rid,
                    category=category,
                    search=search,
                    veg_type=veg_type,
                    jain_only=jain_only,
                    max_price=max_price,
                    sort_by=sort_by,
                    limit=limit,
                    offset=offset,
                    user_profile=profile,
                )
        except SQLAlchemyError:
            raise_tool_error(
                "database_error",
                "Could not retrieve restaurant menu.",
                action_hint="retry",
            )

        if menu is None:
            raise_tool_error(
                "restaurant_not_found",
                f"Restaurant '{rid}' was not found.",
                action_hint="search_again",
                details={"restaurant_id": rid},
            )
        return menu
