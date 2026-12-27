"""Consistent MCP server exceptions avoiding internal detail leakage."""

from __future__ import annotations


class MCPErrorBase(Exception):
    """Base exception for Twiggy Genie MCP server errors."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class MCPAuthenticationError(MCPErrorBase):
    """Raised when an MCP request lacks valid verified authentication."""

    def __init__(self, message: str = "Authentication required"):
        super().__init__("unauthorized", message)
