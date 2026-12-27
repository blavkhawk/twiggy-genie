"""Real Streamable HTTP MCP tests for order tools (`preview_order`, `place_order`, `track_order`, `cancel_order`)."""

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
from sqlalchemy import delete

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.main import app
from app.models.order import Order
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
                db.execute(delete(Order).where(Order.user_id.in_(created_users)))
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


def test_order_tools_full_flow_high_value_and_cross_user_isolation(live_server):
    base_url, created_users = live_server

    tok_a = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["access_token"]
    tok_b = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["access_token"]
    created_users.extend([decode_access_token(tok_a), decode_access_token(tok_b)])

    async def _run():
        # User A: standard order <= ₹2,000 + track + cancel + prompt-injection check.
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok_a}"}
        ) as hc_a:
            async with streamable_http_client(f"{base_url}/mcp", http_client=hc_a) as (ra, wa):
                async with ClientSession(ra, wa) as sa:
                    await sa.initialize()

                    # D0001 = ₹343 (open restaurant R001).
                    add = await sa.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    assert add.is_error is False

                    prev = await sa.call_tool("preview_order", {})
                    assert prev.is_error is False
                    prev_data = _parse_tool_result(prev)
                    conf_a = prev_data["confirmation_id"]
                    assert prev_data["requires_additional_confirmation"] is False

                    # confirmed=False must block placement.
                    blocked = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_a, "confirmed": False},
                    )
                    assert blocked.is_error is True
                    assert _parse_tool_result(blocked)["error_code"] == "confirmation_required"

                    # User B cannot use User A's confirmation.
                    async with create_mcp_http_client(
                        headers={"Authorization": f"Bearer {tok_b}"}
                    ) as hc_b:
                        async with streamable_http_client(
                            f"{base_url}/mcp", http_client=hc_b
                        ) as (rb, wb):
                            async with ClientSession(rb, wb) as sb:
                                await sb.initialize()
                                hijack = await sb.call_tool(
                                    "place_order", {"confirmation_id": conf_a}
                                )
                                assert hijack.is_error is True
                                assert (
                                    _parse_tool_result(hijack)["error_code"]
                                    == "confirmation_not_found"
                                )

                    # User A places order with valid confirmation.
                    placed = await sa.call_tool(
                        "place_order", {"confirmation_id": conf_a}
                    )
                    assert placed.is_error is False
                    order_a = _parse_tool_result(placed)
                    order_a_id = order_a["id"]
                    assert order_a["status"] == "PLACED"
                    assert Decimal(str(order_a["total"])) == Decimal("343.00")

                    # Duplicate placement blocked.
                    dup = await sa.call_tool("place_order", {"confirmation_id": conf_a})
                    assert dup.is_error is True
                    assert _parse_tool_result(dup)["error_code"] == "confirmation_used"

                    # Track order A.
                    tracked = await sa.call_tool("track_order", {"order_id": order_a_id})
                    assert tracked.is_error is False
                    t_data = _parse_tool_result(tracked)
                    assert t_data["status"] == "PLACED"
                    assert t_data["is_simulated"] is True
                    assert t_data["is_cancellable"] is True

                    # User B cannot track or cancel User A's order.
                    async with create_mcp_http_client(
                        headers={"Authorization": f"Bearer {tok_b}"}
                    ) as hc_b2:
                        async with streamable_http_client(
                            f"{base_url}/mcp", http_client=hc_b2
                        ) as (rb2, wb2):
                            async with ClientSession(rb2, wb2) as sb2:
                                await sb2.initialize()
                                b_track = await sb2.call_tool(
                                    "track_order", {"order_id": order_a_id}
                                )
                                assert b_track.is_error is True
                                assert (
                                    _parse_tool_result(b_track)["error_code"]
                                    == "order_not_found"
                                )
                                b_cancel = await sb2.call_tool(
                                    "cancel_order", {"order_id": order_a_id}
                                )
                                assert b_cancel.is_error is True
                                assert (
                                    _parse_tool_result(b_cancel)["error_code"]
                                    == "order_not_found"
                                )

                    # User A cancels eligible PLACED order; second cancel returns already_cancelled.
                    cancelled = await sa.call_tool(
                        "cancel_order", {"order_id": order_a_id}
                    )
                    assert cancelled.is_error is False
                    assert _parse_tool_result(cancelled)["status"] == "CANCELLED"
                    cancelled_again = await sa.call_tool(
                        "cancel_order", {"order_id": order_a_id}
                    )
                    assert cancelled_again.is_error is True
                    assert (
                        _parse_tool_result(cancelled_again)["error_code"]
                        == "already_cancelled"
                    )

                    # High-value order (> ₹2,000): 7 x D0001 = ₹2,401.00.
                    add_hv = await sa.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 7}
                    )
                    assert add_hv.is_error is False
                    prev_hv = _parse_tool_result(await sa.call_tool("preview_order", {}))
                    conf_hv = prev_hv["confirmation_id"]
                    assert prev_hv["requires_additional_confirmation"] is True

                    # First call (even with additional_confirmation=True) MUST stop at step 1.
                    step1 = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": True},
                    )
                    assert step1.is_error is True
                    assert (
                        _parse_tool_result(step1)["error_code"]
                        == "additional_confirmation_required"
                    )

                    # Second call without additional_confirmation=True still blocked.
                    step2_no = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": False},
                    )
                    assert step2_no.is_error is True
                    assert (
                        _parse_tool_result(step2_no)["error_code"]
                        == "additional_confirmation_required"
                    )

                    # Separate explicit call with additional_confirmation=True succeeds.
                    step2_ok = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": True},
                    )
                    assert step2_ok.is_error is False
                    hv_order = _parse_tool_result(step2_ok)
                    assert hv_order["status"] == "PLACED"
                    assert Decimal(str(hv_order["total"])) == Decimal("2401.00")

    asyncio.run(_run())
