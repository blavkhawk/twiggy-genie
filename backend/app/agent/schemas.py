"""Pydantic schemas and internal dataclasses for the Twiggy Genie agent."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings

SSEEventType = Literal[
    "conversation_started",
    "assistant_delta",
    "tool_call_started",
    "tool_call_completed",
    "tool_call_failed",
    "clarification_required",
    "confirmation_required",
    "order_placed",
    "assistant_completed",
    "error",
]


class ChatStreamRequest(BaseModel):
    """Request payload for `POST /api/chat/stream`.

    User identity is NEVER accepted from this payload; it is derived solely
    from the verified Bearer JWT.
    """

    model_config = ConfigDict(extra="ignore")

    conversation_id: str | None = Field(default=None, max_length=64)
    message: str = Field(..., min_length=1, max_length=settings.AGENT_MAX_MESSAGE_LENGTH)

    @field_validator("message", mode="after")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("message must not be blank")
        return cleaned

    @field_validator("conversation_id", mode="after")
    @classmethod
    def normalize_conversation_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class SSEEvent(BaseModel):
    """Structured Server-Sent Event emitted by the agent orchestrator."""

    event: SSEEventType
    data: dict[str, Any] = Field(default_factory=dict)

    def to_sse(self) -> str:
        payload = json.dumps(self.data, ensure_ascii=False, default=str)
        return f"event: {self.event}\ndata: {payload}\n\n"


class ToolCallTrace(BaseModel):
    """Safe, frontend-visible summary of a single MCP tool execution."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal["completed", "failed", "blocked"]
    result_summary: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None


class ChatMessage(BaseModel):
    """Stored message inside a user's conversation history."""

    role: Literal["user", "assistant"]
    content: str
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    """Owner-scoped read response for a stored conversation."""

    conversation_id: str
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessage]
    confirmation_pending: bool
    confirmation_stage: Literal["none", "initial", "additional"]


class UserProfileContext(BaseModel):
    """Read-only snapshot of the authoritative database user profile."""

    city: str | None = None
    diet: str | None = None
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = None
    has_delivery_address: bool = False


@dataclass
class PendingFunctionCall:
    """Function call accumulated from a streamed Gemini turn."""

    call_id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class GeminiUsage:
    """Token usage reported by Gemini when available."""

    total_tokens: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass
class ToolExecutionResult:
    """Parsed outcome of invoking an MCP commerce tool."""

    tool_name: str
    is_error: bool
    data: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    action_hint: str | None = None
