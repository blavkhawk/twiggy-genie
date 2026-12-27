"""Real Streamable HTTP MCP tests for `add_to_cart` and `view_cart`."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
import uuid
from decimal import Decimal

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


def test_cart_tools_guardrails_and_concurrent_user_isolation(live_server):
    base_url, created_users = live_server

    db = SessionLocal()
    try:
        veg_dish = db.execute(
            select(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(
                Restaurant.is_open.is_(True),
                func.lower(Dish.veg_type) == "veg",
                Dish.price <= Decimal("350.00"),
                Dish.id == "D0001",
            )
        ).scalar_one()
        nonveg_dish = (
            db.execute(
                select(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(Restaurant.is_open.is_(True), func.lower(Dish.veg_type) == "nonveg")
            )
            .scalars()
            .first()
        )
        peanut_dish = next(
            d
            for d in db.execute(
                select(Dish)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(Restaurant.is_open.is_(True), func.lower(Dish.veg_type) == "veg")
            ).scalars()
            if "peanut" in [a.lower() for a in (d.allergens or [])]
        )
        assert nonveg_dish is not None
    finally:
        db.close()

    tok_a = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()["access_token"]
    tok_b = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 2000},
    ).json()["access_token"]
    created_users.extend([decode_access_token(tok_a), decode_access_token(tok_b)])

    async def _user_a_flow():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok_a}"}
        ) as hc:
            async with streamable_http_client(f"{base_url}/mcp", http_client=hc) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()

                    # Starts empty.
                    empty = _parse_tool_result(await s.call_tool("view_cart", {}))
                    assert empty["status"] == "empty"

                    # Valid veg dish D0001 (₹343) succeeds.
                    added = await s.call_tool(
                        "add_to_cart",
                        {"restaurant_id": "R001", "dish_id": veg_dish.id, "quantity": 1},
                    )
                    assert added.is_error is False
                    cart = _parse_tool_result(added)
                    assert Decimal(str(cart["subtotal"])) == Decimal("343.00")

                    # Adding second unit exceeds ₹500 budget -> structured budget_exceeded.
                    over = await s.call_tool(
                        "add_to_cart", {"dish_id": veg_dish.id, "quantity": 1}
                    )
                    assert over.is_error is True
                    assert _parse_tool_result(over)["error_code"] == "budget_exceeded"

                    # Nonveg dish rejected -> dish_ineligible.
                    bad_diet = await s.call_tool(
                        "add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1}
                    )
                    assert bad_diet.is_error is True
                    assert _parse_tool_result(bad_diet)["error_code"] == "dish_ineligible"

                    # Peanut dish rejected independently of veg diet.
                    bad_alg = await s.call_tool(
                        "add_to_cart", {"dish_id": peanut_dish.id, "quantity": 1}
                    )
                    assert bad_alg.is_error is True
                    assert _parse_tool_result(bad_alg)["error_code"] == "dish_ineligible"

                    # Mismatched restaurant_id rejected.
                    mismatch = await s.call_tool(
                        "add_to_cart",
                        {"restaurant_id": "R002", "dish_id": veg_dish.id, "quantity": 1},
                    )
                    assert mismatch.is_error is True
                    assert _parse_tool_result(mismatch)["error_code"] == "dish_restaurant_mismatch"

                    # Final cart still holds only 1x D0001.
                    final = _parse_tool_result(await s.call_tool("view_cart", {}))
                    assert final["item_count"] == 1
                    assert final["items"][0]["dish_id"] == "D0001"
                    assert final["items"][0]["quantity"] == 1

    async def _user_b_flow():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok_b}"}
        ) as hc:
            async with streamable_http_client(f"{base_url}/mcp", http_client=hc) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    # User B sees empty cart (isolated from User A) and can add nonveg.
                    assert _parse_tool_result(await s.call_tool("view_cart", {}))["status"] == "empty"
                    added_b = await s.call_tool(
                        "add_to_cart", {"dish_id": nonveg_dish.id, "quantity": 1}
                    )
                    assert added_b.is_error is False
                    cart_b = _parse_tool_result(added_b)
                    assert cart_b["items"][0]["dish_id"] == nonveg_dish.id

    async def _run():
        await asyncio.gather(_user_a_flow(), _user_b_flow())

    asyncio.run(_run())
