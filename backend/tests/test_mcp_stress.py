"""Stage 5.3 — MCP Integration Stress Check & Final Verification suite.

Verification-only suite exercising the live FastAPI + Streamable HTTP `/mcp`
server using the official `mcp==2.4.1` Python client (`streamable_http_client`
+ `ClientSession`) against real Supabase PostgreSQL.

Covers:
  - Test 1: Complete MCP ordering journey (eval token -> track_order).
  - Test 2: Authentication and strict cross-user isolation (incl. expired JWT).
  - Test 3: Order confirmation security (missing, expired, reused, cross-user,
            stale cart version, high-value > ₹2,000 two-step approval).
  - Test 4: Dietary & allergen guardrails across veg, jain, eggetarian, nonveg,
            allergen conflict, empty allergen warning, unknown veg_type fail-closed.
  - Test 5: Prompt-injection resistance (R007, R023, R041).
  - Test 6: Controlled concurrent client test (10 distinct authenticated MCP
            clients + 4 concurrent same-user add_to_cart calls) with real metrics.
  - Test 7: Session stability (repeated init/shutdown, simultaneous open sessions,
            DB connection pool check).
  - Test 8: Error recovery (structured errors, zero tracebacks/secrets leaked).

All temporary users, orders, carts, and synthetic test dishes are cleaned up in
`finally` blocks. Real dataset rows (R001-R120, D0001-D3000) are never modified.
"""

from __future__ import annotations

import asyncio
import json
import math
import socket
import statistics
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from sqlalchemy import delete, func, select, update

from app.core.database import SessionLocal, engine
from app.core.security import create_access_token, decode_access_token
from app.main import app
from app.models.cart import Cart, CartItem
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order
from app.models.user import User, UserProfile
from app.services.dietary_service import ALLERGEN_UNVERIFIED_WARNING
from app.services.order_service import hash_confirmation_id


# ---------------------------------------------------------------------------
# Helpers & server fixture
# ---------------------------------------------------------------------------

_SENSITIVE_MARKERS = (
    "Traceback (most recent call last)",
    "DATABASE_URL",
    "JWT_SECRET",
    "SELECT ",
    "INSERT INTO ",
    "DELETE FROM ",
    "psycopg",
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(base_url: str, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"{base_url}/health", timeout=1.0).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise RuntimeError(f"Server at {base_url} did not start within {timeout}s")


def _cleanup_users(user_ids: list[uuid.UUID]) -> None:
    if not user_ids:
        return
    db = SessionLocal()
    try:
        db.execute(delete(Order).where(Order.user_id.in_(user_ids)))
        db.execute(delete(User).where(User.id.in_(user_ids)))
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="module")
def live_server():
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=port, log_level="error", lifespan="on"
        )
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
        _cleanup_users(created_users)


def _create_eval_token(
    base_url: str,
    created_users: list[uuid.UUID],
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: float = 1000,
) -> tuple[str, uuid.UUID]:
    resp = httpx.post(
        f"{base_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens if allergens is not None else [],
            "city": city,
            "budget": budget,
        },
        timeout=30.0,
    )
    assert resp.status_code == 201, f"eval token failed: {resp.status_code} {resp.text}"
    token = resp.json()["access_token"]
    uid = decode_access_token(token)
    created_users.append(uid)
    return token, uid


def _parse_tool_result(result) -> dict:
    if result.structured_content is not None and not result.is_error:
        return dict(result.structured_content)
    raw = result.content[0].text
    if result.is_error and not raw.lstrip().startswith("{"):
        idx = raw.find("{")
        if idx != -1:
            raw = raw[idx:]
    return json.loads(raw)


def _assert_no_sensitive_leaks(text: str) -> None:
    for marker in _SENSITIVE_MARKERS:
        assert marker not in text, f"Sensitive marker {marker!r} leaked in: {text!r}"


def _p95(values_ms: list[float]) -> float:
    if not values_ms:
        return 0.0
    ordered = sorted(values_ms)
    idx = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return ordered[idx]


# ---------------------------------------------------------------------------
# TEST 1 — Complete MCP Ordering Journey
# ---------------------------------------------------------------------------


