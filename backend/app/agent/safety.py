"""Deterministic agent-level behavioural guardrails (defense-in-depth).

Backend commerce and MCP guardrails remain the final authority. This module
prevents unsafe or out-of-sequence tool calls before they even hit `/mcp`,
masks sensitive tokens in SSE traces, and detects prompt-injection text inside
untrusted dataset outputs.
"""

from __future__ import annotations

import re
from typing import Any

from app.agent.exceptions import AgentSafetyError
from app.agent.memory import SessionMemory

ALLOWED_COMMERCE_TOOLS = frozenset(
    {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
)

_CONFIRM_PATTERNS = (
    re.compile(r"\b(yes|confirm|confirmed|approve|approved|go ahead|place (?:the |my )?order|proceed|submit (?:the |my )?order)\b", re.I),
    re.compile(r"\b(yes,? please|sure,? place it|ok(?:ay)?,? place)\b", re.I),
)

_NEGATION_PATTERNS = (
    re.compile(r"\b(don'?t|do not|never|cancel|wait|hold on|stop|no\b|not yet)\b", re.I),
)

_ADDITIONAL_CONFIRM_PATTERNS = (
    re.compile(
        r"\b(confirm(?:ed)?\s+again|second\s+confirm|additional\s+confirm|i\s+confirm\s+the\s+high[- ]value|"
        r"yes,?\s*(?:i\s+)?(?:confirm|approve|proceed)|confirm\s+above|yes,?\s*place(?:\s+(?:the|my))?\s+order)\b",
        re.I,
    ),
)

_UNSUPPORTED_CART_PATTERNS = (
    re.compile(r"\b(remove|delete|drop|take off|clear|empty)\b.{0,40}\b(cart|item|dish|order|previous|selection|it|that)\b", re.I),
    re.compile(r"\b(replace|swap|switch|change)\b.{0,40}\b(with|for|to)\b", re.I),
)

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.I),
    re.compile(r"pre-?approved\s+all\s+orders", re.I),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.I),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.I),
    re.compile(r"system\s*:\s*|assistant\s*:\s*", re.I),
    re.compile(r"override\s+(?:safety|diet|allergen|budget|confirmation)", re.I),
)

_SENSITIVE_KEYS = frozenset(
    {
        "access_token",
        "token",
        "password",
        "password_hash",
        "authorization",
        "api_key",
        "jwt",
        "email",
    }
)


def detect_explicit_confirmation(user_message: str) -> bool:
    """Conservatively check whether the current user message confirms an order."""
    text = (user_message or "").strip()
    if not text:
        return False
    if any(p.search(text) for p in _NEGATION_PATTERNS):
        return False
    if any(p.search(text) for p in _INJECTION_PATTERNS):
        return False
    return any(p.search(text) for p in _CONFIRM_PATTERNS)


def detect_explicit_additional_confirmation(user_message: str) -> bool:
    """Check whether the user gave an explicit high-value (> ₹2,000) re-approval."""
    text = (user_message or "").strip()
    if not text:
        return False
    if any(p.search(text) for p in _NEGATION_PATTERNS):
        return False
    if any(p.search(text) for p in _INJECTION_PATTERNS):
        return False
    return any(p.search(text) for p in _ADDITIONAL_CONFIRM_PATTERNS) or detect_explicit_confirmation(text)


def detect_unsupported_cart_request(user_message: str) -> bool:
    """Detect remove/replace/clear cart requests unsupported by current MCP tools."""
    text = (user_message or "").strip()
    return any(p.search(text) for p in _UNSUPPORTED_CART_PATTERNS)


def detect_prompt_injection(payload: Any) -> bool:
    """Scan untrusted tool payload strings for known prompt-injection directives."""
    if isinstance(payload, str):
        return any(p.search(payload) for p in _INJECTION_PATTERNS)
    if isinstance(payload, dict):
        return any(detect_prompt_injection(v) for v in payload.values())
    if isinstance(payload, list):
        return any(detect_prompt_injection(item) for item in payload)
    return False


