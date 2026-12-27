"""Gemini + MCP agent orchestrator emitting structured Server-Sent Events."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Any, AsyncIterator

from app.agent.conversation import ConversationStore, default_conversation_store
from app.agent.exceptions import (
    AgentConfigError,
    AgentError,
    AgentLoopLimitError,
    AgentSafetyError,
    ConversationNotFoundError,
    GeminiAPIError,
    MCPConnectionError,
)
from app.agent.gemini_client import GeminiClientProtocol, GeminiInteractionsClient
from app.agent.mcp_client import MCPClientSession
from app.agent.prompts import build_system_instruction, wrap_untrusted_tool_result
from app.agent.safety import (
    detect_prompt_injection,
    detect_unsupported_cart_request,
    sanitize_value,
    summarize_tool_result,
    validate_tool_call,
)
from app.agent.schemas import (
    GeminiUsage,
    SSEEvent,
    ToolCallTrace,
    ToolExecutionResult,
    UserProfileContext,
)
from app.core.config import settings

# Strictly read-only tools safe to run concurrently within a single turn batch.
# Mutating tools (`add_to_cart`, `preview_order`, `place_order`, `cancel_order`)
# MUST always execute sequentially.
_PARALLEL_READ_ONLY_TOOLS = frozenset(
    {"search_restaurants", "get_menu", "view_cart", "track_order"}
)
# Only discovery/menu reads are deduplicated inside a single turn so cart/order
# reads always reflect mutations or simulator progression.
_DEDUP_READ_ONLY_TOOLS = frozenset({"search_restaurants", "get_menu"})


def _canonical_call_key(tool_name: str, args: dict[str, Any]) -> str:
    """Normalize a read-only call into a deterministic per-turn cache key."""
    return json.dumps(
        {"tool": tool_name, "args": args},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )


def _is_clarification_question(text: str, tool_calls_used: int) -> bool:
    cleaned = (text or "").strip()
    if not cleaned or not cleaned.endswith("?"):
        return False
    return tool_calls_used == 0 or any(
        hint in cleaned.lower()
        for hint in (
            "which city",
            "which restaurant",
            "which dish",
            "budget",
            "clarify",
            "prefer",
            "could you tell me",
            "would you like me to",
            "did you mean",
        )
    )


class AgentOrchestrator:
    """Coordinates Gemini streaming, MCP tool execution, memory, and safety."""

    def __init__(
        self,
        *,
        gemini_client: GeminiClientProtocol | None = None,
        conversation_store: ConversationStore | None = None,
        mcp_url: str | None = None,
        max_tool_calls_per_turn: int | None = None,
        max_execution_seconds: float | None = None,
    ):
        self._gemini = gemini_client or GeminiInteractionsClient()
        self._conversations = conversation_store or default_conversation_store
        self._mcp_url = mcp_url
        self._max_tool_calls = (
            max_tool_calls_per_turn
            if max_tool_calls_per_turn is not None
            else settings.AGENT_MAX_TOOL_CALLS_PER_TURN
        )
        self._max_execution_seconds = (
            max_execution_seconds
            if max_execution_seconds is not None
            else settings.AGENT_MAX_EXECUTION_SECONDS
        )

    async def run_turn_stream(
        self,
        *,
        user_id: uuid.UUID,
        bearer_token: str,
        user_message: str,
        profile: UserProfileContext,
        conversation_id: str | None = None,
    ) -> AsyncIterator[SSEEvent]:
        """Run one conversational turn and yield structured SSE events."""
        try:
            conversation = self._conversations.get_or_create(
                user_id=user_id, conversation_id=conversation_id
            )
        except ConversationNotFoundError as exc:
            yield SSEEvent(
                event="error",
                data={"error_code": exc.code, "message": exc.message},
            )
            return

        conversation.append_message(
            "user",
            user_message,
            max_messages=self._conversations.max_history_messages,
        )

        yield SSEEvent(
            event="conversation_started",
            data={
                "conversation_id": conversation.id,
                "unsupported_cart_hint": detect_unsupported_cart_request(user_message),
            },
        )

        deadline = time.monotonic() + self._max_execution_seconds
        tool_calls_used = 0
        tool_traces: list[ToolCallTrace] = []
        assistant_parts: list[str] = []
        last_usage: GeminiUsage | None = None
        confirmation_emitted_this_turn = False
        order_placed_this_turn = False
        # Strictly scoped to this single turn and single user — never shared across turns or users.
        turn_read_cache: dict[str, ToolExecutionResult] = {}

        def _remaining_seconds() -> float:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AgentLoopLimitError(
                    code="agent_timeout",
                    message="Stopped because this request exceeded the maximum execution time.",
                )
            return remaining

        try:
            async with MCPClientSession(
                bearer_token=bearer_token,
                mcp_url=self._mcp_url,
            ) as mcp:
                tool_declarations = mcp.get_gemini_tool_declarations()
                current_input: Any = user_message
                previous_interaction_id = conversation.previous_interaction_id

                while True:
                    _remaining_seconds()

                    system_instruction = build_system_instruction(
                        profile=profile,
                        memory=conversation.memory,
                        mcp_instructions=mcp.server_instructions,
                    )

                    pending_calls = []
                    stream_iter = self._gemini.stream_turn(
                        input_payload=current_input,
                        system_instruction=system_instruction,
                        tools=tool_declarations,
                        previous_interaction_id=previous_interaction_id,
                    ).__aiter__()
                    try:
                        while True:
                            chunk = await asyncio.wait_for(
                                stream_iter.__anext__(),
                                timeout=_remaining_seconds(),
                            )
                            if chunk.kind == "text_delta":
                                assistant_parts.append(chunk.text)
                                yield SSEEvent(
                                    event="assistant_delta",
                                    data={
                                        "conversation_id": conversation.id,
                                        "delta": chunk.text,
                                    },
                                )
                            elif chunk.kind == "turn_complete":
                                if chunk.interaction_id:
                                    previous_interaction_id = chunk.interaction_id
                                    conversation.previous_interaction_id = chunk.interaction_id
                                pending_calls = chunk.function_calls
                                if chunk.usage is not None:
                                    last_usage = chunk.usage
                    except StopAsyncIteration:
                        pass
                    except asyncio.TimeoutError as exc:
                        raise AgentLoopLimitError(
                            code="agent_timeout",
                            message="Stopped because this request exceeded the maximum execution time.",
                        ) from exc

                    if not pending_calls:
                        break

                    # Pre-validate and group contiguous read-only calls for safe parallel
                    # execution while keeping all mutating tools strictly sequential.
                    validated_entries: list[dict[str, Any]] = []
                    results_by_index: dict[int, dict[str, Any]] = {}

                    for idx, call in enumerate(pending_calls):
                        _remaining_seconds()

                        tool_calls_used += 1
                        if tool_calls_used > self._max_tool_calls:
                            raise AgentLoopLimitError()

                        try:
                            safe_args = validate_tool_call(
                                call.name,
                                call.arguments,
                                memory=conversation.memory,
                                user_message=user_message,
                            )
                        except AgentSafetyError as safety_exc:
                            trace = ToolCallTrace(
                                tool_name=call.name,
                                arguments=sanitize_value(call.arguments),
                                status="blocked",
                                error_code=safety_exc.code,
                                error_message=safety_exc.message,
                            )
                            tool_traces.append(trace)
                            yield SSEEvent(
                                event="tool_call_failed",
                                data={
                                    "conversation_id": conversation.id,
                                    "tool_name": call.name,
                                    "status": "blocked",
                                    "error_code": safety_exc.code,
                                    "message": safety_exc.message,
                                },
                            )
                            if safety_exc.code in {
                                "confirmation_required",
                                "additional_confirmation_required",
                            }:
                                confirmation_emitted_this_turn = True
                                yield SSEEvent(
                                    event="confirmation_required",
                                    data={
                                        "conversation_id": conversation.id,
                                        "stage": conversation.memory.awaiting_confirmation_stage,
                                        "requires_additional_confirmation": (
                                            conversation.memory.requires_additional_confirmation
                                        ),
                                        "preview_total": conversation.memory.last_confirmation_total,
                                        "message": safety_exc.message,
                                    },
                                )
                            results_by_index[idx] = {
                                "type": "function_result",
                                "name": call.name,
                                "call_id": call.call_id,
                                "is_error": True,
                                "result": wrap_untrusted_tool_result(
                                    call.name,
                                    {},
                                    is_error=True,
                                    error_code=safety_exc.code,
                                    error_message=safety_exc.message,
                                    action_hint=(
                                        "ask_additional_confirmation"
                                        if safety_exc.code
                                        == "additional_confirmation_required"
                                        else "ask_user_confirmation"
                                    ),
                                ),
                            }
                            continue

                        validated_entries.append(
                            {
                                "idx": idx,
                                "call": call,
                                "safe_args": safe_args,
                                "is_parallel_safe": call.name in _PARALLEL_READ_ONLY_TOOLS,
                                "dedup_key": (
                                    _canonical_call_key(call.name, safe_args)
                                    if call.name in _DEDUP_READ_ONLY_TOOLS
                                    else None
                                ),
                            }
                        )

                    # Execute validated calls: contiguous read-only runs run in parallel;
                    # mutating tools always run sequentially one at a time.
                    cursor = 0
                    while cursor < len(validated_entries):
                        entry = validated_entries[cursor]
                        if entry["is_parallel_safe"]:
                            run: list[dict[str, Any]] = []
                            while (
                                cursor < len(validated_entries)
                                and validated_entries[cursor]["is_parallel_safe"]
                            ):
                                run.append(validated_entries[cursor])
                                cursor += 1
                        else:
                            run = [entry]
                            cursor += 1

                        # Emit start events in deterministic order and split cached vs live.
                        live_items: list[dict[str, Any]] = []
                        resolved_results: dict[int, tuple[ToolExecutionResult, bool]] = {}
                        in_batch_keys: dict[str, int] = {}

                        for item in run:
                            call = item["call"]
                            safe_args = item["safe_args"]
                            dedup_key = item["dedup_key"]
                            yield SSEEvent(
                                event="tool_call_started",
                                data={
                                    "conversation_id": conversation.id,
                                    "tool_name": call.name,
                                    "arguments": sanitize_value(safe_args),
                                },
                            )
                            if dedup_key is not None and dedup_key in turn_read_cache:
                                resolved_results[item["idx"]] = (
                                    turn_read_cache[dedup_key],
                                    True,
                                )
                            elif dedup_key is not None and dedup_key in in_batch_keys:
                                item["alias_of"] = in_batch_keys[dedup_key]
                            else:
                                if dedup_key is not None:
                                    in_batch_keys[dedup_key] = item["idx"]
                                live_items.append(item)

                        if live_items:
                            try:
                                if len(live_items) == 1:
                                    one = live_items[0]
                                    exec_list = [
                                        await asyncio.wait_for(
                                            mcp.call_tool(one["call"].name, one["safe_args"]),
                                            timeout=_remaining_seconds(),
                                        )
                                    ]
                                else:
                                    exec_list = list(
                                        await asyncio.wait_for(
                                            asyncio.gather(
                                                *(
                                                    mcp.call_tool(
                                                        it["call"].name, it["safe_args"]
                                                    )
                                                    for it in live_items
                                                )
                                            ),
                                            timeout=_remaining_seconds(),
                                        )
                                    )
                            except asyncio.TimeoutError as exc:
                                raise AgentLoopLimitError(
                                    code="agent_timeout",
                                    message="Stopped because this request exceeded the maximum execution time.",
                                ) from exc

                            for it, exec_res in zip(live_items, exec_list):
                                resolved_results[it["idx"]] = (exec_res, False)
                                if it["dedup_key"] is not None and not exec_res.is_error:
                                    turn_read_cache[it["dedup_key"]] = exec_res

                        for item in run:
                            idx = item["idx"]
                            call = item["call"]
                            safe_args = item["safe_args"]
                            if "alias_of" in item:
                                exec_result = resolved_results[item["alias_of"]][0]
                                was_deduplicated = True
                            else:
                                exec_result, was_deduplicated = resolved_results[idx]

                            injection_detected = detect_prompt_injection(exec_result.data)

                            conversation.memory.update_from_tool_result(
                                call.name,
                                safe_args,
                                exec_result.data,
                                is_error=exec_result.is_error,
                                error_code=exec_result.error_code,
                            )

                            if exec_result.is_error:
                                tool_traces.append(
                                    ToolCallTrace(
                                        tool_name=call.name,
                                        arguments=sanitize_value(safe_args),
                                        status="failed",
                                        result_summary=sanitize_value(exec_result.data),
                                        error_code=exec_result.error_code,
                                        error_message=exec_result.error_message,
                                    )
                                )
                                yield SSEEvent(
                                    event="tool_call_failed",
                                    data={
                                        "conversation_id": conversation.id,
                                        "tool_name": call.name,
                                        "status": "failed",
                                        "error_code": exec_result.error_code,
                                        "message": exec_result.error_message,
                                        "action_hint": exec_result.action_hint,
                                    },
                                )
                                if exec_result.error_code == "additional_confirmation_required":
                                    confirmation_emitted_this_turn = True
                                    yield SSEEvent(
                                        event="confirmation_required",
                                        data={
                                            "conversation_id": conversation.id,
                                            "stage": "additional",
                                            "requires_additional_confirmation": True,
                                            "preview_total": conversation.memory.last_confirmation_total,
                                            "message": exec_result.error_message,
                                        },
                                    )
                            else:
                                summary = summarize_tool_result(call.name, exec_result.data)
                                if was_deduplicated:
                                    summary["deduplicated"] = True
                                tool_traces.append(
                                    ToolCallTrace(
                                        tool_name=call.name,
                                        arguments=sanitize_value(safe_args),
                                        status="completed",
                                        result_summary=summary,
                                    )
                                )
                                yield SSEEvent(
                                    event="tool_call_completed",
                                    data={
                                        "conversation_id": conversation.id,
                                        "tool_name": call.name,
                                        "status": "completed",
                                        "result_summary": summary,
                                    },
                                )
                                if call.name == "preview_order":
                                    confirmation_emitted_this_turn = True
                                    yield SSEEvent(
                                        event="confirmation_required",
                                        data={
                                            "conversation_id": conversation.id,
                                            "stage": "initial",
                                            "requires_additional_confirmation": bool(
                                                exec_result.data.get(
                                                    "requires_additional_confirmation"
                                                )
                                            ),
                                            "preview_total": (
                                                str(exec_result.data.get("total"))
                                                if exec_result.data.get("total") is not None
                                                else None
                                            ),
                                            "expires_at": exec_result.data.get("expires_at"),
                                            "warnings": exec_result.data.get("warnings") or [],
                                        },
                                    )
                                elif call.name == "place_order":
                                    order_placed_this_turn = True
                                    yield SSEEvent(
                                        event="order_placed",
                                        data={
                                            "conversation_id": conversation.id,
                                            "order_id": exec_result.data.get("id"),
                                            "status": exec_result.data.get("status"),
                                            "total": (
                                                str(exec_result.data.get("total"))
                                                if exec_result.data.get("total") is not None
                                                else None
                                            ),
                                        },
                                    )

                            wrapped_result = wrap_untrusted_tool_result(
                                call.name,
                                exec_result.data,
                                is_error=exec_result.is_error,
                                error_code=exec_result.error_code,
                                error_message=exec_result.error_message,
                                action_hint=exec_result.action_hint,
                                injection_detected=injection_detected,
                            )
                            if was_deduplicated:
                                wrapped_result["deduplicated_in_turn"] = True
                                wrapped_result["note"] = (
                                    "Identical read-only call already executed in this turn; "
                                    "reusing previous result without querying again. Do not repeat it."
                                )

                            results_by_index[idx] = {
                                "type": "function_result",
                                "name": call.name,
                                "call_id": call.call_id,
                                "is_error": exec_result.is_error,
                                "result": wrapped_result,
                            }

                    # Return results strictly in Gemini's original call order.
                    current_input = [
                        results_by_index[i] for i in range(len(pending_calls))
                    ]

        except (
            AgentConfigError,
            GeminiAPIError,
            MCPConnectionError,
            AgentLoopLimitError,
            AgentError,
        ) as exc:
            yield SSEEvent(
                event="error",
                data={
                    "conversation_id": conversation.id,
                    "error_code": exc.code,
                    "message": exc.message,
                },
            )
            return
        except Exception:  # noqa: BLE001
            yield SSEEvent(
                event="error",
                data={
                    "conversation_id": conversation.id,
                    "error_code": "agent_internal_error",
                    "message": "An unexpected error occurred while processing your message.",
                },
            )
            return

        full_text = "".join(assistant_parts).strip()
        if (
            not confirmation_emitted_this_turn
            and not order_placed_this_turn
            and _is_clarification_question(full_text, tool_calls_used)
        ):
            yield SSEEvent(
                event="clarification_required",
                data={
                    "conversation_id": conversation.id,
                    "message": full_text,
                },
            )

        conversation.append_message(
            "assistant",
            full_text,
            max_messages=self._conversations.max_history_messages,
            tool_calls=tool_traces,
        )

        yield SSEEvent(
            event="assistant_completed",
            data={
                "conversation_id": conversation.id,
                "message": full_text,
                "tool_call_count": tool_calls_used,
                "confirmation_pending": conversation.memory.last_confirmation_id is not None,
                "confirmation_stage": conversation.memory.awaiting_confirmation_stage,
                "usage": (
                    {
                        "total_tokens": last_usage.total_tokens,
                        "input_tokens": last_usage.input_tokens,
                        "output_tokens": last_usage.output_tokens,
                    }
                    if last_usage is not None
                    else None
                ),
            },
        )
