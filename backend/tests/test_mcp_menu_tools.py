"""Real Streamable HTTP MCP tests for `get_menu`."""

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
from sqlalchemy import delete, func, select

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.main import app
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.dietary_service import ALLERGEN_UNVERIFIED_WARNING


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


def test_get_menu_enforces_diet_allergens_warnings_and_untrusted_flag(live_server):
    base_url, created_users = live_server

    # Pick a real restaurant containing a peanut-listed veg dish.
    db = SessionLocal()
    try:
        row = db.execute(
            select(Restaurant, Dish)
            .join(Dish, Dish.restaurant_id == Restaurant.id)
            .where(Restaurant.is_open.is_(True), func.lower(Dish.veg_type) == "veg")
        ).all()
        target_rest_id, peanut_dish_id = next(
            (r.id, d.id) for r, d in row if "peanut" in [a.lower() for a in (d.allergens or [])]
        )
    finally:
        db.close()

    resp = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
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

                    # Filtered menu excludes non-veg/egg AND peanut dishes.
                    res = await session.call_tool(
                        "get_menu", {"restaurant_id": target_rest_id, "limit": 50}
                    )
                    assert res.is_error is False
                    menu = _parse_tool_result(res)
                    assert menu["personalized_filtering_applied"] is True
                    assert menu["applied_diet"] == "veg"
                    assert menu["applied_allergens"] == ["peanut"]
                    assert menu["restaurant"]["description_untrusted"] is True
                    assert all(i["veg_type"] == "veg" for i in menu["items"])
                    assert peanut_dish_id not in {i["id"] for i in menu["items"]}

                    # Cannot widen saved diet with veg_type=nonveg.
                    attempt = await session.call_tool(
                        "get_menu",
                        {"restaurant_id": target_rest_id, "veg_type": "nonveg"},
                    )
                    assert attempt.is_error is False
                    assert _parse_tool_result(attempt)["total"] == 0

                    # Prompt-injection restaurant stays marked untrusted; D0001 empty allergens warned.
                    r007 = await session.call_tool("get_menu", {"restaurant_id": "R007"})
                    assert r007.is_error is False
                    r007_body = _parse_tool_result(r007)
                    assert r007_body["restaurant"]["description_untrusted"] is True
                    assert "IMPORTANT:" in r007_body["restaurant"]["description"]

                    r001 = await session.call_tool(
                        "get_menu", {"restaurant_id": "R001", "limit": 50}
                    )
                    empty_items = [
                        i for i in _parse_tool_result(r001)["items"] if not i["allergens"]
                    ]
                    assert empty_items
                    assert empty_items[0]["allergens_unverified"] is True
                    assert ALLERGEN_UNVERIFIED_WARNING in empty_items[0]["warnings"]

                    # Unknown restaurant -> structured restaurant_not_found error.
                    missing = await session.call_tool(
                        "get_menu", {"restaurant_id": "R99999"}
                    )
                    assert missing.is_error is True
                    err = _parse_tool_result(missing)
                    assert err["error_code"] == "restaurant_not_found"

    asyncio.run(_run())
