"""Typed exception hierarchy for the Twiggy Genie agent layer.

All user-facing messages are safe to emit over SSE — they must never include
API keys, JWT tokens, Authorization headers, raw SQL, or stack traces.
"""

from __future__ import annotations


class AgentError(Exception):
    """Base error carrying a safe machine-readable code and message."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class AgentConfigError(AgentError):
    """Raised when required Gemini/agent configuration is missing or invalid."""

    def __init__(self, message: str = "Gemini AI service is not configured."):
        super().__init__("agent_not_configured", message)


class GeminiAPIError(AgentError):
    """Raised on invalid Gemini responses or upstream API errors."""

    def __init__(
        self,
        message: str = "The AI assistant encountered an error. Please try again.",
        *,
        code: str = "gemini_api_error",
    ):
        super().__init__(code, message)


class GeminiQuotaError(GeminiAPIError):
    """Raised when Gemini API rate limit or quota is exhausted."""

    def __init__(
        self,
        message: str = "The AI assistant quota is temporarily exhausted. Please try again later.",
    ):
        super().__init__(message, code="gemini_quota_exceeded")


class GeminiTimeoutError(GeminiAPIError):
    """Raised when a Gemini API call exceeds the configured timeout."""

    def __init__(
        self,
        message: str = "The AI assistant timed out while responding. Please try again.",
    ):
        super().__init__(message, code="gemini_timeout")


class MCPConnectionError(AgentError):
    """Raised when connecting to or authenticating against `/mcp` fails."""

    def __init__(
        self,
        message: str = "Could not connect to the food ordering tool server.",
        *,
        code: str = "mcp_connection_error",
    ):
        super().__init__(code, message)


class MCPToolExecutionError(AgentError):
    """Raised when an MCP tool call returns a structured error or fails."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        action_hint: str | None = None,
        details: dict | None = None,
    ):
        super().__init__(code, message)
        self.action_hint = action_hint
        self.details = details or {}


class AgentSafetyError(AgentError):
    """Raised when agent-level safety rules block a tool invocation."""

    def __init__(self, code: str, message: str):
        super().__init__(code, message)


class AgentLoopLimitError(AgentError):
    """Raised when a turn exceeds max tool calls or execution deadline."""

    def __init__(
        self,
        code: str = "max_tool_calls_reached",
        message: str = "Stopped after reaching the maximum number of tool calls for this turn.",
    ):
        super().__init__(code, message)


class ConversationNotFoundError(AgentError):
    """Raised when a conversation does not exist or belongs to another user."""

    def __init__(self, message: str = "Conversation not found."):
        super().__init__("conversation_not_found", message)