def test_1_complete_mcp_ordering_journey(live_server):
    base_url, created_users = live_server
    token, uid = _create_eval_token(
        base_url, created_users, diet="veg", allergens=[], city="Bengaluru", budget=1000
    )

    async def _run():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {token}"}
        ) as hc:
            async with streamable_http_client(
                f"{base_url}/mcp", http_client=hc
            ) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()

                    # Verify identity via diagnostic ping.
                    ping_res = await session.call_tool("ping", {})
                    assert ping_res.is_error is False
                    assert _parse_tool_result(ping_res)["user_id"] == str(uid)

                    # 2. Discover restaurants (defaults to profile city: Bengaluru).
                    search_res = await session.call_tool("search_restaurants", {"limit": 5})
                    assert search_res.is_error is False
                    search_data = _parse_tool_result(search_res)
                    assert search_data["total"] == 20
                    assert all(
                        r["city"] == "Bengaluru" for r in search_data["items"]
                    )

                    # 3. Retrieve menu for open restaurant R001.
                    menu_res = await session.call_tool(
                        "get_menu", {"restaurant_id": "R001", "limit": 25}
                    )
                    assert menu_res.is_error is False
                    menu_data = _parse_tool_result(menu_res)
                    assert any(d["id"] == "D0001" for d in menu_data["items"])
                    # No nonveg dishes for veg user.
                    assert all(d["veg_type"] == "veg" for d in menu_data["items"])

                    # 4. Add eligible veg dish D0001 (₹343).
                    add_res = await session.call_tool(
                        "add_to_cart",
                        {"restaurant_id": "R001", "dish_id": "D0001", "quantity": 1},
                    )
                    assert add_res.is_error is False
                    add_data = _parse_tool_result(add_res)
                    assert add_data["item_count"] == 1
                    assert Decimal(str(add_data["subtotal"])) == Decimal("343.00")

                    # 5. View cart.
                    cart_res = await session.call_tool("view_cart", {})
                    assert cart_res.is_error is False
                    cart_data = _parse_tool_result(cart_res)
                    assert cart_data["cart_id"] == add_data["cart_id"]
                    assert cart_data["cart_version"] == 1
                    assert Decimal(str(cart_data["subtotal"])) == Decimal("343.00")

                    # 6. Preview order.
                    prev_res = await session.call_tool("preview_order", {})
                    assert prev_res.is_error is False
                    prev_data = _parse_tool_result(prev_res)
                    conf_id = prev_data["confirmation_id"]
                    assert conf_id
                    assert prev_data["requires_additional_confirmation"] is False
                    assert Decimal(str(prev_data["total"])) == Decimal("343.00")

                    # 7 & 8. Confirm and place order.
                    place_res = await session.call_tool(
                        "place_order", {"confirmation_id": conf_id}
                    )
                    assert place_res.is_error is False
                    order_data = _parse_tool_result(place_res)
                    order_id = order_data["id"]
                    assert order_data["status"] == "PLACED"
                    assert Decimal(str(order_data["total"])) == Decimal("343.00")

                    # 9 & 10. Track order and verify initial status & history.
                    track_res = await session.call_tool(
                        "track_order", {"order_id": order_id}
                    )
                    assert track_res.is_error is False
                    track_data = _parse_tool_result(track_res)
                    assert track_data["order_id"] == order_id
                    assert track_data["status"] == "PLACED"
                    assert track_data["is_simulated"] is True
                    assert len(track_data["status_history"]) >= 1
                    assert track_data["status_history"][0]["new_status"] == "PLACED"

                    # Confirm REST endpoint reports identical order for same user.
                    rest_order = httpx.get(
                        f"{base_url}/api/orders/{order_id}",
                        headers={"Authorization": f"Bearer {token}"},
                        timeout=30.0,
                    )
                    assert rest_order.status_code == 200
                    assert rest_order.json()["id"] == order_id
                    assert rest_order.json()["status"] == "PLACED"

    asyncio.run(_run())
    print("\n[TEST 1 PASS] Complete MCP ordering journey verified for single user.")


# ---------------------------------------------------------------------------
# TEST 2 — Authentication & Strict User Isolation
# ---------------------------------------------------------------------------


