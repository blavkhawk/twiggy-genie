"""Official Google GenAI Python SDK (`google-genai==3.12.0`) streaming client.

Uses the current Interactions API (`client.aio.interactions.create(..., stream=True)`).
Legacy `google-generativeai` and deprecated models are never used.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol

from google import genai
from google.genai.errors import APIError

from app.agent.exceptions import (
    AgentConfigError,
    GeminiAPIError,
    GeminiQuotaError,
    GeminiTimeoutError,
)
from app.agent.schemas import GeminiUsage, PendingFunctionCall
from app.core.config import settings


@dataclass
class GeminiStreamChunk:
    """Normalized item yielded during a streamed Gemini turn."""

    kind: str  # "text_delta" | "turn_complete"
    text: str = ""
    interaction_id: str | None = None
    function_calls: list[PendingFunctionCall] = field(default_factory=list)
    usage: GeminiUsage | None = None
    status: str | None = None


class GeminiClientProtocol(Protocol):
    """Protocol allowing unit/integration tests to inject a deterministic mock."""

    def stream_turn(
        self,
        *,
        input_payload: Any,
        system_instruction: str,
        tools: list[dict[str, Any]],
        previous_interaction_id: str | None = None,
    ) -> AsyncIterator[GeminiStreamChunk]: ...


def _parse_arguments_json(raw: str, fallback: Any) -> dict[str, Any]:
    if raw and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise GeminiAPIError(
                "AI assistant returned malformed tool arguments.",
                code="gemini_invalid_response",
            ) from exc
    if isinstance(fallback, dict):
        return dict(fallback)
    return {}


class GeminiInteractionsClient:
    """Streaming client wrapping `google.genai.Client.aio.interactions`."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        timeout_seconds: float | None = None,
    ):
        self._api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        self._model = (model or settings.GEMINI_MODEL).strip()
        self._max_output_tokens = (
            max_output_tokens
            if max_output_tokens is not None
            else settings.GEMINI_MAX_OUTPUT_TOKENS
        )
        self._temperature = (
            temperature if temperature is not None else settings.GEMINI_TEMPERATURE
        )
        self._timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.GEMINI_TIMEOUT
        )
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if not self._api_key:
            raise AgentConfigError(
                "GEMINI_API_KEY is not configured on the backend."
            )
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
                http_options={"timeout": int(self._timeout_seconds * 1000)},
            )
        return self._client

    async def stream_turn(
        self,
        *,
        input_payload: Any,
        system_instruction: str,
        tools: list[dict[str, Any]],
        previous_interaction_id: str | None = None,
    ) -> AsyncIterator[GeminiStreamChunk]:
        client = self._get_client()

        kwargs: dict[str, Any] = {
            "model": self._model,
            "input": input_payload,
            "system_instruction": system_instruction,
            "tools": tools,
            "generation_config": {
                "max_output_tokens": self._max_output_tokens,
                "temperature": self._temperature,
            },
            "stream": True,
            "timeout": self._timeout_seconds,
        }
        if previous_interaction_id:
            kwargs["previous_interaction_id"] = previous_interaction_id

        interaction_id: str | None = None
        status: str | None = None
        usage: GeminiUsage | None = None
        # Track active streamed function_call steps by step index (or fallback key).
        active_calls: dict[Any, dict[str, Any]] = {}
        call_order: list[Any] = []

        try:
            stream = await client.aio.interactions.create(**kwargs)
            async for event in stream:
                event_type = getattr(event, "event_type", None)

                if event_type == "interaction.created":
                    interaction = getattr(event, "interaction", None)
                    interaction_id = getattr(interaction, "id", interaction_id)

                elif event_type == "interaction.status_update":
                    interaction = getattr(event, "interaction", None)
                    status = getattr(interaction, "status", status) or getattr(
                        event, "status", status
                    )

                elif event_type == "step.start":
                    step = getattr(event, "step", None)
                    step_type = getattr(step, "type", None)
                    if step_type == "function_call":
                        idx = getattr(event, "index", None)
                        call_id = getattr(step, "id", None) or f"call-{len(call_order)}"
                        key = idx if idx is not None else call_id
                        active_calls[key] = {
                            "id": call_id,
                            "name": getattr(step, "name", "") or "",
                            "raw_args": "",
                            "step_args": getattr(step, "arguments", None),
                        }
                        if key not in call_order:
                            call_order.append(key)

                elif event_type == "step.delta":
                    delta = getattr(event, "delta", None)
                    delta_type = getattr(delta, "type", None)
                    # Never emit `thought` / `thought_summary` deltas to clients.
                    if delta_type == "text":
                        chunk_text = getattr(delta, "text", "") or ""
                        if chunk_text:
                            yield GeminiStreamChunk(kind="text_delta", text=chunk_text)
                    elif delta_type == "arguments_delta":
                        idx = getattr(event, "index", None)
                        key = idx if idx in active_calls else (call_order[-1] if call_order else None)
                        if key is not None and key in active_calls:
                            active_calls[key]["raw_args"] += (
                                getattr(delta, "arguments", "") or ""
                            )

                elif event_type == "interaction.completed":
                    interaction = getattr(event, "interaction", None)
                    interaction_id = getattr(interaction, "id", interaction_id)
                    status = getattr(interaction, "status", status)
                    raw_usage = getattr(interaction, "usage", None)
                    if raw_usage is not None:
                        usage = GeminiUsage(
                            total_tokens=getattr(raw_usage, "total_tokens", None),
                            input_tokens=getattr(raw_usage, "total_input_tokens", None),
                            output_tokens=getattr(raw_usage, "total_output_tokens", None),
                        )

                elif event_type == "error":
                    err = getattr(event, "error", None)
                    err_code = str(getattr(err, "code", "") or "")
                    err_msg = str(getattr(err, "message", "") or "").lower()
                    if "429" in err_code or "quota" in err_msg or "resource_exhausted" in err_code.lower():
                        raise GeminiQuotaError()
                    raise GeminiAPIError()

        except (AgentConfigError, GeminiAPIError):
            raise
        except (TimeoutError, asyncio.TimeoutError) as exc:
            raise GeminiTimeoutError() from exc
        except APIError as exc:
            status_code = getattr(exc, "code", None)
            exc_msg = str(exc).lower()
            if status_code == 429 or "quota" in exc_msg or "resource_exhausted" in exc_msg:
                raise GeminiQuotaError() from exc
            if status_code in {408, 504} or "timeout" in exc_msg:
                raise GeminiTimeoutError() from exc
            raise GeminiAPIError() from exc
        except Exception as exc:  # noqa: BLE001
            exc_msg = str(exc).lower()
            if "timeout" in exc_msg or "timed out" in exc_msg:
                raise GeminiTimeoutError() from exc
            raise GeminiAPIError() from exc

        function_calls: list[PendingFunctionCall] = []
        for key in call_order:
            entry = active_calls[key]
            if not entry["name"]:
                raise GeminiAPIError(
                    "AI assistant returned a tool call without a name.",
                    code="gemini_invalid_response",
                )
            parsed_args = _parse_arguments_json(entry["raw_args"], entry["step_args"])
            function_calls.append(
                PendingFunctionCall(
                    call_id=entry["id"],
                    name=entry["name"],
                    arguments=parsed_args,
                )
            )

        yield GeminiStreamChunk(
            kind="turn_complete",
            interaction_id=interaction_id,
            function_calls=function_calls,
            usage=usage,
            status=status,
        )
