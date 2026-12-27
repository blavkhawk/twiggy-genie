"""Real Streamable HTTP MCP tests for `search_restaurants` and tool discovery."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
import uuid

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from sqlalchemy import delete

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.main import app
from app.models.user import User

EXPECTED_COMMERCE_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(base_url: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise RuntimeError(f"Server at {base_url} did not start within {timeout}s")


@pytest.fixture(scope="module")
def live_server():
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", lifespan="on")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    created_users: list[uuid.UUID] = []
    try:
        _wait_for_server(base_url)
        yield base_url, created_users
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if created_users:
            db = SessionLocal()
            try:
                db.execute(delete(User).where(User.id.in_(created_users)))
                db.commit()
            finally:
                db.close()


def _parse_tool_result(result) -> dict:
    if result.structured_content is not None and not result.is_error:
        return dict(result.structured_content)
    raw = result.content[0].text
    if result.is_error and not raw.lstrip().startswith("{"):
        idx = raw.find("{")
        if idx != -1:
            raw = raw[idx:]
    return json.loads(raw)


def test_discover_all_eight_tools_and_no_user_id_params(live_server):
    base_url, created_users = live_server
    resp = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Mumbai", "budget": 500},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    created_users.append(decode_access_token(token))

    async def _run():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {token}"}
        ) as http_client:
            async with streamable_http_client(
                f"{base_url}/mcp", http_client=http_client
            ) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools_res = await session.list_tools()
                    by_name = {t.name: t for t in tools_res.tools}
                    assert EXPECTED_COMMERCE_TOOLS.issubset(by_name.keys())
                    for name in EXPECTED_COMMERCE_TOOLS:
                        props = (by_name[name].input_schema or {}).get("properties") or {}
                        assert "user_id" not in props, f"{name} must not accept user_id"

                    # Default search uses authenticated user's profile city (Mumbai).
                    res = await session.call_tool("search_restaurants", {})
                    assert res.is_error is False
                    data = _parse_tool_result(res)
                    assert data["applied_city"] == "Mumbai"
                    assert data["city_source"] == "profile"
                    assert data["total"] == 20
                    assert all(i["description_untrusted"] is True for i in data["items"])

                    # Explicit filters override city and preserve prompt-injection flag.
                    res_pune = await session.call_tool(
                        "search_restaurants",
                        {"city": "Pune", "max_price_band": 2, "limit": 50},
                    )
                    assert res_pune.is_error is False
                    pune = _parse_tool_result(res_pune)
                    assert pune["applied_city"] == "Pune"
                    assert pune["city_source"] == "query"
                    assert all(i["price_band"] <= 2 for i in pune["items"])

                    # Blank city returns structured error payload.
                    bad = await session.call_tool(
                        "search_restaurants", {"city": "   "}
                    )
                    assert bad.is_error is True
                    err = _parse_tool_result(bad)
                    assert err["success"] is False
                    assert err["error_code"] == "invalid_parameter"

    asyncio.run(_run())