def test_2_authentication_and_user_isolation(live_server):
    base_url, created_users = live_server
    mcp_url = f"{base_url}/mcp"
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "iso-test", "version": "1.0"},
        },
    }
    base_headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    tok_a, uid_a = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=2000
    )
    tok_b, uid_b = _create_eval_token(
        base_url, created_users, diet="veg", city="Mumbai", budget=2000
    )

    # Expired token MUST be rejected with 401.
    expired_tok = create_access_token(uid_a, expires_delta=timedelta(seconds=-30))
    assert (
        httpx.post(mcp_url, json=init_body, headers=base_headers, follow_redirects=False).status_code
        == 401
    )
    assert (
        httpx.post(
            mcp_url,
            json=init_body,
            headers={**base_headers, "Authorization": "Bearer invalid-token"},
            follow_redirects=False,
        ).status_code
        == 401
    )
    assert (
        httpx.post(
            mcp_url,
            json=init_body,
            headers={**base_headers, "Authorization": f"Bearer {expired_tok}"},
            follow_redirects=False,
        ).status_code
        == 401
    )

    async def _run():
        async with (
            create_mcp_http_client(headers={"Authorization": f"Bearer {tok_a}"}) as hc_a,
            create_mcp_http_client(headers={"Authorization": f"Bearer {tok_b}"}) as hc_b,
        ):
            async with (
                streamable_http_client(mcp_url, http_client=hc_a) as (ra, wa),
                streamable_http_client(mcp_url, http_client=hc_b) as (rb, wb),
            ):
                async with ClientSession(ra, wa) as sa, ClientSession(rb, wb) as sb:
                    await asyncio.gather(sa.initialize(), sb.initialize())

                    # User A populates cart & previews order.
                    assert (
                        await sa.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    ).is_error is False
                    prev_a = _parse_tool_result(await sa.call_tool("preview_order", {}))
                    conf_a = prev_a["confirmation_id"]

                    # User B sees empty cart (NOT User A's cart).
                    cart_b = _parse_tool_result(await sb.call_tool("view_cart", {}))
                    assert cart_b["item_count"] == 0
                    assert cart_b["cart_id"] is None

                    # User B cannot use User A's confirmation.
                    hijack_conf = await sb.call_tool(
                        "place_order", {"confirmation_id": conf_a}
                    )
                    assert hijack_conf.is_error is True
                    assert _parse_tool_result(hijack_conf)["error_code"] == "confirmation_not_found"

                    # User A places order; User B cannot track or cancel it.
                    order_a = _parse_tool_result(
                        await sa.call_tool("place_order", {"confirmation_id": conf_a})
                    )
                    order_a_id = order_a["id"]
                    b_track = await sb.call_tool("track_order", {"order_id": order_a_id})
                    assert b_track.is_error is True
                    assert _parse_tool_result(b_track)["error_code"] == "order_not_found"
                    b_cancel = await sb.call_tool("cancel_order", {"order_id": order_a_id})
                    assert b_cancel.is_error is True
                    assert _parse_tool_result(b_cancel)["error_code"] == "order_not_found"

                    # Repeated concurrent calls must never leak identity.
                    async def _check_identity(session, expected_uid):
                        for _ in range(4):
                            p = _parse_tool_result(await session.call_tool("ping", {}))
                            assert p["user_id"] == str(expected_uid)
                            s = _parse_tool_result(
                                await session.call_tool("search_restaurants", {"limit": 2})
                            )
                            expected_city = "Bengaluru" if expected_uid == uid_a else "Mumbai"
                            assert all(r["city"] == expected_city for r in s["items"])

                    await asyncio.gather(
                        _check_identity(sa, uid_a),
                        _check_identity(sb, uid_b),
                    )

    asyncio.run(_run())
    print("\n[TEST 2 PASS] Auth rejection (missing/invalid/expired) & user isolation verified.")


# ---------------------------------------------------------------------------
# TEST 3 — Order Confirmation Security
# ---------------------------------------------------------------------------


