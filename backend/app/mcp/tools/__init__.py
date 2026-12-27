"""Central registration entry point for the eight Twiggy Genie commerce MCP tools."""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from app.mcp.tools.cart_tools import register_cart_tools
from app.mcp.tools.menu_tools import register_menu_tools
from app.mcp.tools.order_tools import register_order_tools
from app.mcp.tools.restaurant_tools import register_restaurant_tools


def register_commerce_tools(server: MCPServer) -> None:
    """Register all eight required commerce tools on the given MCPServer."""
    register_restaurant_tools(server)
    register_menu_tools(server)
    register_cart_tools(server)
    register_order_tools(server)


__all__ = ["register_commerce_tools"]
