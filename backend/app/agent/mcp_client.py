"""Authenticated MCP client connecting the agent to `/mcp` via Streamable HTTP.

All commerce operations MUST pass through this client using the official
`mcp==2.4.1` Python SDK. Never import or call backend commerce services directly
from the agent package.
"""

from __future__ import annotations

import json
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from app.agent.exceptions import MCPConnectionError
from app.agent.safety import ALLOWED_COMMERCE_TOOLS
from app.agent.schemas import ToolExecutionResult
from app.core.config import settings


def _resolve_mcp_url(override_url: str | None = None) -> str:
    if override_url and override_url.strip():
        return override_url.strip()
    if settings.AGENT_MCP_URL.strip():
        return settings.AGENT_MCP_URL.strip()
    return settings.MCP_RESOURCE_SERVER_URL.strip()


def _parse_mcp_result(tool_name: str, result: Any) -> ToolExecutionResult:
    """Decode `CallToolResult` into a structured `ToolExecutionResult`."""
    if not result.is_error:
        if result.structured_content is not None:
            data = dict(result.structured_content)
        elif result.content and hasattr(result.content[0], "text"):
            raw = result.content[0].text
            try:
                parsed = json.loads(raw)
                data = parsed if isinstance(parsed, dict) else {"value": parsed}
            except json.JSONDecodeError:
                data = {"text": raw}
        else:
            data = {}
        return ToolExecutionResult(tool_name=tool_name, is_error=False, data=data)

    # Error path: mcp==2.4.1 prefixes ToolError text with "Error executing tool <name>: ".
    raw_text = ""
    if result.content and hasattr(result.content[0], "text"):
        raw_text = str(result.content[0].text)
    json_text = raw_text
    if not json_text.lstrip().startswith("{"):
        idx = json_text.find("{")
        if idx != -1:
            json_text = json_text[idx:]

    try:
        payload = json.loads(json_text)
        if isinstance(payload, dict) and "error_code" in payload:
            return ToolExecutionResult(
                tool_name=tool_name,
                is_error=True,
                data=payload.get("details") if isinstance(payload.get("details"), dict) else {},
                error_code=str(payload.get("error_code")),
                error_message=str(payload.get("message") or "Tool execution failed."),
                action_hint=payload.get("action_hint"),
            )
    except json.JSONDecodeError:
        pass

    # Strip internal prefixes if present without leaking raw tracebacks.
    safe_msg = raw_text
    if "Traceback" in safe_msg:
        safe_msg = "Tool execution failed due to an internal error."
    elif safe_msg.startswith(f"Error executing tool {tool_name}: "):
        safe_msg = safe_msg[len(f"Error executing tool {tool_name}: ") :]
    return ToolExecutionResult(
        tool_name=tool_name,
        is_error=True,
        error_code="tool_execution_error",
        error_message=safe_msg[:300] or "Tool execution failed.",
    )


def convert_mcp_tool_to_gemini_declaration(tool: Any) -> dict[str, Any]:
    """Convert an official MCP `Tool` schema into a Gemini Interactions tool dict."""
    raw_schema = dict(tool.input_schema or {})
    # Strip JSON Schema metadata keys that may confuse function parameter parsers.
    parameters: dict[str, Any] = {
        "type": raw_schema.get("type", "object"),
        "properties": raw_schema.get("properties", {}),
    }
    if "required" in raw_schema:
        parameters["required"] = raw_schema["required"]
    if "$defs" in raw_schema:
        parameters["$defs"] = raw_schema["$defs"]
    return {
        "type": "function",
        "name": tool.name,
        "description": (tool.description or "").strip(),
        "parameters": parameters,
    }


class MCPClientSession:
    """Async context manager holding one authenticated Streamable HTTP MCP session."""

    def __init__(
        self,
        bearer_token: str,
        *,
        mcp_url: str | None = None,
        timeout_seconds: float = 30.0,
    ):
        self._bearer_token = bearer_token
        self._mcp_url = _resolve_mcp_url(mcp_url)
        self._timeout_seconds = timeout_seconds
        self._exit_stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self.server_instructions: str | None = None
        self.discovered_tools: list[Any] = []

    async def __aenter__(self) -> "MCPClientSession":
        if not self._bearer_token or not self._bearer_token.strip():
            raise MCPConnectionError(
                "Missing authentication token for MCP server.",
                code="mcp_auth_error",
            )
        stack = AsyncExitStack()
        try:
            http_client = await stack.enter_async_context(
                create_mcp_http_client(
                    headers={"Authorization": f"Bearer {self._bearer_token}"},
                )
            )
            read_stream, write_stream = await stack.enter_async_context(
                streamable_http_client(self._mcp_url, http_client=http_client)
            )
            session = await stack.enter_async_context(
                ClientSession(read_stream, write_stream)
            )
            init_result = await session.initialize()
            self.server_instructions = getattr(init_result, "instructions", None)
            tools_result = await session.list_tools()
            self.discovered_tools = list(tools_result.tools)
            self._exit_stack = stack
            self._session = session
            return self
        except Exception as exc:  # noqa: BLE001
            await stack.aclose()
            msg = str(exc)
            if "401" in msg or "403" in msg or "Unauthorized" in msg:
                raise MCPConnectionError(
                    "Authentication failed when connecting to the MCP server.",
                    code="mcp_auth_error",
                ) from exc
            raise MCPConnectionError(
                "Could not establish connection to the MCP server."
            ) from exc

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._session = None
        if self._exit_stack is not None:
            stack = self._exit_stack
            self._exit_stack = None
            await stack.aclose()

    def get_commerce_tool_names(self) -> list[str]:
        return [t.name for t in self.discovered_tools if t.name in ALLOWED_COMMERCE_TOOLS]

    def get_gemini_tool_declarations(self) -> list[dict[str, Any]]:
        return [
            convert_mcp_tool_to_gemini_declaration(t)
            for t in self.discovered_tools
            if t.name in ALLOWED_COMMERCE_TOOLS
        ]

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> ToolExecutionResult:
        if self._session is None:
            raise MCPConnectionError("MCP session is not open.")
        try:
            raw_result = await self._session.call_tool(tool_name, arguments=arguments)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if "401" in msg or "403" in msg or "Unauthorized" in msg:
                raise MCPConnectionError(
                    "Authentication failed while calling an MCP tool.",
                    code="mcp_auth_error",
                ) from exc
            return ToolExecutionResult(
                tool_name=tool_name,
                is_error=True,
                error_code="mcp_transport_error",
                error_message="Tool server failed while executing the request.",
            )
        return _parse_mcp_result(tool_name, raw_result)