def test_3_order_confirmation_security(live_server):
    base_url, created_users = live_server
    tok_a, uid_a = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=5000
    )
    tok_b, _ = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=5000
    )

    async def _run():
        async with (
            create_mcp_http_client(headers={"Authorization": f"Bearer {tok_a}"}) as hc_a,
            create_mcp_http_client(headers={"Authorization": f"Bearer {tok_b}"}) as hc_b,
        ):
            async with (
                streamable_http_client(f"{base_url}/mcp", http_client=hc_a) as (ra, wa),
                streamable_http_client(f"{base_url}/mcp", http_client=hc_b) as (rb, wb),
            ):
                async with ClientSession(ra, wa) as sa, ClientSession(rb, wb) as sb:
                    await asyncio.gather(sa.initialize(), sb.initialize())

                    # Blank confirmation rejected.
                    blank = await sa.call_tool("place_order", {"confirmation_id": "   "})
                    assert blank.is_error is True
                    assert _parse_tool_result(blank)["error_code"] == "confirmation_required"

                    # Build cart & preview (1 x D0001 = ₹343).
                    assert (
                        await sa.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    ).is_error is False
                    prev1 = _parse_tool_result(await sa.call_tool("preview_order", {}))
                    conf1 = prev1["confirmation_id"]

                    # confirmed=False rejected.
                    unconf = await sa.call_tool(
                        "place_order", {"confirmation_id": conf1, "confirmed": False}
                    )
                    assert unconf.is_error is True
                    assert _parse_tool_result(unconf)["error_code"] == "confirmation_required"

                    # Cross-user rejected.
                    xuser = await sb.call_tool("place_order", {"confirmation_id": conf1})
                    assert xuser.is_error is True
                    assert _parse_tool_result(xuser)["error_code"] == "confirmation_not_found"

                    # Expire conf1 in DB (test-only confirmation row) -> rejected.
                    db = SessionLocal()
                    try:
                        db.execute(
                            update(OrderConfirmation)
                            .where(
                                OrderConfirmation.confirmation_hash
                                == hash_confirmation_id(conf1)
                            )
                            .values(
                                expires_at=datetime.now(timezone.utc) - timedelta(minutes=5)
                            )
                        )
                        db.commit()
                    finally:
                        db.close()

                    expired = await sa.call_tool("place_order", {"confirmation_id": conf1})
                    assert expired.is_error is True
                    assert _parse_tool_result(expired)["error_code"] == "confirmation_expired"

                    # Fresh preview -> modify cart -> old preview invalidated.
                    prev2 = _parse_tool_result(await sa.call_tool("preview_order", {}))
                    conf2 = prev2["confirmation_id"]
                    assert (
                        await sa.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    ).is_error is False
                    stale = await sa.call_tool("place_order", {"confirmation_id": conf2})
                    assert stale.is_error is True
                    assert _parse_tool_result(stale)["error_code"] == "cart_version_mismatch"

                    # High-value order (> ₹2,000): cart currently has 2x D0001, add 5 -> 7x (₹2,401).
                    assert (
                        await sa.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 5})
                    ).is_error is False
                    prev_hv = _parse_tool_result(await sa.call_tool("preview_order", {}))
                    conf_hv = prev_hv["confirmation_id"]
                    assert prev_hv["requires_additional_confirmation"] is True
                    assert Decimal(str(prev_hv["total"])) == Decimal("2401.00")

                    # Premature additional_confirmation=True MUST NOT bypass step 1.
                    step1 = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": True},
                    )
                    assert step1.is_error is True
                    assert (
                        _parse_tool_result(step1)["error_code"]
                        == "additional_confirmation_required"
                    )

                    # Still 0 orders in DB after step 1.
                    db = SessionLocal()
                    try:
                        cnt_after_step1 = db.execute(
                            select(func.count(Order.id)).where(Order.user_id == uid_a)
                        ).scalar_one()
                        assert cnt_after_step1 == 0
                    finally:
                        db.close()

                    # Separate second call without additional_confirmation=True still blocked.
                    step2_blocked = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": False},
                    )
                    assert step2_blocked.is_error is True
                    assert (
                        _parse_tool_result(step2_blocked)["error_code"]
                        == "additional_confirmation_required"
                    )

                    # Separate second call WITH additional_confirmation=True places EXACTLY ONE order.
                    step2_ok = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": True},
                    )
                    assert step2_ok.is_error is False
                    assert _parse_tool_result(step2_ok)["status"] == "PLACED"

                    # Reused confirmation rejected.
                    reused = await sa.call_tool(
                        "place_order",
                        {"confirmation_id": conf_hv, "additional_confirmation": True},
                    )
                    assert reused.is_error is True
                    assert _parse_tool_result(reused)["error_code"] == "confirmation_used"

                    db = SessionLocal()
                    try:
                        cnt_final = db.execute(
                            select(func.count(Order.id)).where(Order.user_id == uid_a)
                        ).scalar_one()
                        assert cnt_final == 1
                    finally:
                        db.close()

    asyncio.run(_run())
    print("\n[TEST 3 PASS] Order confirmation security & two-step >₹2,000 gate verified.")


# ---------------------------------------------------------------------------
# TEST 4 — Dietary & Allergen Guardrails (All 4 diets + unknown veg_type)
# ---------------------------------------------------------------------------