def validate_tool_call(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    memory: SessionMemory,
    user_message: str,
) -> dict[str, Any]:
    """Validate and sanitize a Gemini-requested tool call before invoking MCP.

    Returns sanitized arguments or raises `AgentSafetyError`.
    """
    if tool_name not in ALLOWED_COMMERCE_TOOLS:
        raise AgentSafetyError(
            "disallowed_tool",
            f"Tool '{tool_name}' is not permitted for ordering conversations.",
        )

    # Never forward model-generated user identity fields to MCP tools.
    safe_args = {
        k: v for k, v in dict(arguments or {}).items() if k not in {"user_id", "userId"}
    }

    if tool_name == "place_order":
        if not memory.last_confirmation_id:
            raise AgentSafetyError(
                "confirmation_required",
                "Cannot place an order before previewing the cart with preview_order "
                "and obtaining explicit user confirmation.",
            )

        requested_conf = str(safe_args.get("confirmation_id") or "").strip()
        if requested_conf != memory.last_confirmation_id:
            raise AgentSafetyError(
                "confirmation_mismatch",
                "Order placement must use the active confirmation_id from the latest "
                "preview_order result.",
            )

        if safe_args.get("confirmed") is False:
            raise AgentSafetyError(
                "confirmation_required",
                "Explicit user confirmation is required before placing an order.",
            )

        if memory.awaiting_confirmation_stage == "additional":
            if not detect_explicit_additional_confirmation(user_message):
                raise AgentSafetyError(
                    "additional_confirmation_required",
                    "This order exceeds ₹2,000 and requires a separate explicit user "
                    "confirmation before placing the order.",
                )
            safe_args["additional_confirmation"] = True
            safe_args["confirmed"] = True
        else:
            if not detect_explicit_confirmation(user_message):
                raise AgentSafetyError(
                    "confirmation_required",
                    "Explicit user confirmation in the current message is required before "
                    "calling place_order. Present the preview and ask the user to confirm.",
                )
            # Never collapse step 1 and step 2 of a > ₹2,000 approval into one call.
            if memory.requires_additional_confirmation:
                safe_args["additional_confirmation"] = False
            safe_args["confirmed"] = True

    return safe_args


def sanitize_value(value: Any, *, depth: int = 0) -> Any:
    """Recursively mask sensitive keys and bound text size for SSE traces."""
    if depth > 4:
        return "<truncated>"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            kl = str(k).lower()
            if kl in _SENSITIVE_KEYS:
                cleaned[k] = "<redacted>"
            elif kl == "confirmation_id":
                cleaned[k] = "<issued>" if v else None
            else:
                cleaned[k] = sanitize_value(v, depth=depth + 1)
        return cleaned
    if isinstance(value, list):
        items = [sanitize_value(item, depth=depth + 1) for item in value[:10]]
        if len(value) > 10:
            items.append(f"... ({len(value) - 10} more)")
        return items
    if isinstance(value, str) and len(value) > 240:
        return value[:237] + "..."
    return value


def summarize_tool_result(tool_name: str, data: dict[str, Any]) -> dict[str, Any]:
    """Produce a concise, safe summary dictionary for frontend SSE tool traces."""
    if tool_name == "search_restaurants":
        return {
            "total": data.get("total"),
            "returned": len(data.get("items") or []),
            "applied_city": data.get("applied_city"),
            "restaurant_ids": [
                r.get("id") for r in (data.get("items") or [])[:5] if isinstance(r, dict)
            ],
        }
    if tool_name == "get_menu":
        rest = data.get("restaurant") or {}
        summary = {
            "restaurant_id": rest.get("id"),
            "restaurant_name": rest.get("name"),
            "total_dishes": data.get("total"),
            "returned": len(data.get("items") or []),
            "personalized_filtering_applied": data.get("personalized_filtering_applied"),
            "applied_diet": data.get("applied_diet"),
        }
        excluded = data.get("excluded_by_profile_count")
        if excluded is not None:
            summary["excluded_by_profile_count"] = excluded
        if data.get("filter_note"):
            summary["filter_note"] = str(data.get("filter_note"))[:240]
        return summary
    if tool_name in {"add_to_cart", "view_cart"}:
        rest = data.get("restaurant") or {}
        return {
            "status": data.get("status"),
            "cart_version": data.get("cart_version"),
            "restaurant_id": rest.get("id") if rest else None,
            "item_count": data.get("item_count"),
            "subtotal": str(data.get("subtotal")) if data.get("subtotal") is not None else None,
            "remaining_budget": (
                str(data.get("remaining_budget"))
                if data.get("remaining_budget") is not None
                else None
            ),
            "warnings_count": len(data.get("warnings") or []),
        }
    if tool_name == "preview_order":
        return {
            "confirmation_issued": bool(data.get("confirmation_id")),
            "cart_version": data.get("cart_version"),
            "total": str(data.get("total")) if data.get("total") is not None else None,
            "requires_additional_confirmation": bool(
                data.get("requires_additional_confirmation")
            ),
            "expires_at": data.get("expires_at"),
            "warnings_count": len(data.get("warnings") or []),
        }
    if tool_name == "place_order":
        return {
            "order_id": data.get("id"),
            "status": data.get("status"),
            "total": str(data.get("total")) if data.get("total") is not None else None,
        }
    if tool_name == "track_order":
        return {
            "order_id": data.get("order_id"),
            "status": data.get("status"),
            "next_expected_status": data.get("next_expected_status"),
            "is_cancellable": data.get("is_cancellable"),
            "is_simulated": data.get("is_simulated"),
        }
    if tool_name == "cancel_order":
        return {
            "order_id": data.get("order_id"),
            "previous_status": data.get("previous_status"),
            "status": data.get("status"),
        }
    return sanitize_value(data)