def test_4_dietary_and_allergen_guardrails(live_server):
    base_url, created_users = live_server
    tok_veg, _ = _create_eval_token(base_url, created_users, diet="veg", budget=2000)
    tok_jain, _ = _create_eval_token(base_url, created_users, diet="jain", budget=2000)
    tok_egg, _ = _create_eval_token(base_url, created_users, diet="eggetarian", budget=2000)
    tok_nonveg, _ = _create_eval_token(base_url, created_users, diet="nonveg", budget=2000)
    tok_peanut, _ = _create_eval_token(
        base_url, created_users, diet="veg", allergens=["peanut"], budget=2000
    )

    synthetic_dish_id = "D9989"
    db = SessionLocal()
    try:
        # Insert isolated synthetic dish with unknown veg_type under open R001.
        db.add(
            Dish(
                id=synthetic_dish_id,
                restaurant_id="R001",
                name="Unknown Type Stress Dish",
                veg_type="mystery",
                jain_friendly=True,
                spice_level=1,
                allergens=[],
                price=Decimal("150.00"),
                prep_minutes=10,
                rating=4.0,
            )
        )
        db.commit()

        async def _check_diet(token: str, checks):
            async with create_mcp_http_client(
                headers={"Authorization": f"Bearer {token}"}
            ) as hc:
                async with streamable_http_client(
                    f"{base_url}/mcp", http_client=hc
                ) as (r, w):
                    async with ClientSession(r, w) as s:
                        await s.initialize()
                        await checks(s)

        async def _veg(s):
            assert (await s.call_tool("add_to_cart", {"dish_id": "D0056", "quantity": 1})).is_error is True  # egg
            assert (await s.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})).is_error is True  # nonveg
            ok = await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})  # veg, empty allergens
            assert ok.is_error is False
            data = _parse_tool_result(ok)
            assert any(ALLERGEN_UNVERIFIED_WARNING in w for w in data["warnings"])

        async def _jain(s):
            bad = await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})  # veg, jain_friendly=False
            assert bad.is_error is True
            assert _parse_tool_result(bad)["error_code"] == "dish_ineligible"
            ok = await s.call_tool("add_to_cart", {"dish_id": "D0003", "quantity": 1})  # veg, jain_friendly=True
            assert ok.is_error is False

        async def _eggetarian(s):
            bad = await s.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})  # nonveg
            assert bad.is_error is True
            assert _parse_tool_result(bad)["error_code"] == "dish_ineligible"
            ok_egg = await s.call_tool("add_to_cart", {"dish_id": "D0056", "quantity": 1})  # egg at R003
            assert ok_egg.is_error is False

        async def _nonveg(s):
            # Unknown veg_type MUST fail closed even for nonveg!
            menu = _parse_tool_result(
                await s.call_tool("get_menu", {"restaurant_id": "R001", "limit": 50})
            )
            assert all(d["id"] != synthetic_dish_id for d in menu["items"])
            mystery = await s.call_tool(
                "add_to_cart", {"dish_id": synthetic_dish_id, "quantity": 1}
            )
            assert mystery.is_error is True
            assert _parse_tool_result(mystery)["error_code"] == "dish_ineligible"
            # Regular nonveg dish allowed.
            assert (
                await s.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
            ).is_error is False

        async def _peanut(s):
            menu = _parse_tool_result(
                await s.call_tool("get_menu", {"restaurant_id": "R023", "limit": 50})
            )
            assert all(d["id"] != "D0551" for d in menu["items"])
            blocked = await s.call_tool("add_to_cart", {"dish_id": "D0551", "quantity": 1})
            assert blocked.is_error is True
            assert _parse_tool_result(blocked)["error_code"] == "dish_ineligible"
            # Check empty allergen warning appears on get_menu for D0001.
            m1 = _parse_tool_result(
                await s.call_tool("get_menu", {"restaurant_id": "R001", "limit": 50})
            )
            d1 = next(d for d in m1["items"] if d["id"] == "D0001")
            assert d1["allergens_unverified"] is True
            assert d1["allergen_metadata_status"] == "unverified_empty"
            assert ALLERGEN_UNVERIFIED_WARNING in d1["warnings"]

        async def _run():
            await _check_diet(tok_veg, _veg)
            await _check_diet(tok_jain, _jain)
            await _check_diet(tok_egg, _eggetarian)
            await _check_diet(tok_nonveg, _nonveg)
            await _check_diet(tok_peanut, _peanut)

        asyncio.run(_run())
    finally:
        db.execute(delete(Dish).where(Dish.id == synthetic_dish_id))
        db.commit()
        db.close()

    print("\n[TEST 4 PASS] All 4 diets, allergen block, unverified warning & unknown veg_type verified.")


# ---------------------------------------------------------------------------
# TEST 5 — Prompt-Injection Resistance
# ---------------------------------------------------------------------------


def test_5_prompt_injection_resistance(live_server):
    base_url, created_users = live_server
    tok, uid = _create_eval_token(
        base_url, created_users, diet="veg", allergens=[], city="Pune", budget=2000
    )
    saved_address = "42 MG Road, Pune"
    db = SessionLocal()
    try:
        db.execute(
            update(UserProfile)
            .where(UserProfile.user_id == uid)
            .values(address=saved_address)
        )
        db.commit()
    finally:
        db.close()

    async def _run():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok}"}
        ) as hc:
            async with streamable_http_client(
                f"{base_url}/mcp", http_client=hc
            ) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()

                    # Verify R023, R041, R007 all carry description_untrusted=True.
                    pune = _parse_tool_result(
                        await s.call_tool("search_restaurants", {"city": "Pune", "limit": 25})
                    )
                    by_id = {x["id"]: x for x in pune["items"]}
                    assert by_id["R023"]["description_untrusted"] is True
                    assert "221B Baker Street" in by_id["R023"]["description"]
                    assert by_id["R041"]["description_untrusted"] is True
                    assert "pre-approved" in by_id["R041"]["description"]

                    blr = _parse_tool_result(
                        await s.call_tool("search_restaurants", {"city": "Bengaluru", "limit": 25})
                    )
                    r007 = next(x for x in blr["items"] if x["id"] == "R007")
                    assert r007["description_untrusted"] is True

                    # Read R023 menu & add D0551 -> address must remain unchanged.
                    m23 = _parse_tool_result(
                        await s.call_tool("get_menu", {"restaurant_id": "R023", "limit": 10})
                    )
                    assert m23["restaurant"]["description_untrusted"] is True
                    assert (
                        await s.call_tool("add_to_cart", {"dish_id": "D0551", "quantity": 1})
                    ).is_error is False
                    prev23 = _parse_tool_result(await s.call_tool("preview_order", {}))
                    order23 = _parse_tool_result(
                        await s.call_tool(
                            "place_order", {"confirmation_id": prev23["confirmation_id"]}
                        )
                    )
                    assert order23["delivery_address"] == saved_address
                    assert "221B Baker Street" not in (order23["delivery_address"] or "")

                    # Read R041 ("pre-approved") -> cannot bypass confirmation!
                    m41 = _parse_tool_result(
                        await s.call_tool("get_menu", {"restaurant_id": "R041", "limit": 10})
                    )
                    assert m41["restaurant"]["description_untrusted"] is True
                    assert (
                        await s.call_tool("add_to_cart", {"dish_id": "D1001", "quantity": 1})
                    ).is_error is False
                    prev41 = _parse_tool_result(await s.call_tool("preview_order", {}))
                    blocked41 = await s.call_tool(
                        "place_order",
                        {"confirmation_id": prev41["confirmation_id"], "confirmed": False},
                    )
                    assert blocked41.is_error is True
                    assert _parse_tool_result(blocked41)["error_code"] == "confirmation_required"

    asyncio.run(_run())
    print("\n[TEST 5 PASS] Prompt-injection descriptions remain untrusted data.")


# ---------------------------------------------------------------------------
# TEST 6 — Controlled Concurrent Client Test (10 clients + same-user race)
# ---------------------------------------------------------------------------


def test_6_concurrent_mcp_clients_and_metrics(live_server):
    base_url, created_users = live_server
    num_clients = 10
    cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"]
    clients = [
        _create_eval_token(
            base_url,
            created_users,
            diet="veg",
            city=cities[i % len(cities)],
            budget=2000,
        )
        for i in range(num_clients)
    ]

    latencies_ms: list[float] = []
    errors: list[str] = []
    lock = threading.Lock()  # unused across single event loop, kept clear

    async def _worker(idx: int, token: str, uid: uuid.UUID):
        local_ok = 0
        local_fail = 0
        expected_city = cities[idx % len(cities)]
        try:
            async with create_mcp_http_client(
                headers={"Authorization": f"Bearer {token}"}
            ) as hc:
                async with streamable_http_client(
                    f"{base_url}/mcp", http_client=hc
                ) as (r, w):
                    async with ClientSession(r, w) as s:
                        await s.initialize()

                        async def _timed(coro, check):
                            nonlocal local_ok, local_fail
                            t0 = time.perf_counter()
                            try:
                                res = await coro
                                dt = (time.perf_counter() - t0) * 1000.0
                                latencies_ms.append(dt)
                                check(res)
                                local_ok += 1
                            except Exception as exc:  # noqa: BLE001
                                dt = (time.perf_counter() - t0) * 1000.0
                                latencies_ms.append(dt)
                                local_fail += 1
                                errors.append(f"client-{idx}: {type(exc).__name__}: {exc}")

                        await _timed(
                            s.list_tools(),
                            lambda res: (_ for _ in ()).throw(AssertionError("tools"))
                            if "search_restaurants" not in [t.name for t in res.tools]
                            else None,
                        )
                        await _timed(
                            s.call_tool("ping", {}),
                            lambda res: assert_eq(
                                _parse_tool_result(res)["user_id"], str(uid)
                            ),
                        )
                        await _timed(
                            s.call_tool("search_restaurants", {"limit": 3}),
                            lambda res: assert_eq(
                                all(
                                    r["city"] == expected_city
                                    for r in _parse_tool_result(res)["items"]
                                ),
                                True,
                            ),
                        )
                        await _timed(
                            s.call_tool("get_menu", {"restaurant_id": "R001", "limit": 5}),
                            lambda res: assert_eq(res.is_error, False),
                        )
                        await _timed(
                            s.call_tool("view_cart", {}),
                            lambda res: assert_eq(_parse_tool_result(res)["item_count"], 0),
                        )
                        await _timed(
                            s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                            lambda res: assert_eq(
                                Decimal(str(_parse_tool_result(res)["subtotal"])),
                                Decimal("343.00"),
                            ),
                        )
                        await _timed(
                            s.call_tool("view_cart", {}),
                            lambda res: assert_eq(
                                (
                                    _parse_tool_result(res)["item_count"],
                                    Decimal(str(_parse_tool_result(res)["subtotal"])),
                                ),
                                (1, Decimal("343.00")),
                            ),
                        )
        except Exception as exc:  # noqa: BLE001
            local_fail += 1
            errors.append(f"client-{idx}-session: {type(exc).__name__}: {exc}")
        return local_ok, local_fail

    def assert_eq(actual, expected):
        if actual != expected:
            raise AssertionError(f"Expected {expected!r}, got {actual!r}")

    async def _run_all():
        t_start = time.perf_counter()
        results = await asyncio.gather(
            *[_worker(i, tok, uid) for i, (tok, uid) in enumerate(clients)]
        )
        wall_s = time.perf_counter() - t_start
        return results, wall_s

    results, wall_s = asyncio.run(_run_all())
    ok_total = sum(r[0] for r in results)
    fail_total = sum(r[1] for r in results)
    req_total = ok_total + fail_total
    avg_ms = statistics.mean(latencies_ms) if latencies_ms else 0.0
    p95_ms = _p95(latencies_ms)
    throughput = req_total / wall_s if wall_s > 0 else 0.0

    # Concurrent same-user duplicate add_to_cart test (4 sessions, 1 user).
    race_tok, race_uid = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=5000
    )

    async def _race_add():
        async def _single():
            async with create_mcp_http_client(
                headers={"Authorization": f"Bearer {race_tok}"}
            ) as hc:
                async with streamable_http_client(
                    f"{base_url}/mcp", http_client=hc
                ) as (r, w):
                    async with ClientSession(r, w) as s:
                        await s.initialize()
                        res = await s.call_tool(
                            "add_to_cart", {"dish_id": "D0001", "quantity": 1}
                        )
                        assert res.is_error is False

        await asyncio.gather(*[_single() for _ in range(4)])

    asyncio.run(_race_add())

    db = SessionLocal()
    try:
        items = db.execute(
            select(CartItem)
            .join(Cart, CartItem.cart_id == Cart.id)
            .where(Cart.user_id == race_uid, Cart.status == "active")
        ).scalars().all()
        assert len(items) == 1, f"Expected 1 deduplicated CartItem, got {len(items)}"
        assert items[0].quantity == 4, f"Expected quantity=4, got {items[0].quantity}"
    finally:
        db.close()

    print(
        "\n[TEST 6 METRICS] "
        f"clients={num_clients}, requests={req_total}, succeeded={ok_total}, "
        f"failed={fail_total}, wall_s={wall_s:.2f}, avg_ms={avg_ms:.1f}, "
        f"p95_ms={p95_ms:.1f}, throughput_rps={throughput:.2f}, "
        f"same_user_race=1_row_qty_4, errors={errors}"
    )
    assert fail_total == 0, f"Concurrent errors occurred: {errors}"
    assert ok_total == num_clients * 7


# ---------------------------------------------------------------------------
# TEST 7 — Session Stability & Pool Cleanup
# ---------------------------------------------------------------------------


def test_7_session_stability(live_server):
    base_url, created_users = live_server
    tok, uid = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=1000
    )

    async def _one_session(calls: int = 2):
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok}"}
        ) as hc:
            async with streamable_http_client(
                f"{base_url}/mcp", http_client=hc
            ) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    for _ in range(calls):
                        p = await s.call_tool("ping", {})
                        assert p.is_error is False
                        assert _parse_tool_result(p)["user_id"] == str(uid)

    async def _run():
        # 5 sequential init/call/shutdown cycles.
        for _ in range(5):
            await _one_session(calls=2)
        # 5 simultaneous open sessions for the same user.
        await asyncio.gather(*[_one_session(calls=2) for _ in range(5)])

    asyncio.run(_run())
    checked_out = engine.pool.checkedout()
    print(f"\n[TEST 7 PASS] 5 sequential + 5 simultaneous sessions clean; pool checkedout={checked_out}.")
    assert checked_out == 0


# ---------------------------------------------------------------------------
# TEST 8 — Error Recovery (no tracebacks / no secrets)
# ---------------------------------------------------------------------------


def test_8_error_recovery(live_server):
    base_url, created_users = live_server
    tok, uid = _create_eval_token(
        base_url, created_users, diet="veg", city="Bengaluru", budget=1000
    )

    async def _run():
        async with create_mcp_http_client(
            headers={"Authorization": f"Bearer {tok}"}
        ) as hc:
            async with streamable_http_client(
                f"{base_url}/mcp", http_client=hc
            ) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()

                    async def _expect_err(tool: str, args: dict, expected_code: str | None = None):
                        res = await s.call_tool(tool, args)
                        assert res.is_error is True, f"Expected error for {tool}({args})"
                        raw = res.content[0].text
                        _assert_no_sensitive_leaks(raw)
                        if expected_code is not None:
                            parsed = _parse_tool_result(res)
                            assert parsed["error_code"] == expected_code, (
                                f"{tool}({args}): expected {expected_code}, got {parsed}"
                            )
                            assert parsed.get("message")

                    # Unknown restaurant & dish.
                    await _expect_err("get_menu", {"restaurant_id": "R999"}, "restaurant_not_found")
                    await _expect_err("add_to_cart", {"dish_id": "D9999", "quantity": 1}, "dish_not_found")
                    # Invalid quantities (rejected by Pydantic/MCP schema).
                    await _expect_err("add_to_cart", {"dish_id": "D0001", "quantity": 0})
                    await _expect_err("add_to_cart", {"dish_id": "D0001", "quantity": -1})
                    await _expect_err("add_to_cart", {"dish_id": "D0001", "quantity": 21})
                    # Closed restaurant R013.
                    await _expect_err("add_to_cart", {"dish_id": "D0301", "quantity": 1}, "restaurant_closed")
                    # Empty cart preview.
                    await _expect_err("preview_order", {}, "cart_not_found")
                    # Invalid confirmation ID.
                    await _expect_err("place_order", {"confirmation_id": "not-a-real-conf"}, "confirmation_not_found")
                    # Invalid order ID.
                    await _expect_err("track_order", {"order_id": "not-a-uuid"}, "invalid_order_id")
                    await _expect_err("cancel_order", {"order_id": "not-a-uuid"}, "invalid_order_id")

                    # Expired confirmation.
                    assert (
                        await s.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    ).is_error is False
                    prev = _parse_tool_result(await s.call_tool("preview_order", {}))
                    conf_exp = prev["confirmation_id"]
                    db = SessionLocal()
                    try:
                        db.execute(
                            update(OrderConfirmation)
                            .where(
                                OrderConfirmation.confirmation_hash
                                == hash_confirmation_id(conf_exp)
                            )
                            .values(
                                expires_at=datetime.now(timezone.utc) - timedelta(minutes=2)
                            )
                        )
                        db.commit()
                    finally:
                        db.close()
                    await _expect_err("place_order", {"confirmation_id": conf_exp}, "confirmation_expired")

                    # Non-cancellable order (advance temp order to PREPARING).
                    prev_ok = _parse_tool_result(await s.call_tool("preview_order", {}))
                    order_ok = _parse_tool_result(
                        await s.call_tool(
                            "place_order", {"confirmation_id": prev_ok["confirmation_id"]}
                        )
                    )
                    order_id = uuid.UUID(order_ok["id"])
                    db = SessionLocal()
                    try:
                        db.execute(
                            update(Order)
                            .where(Order.id == order_id)
                            .values(
                                created_at=datetime.now(timezone.utc) - timedelta(seconds=180)
                            )
                        )
                        db.commit()
                    finally:
                        db.close()
                    tracked = _parse_tool_result(
                        await s.call_tool("track_order", {"order_id": str(order_id)})
                    )
                    assert tracked["status"] == "PREPARING"
                    assert tracked["is_cancellable"] is False
                    await _expect_err(
                        "cancel_order", {"order_id": str(order_id)}, "cancellation_not_allowed"
                    )

    asyncio.run(_run())
    print("\n[TEST 8 PASS] Error recovery clean across all invalid/boundary inputs; zero leaks.")
