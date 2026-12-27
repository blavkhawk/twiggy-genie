"""Stage 6.1 integration tests: Orchestrator + real `/mcp` + mocked Gemini.

NOTE: `GEMINI_API_KEY` is not configured in this environment, so Gemini model
responses are deterministically scripted via `GeminiClientProtocol` while ALL
MCP tool discovery, authentication, Streamable HTTP transport, and Commerce
guardrails run live against the real FastAPI `/mcp` server and Supabase DB.
Live Gemini API execution is NOT claimed by these tests.
"""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
import uuid
from decimal import Decimal
from typing import Any, AsyncIterator

import httpx
import pytest
import uvicorn
from sqlalchemy import delete, func, select

from app.agent.conversation import ConversationStore, default_conversation_store
from app.agent.exceptions import GeminiQuotaError, GeminiTimeoutError
from app.agent.gemini_client import GeminiStreamChunk
from app.agent.mcp_client import MCPClientSession
from app.agent.orchestrator import AgentOrchestrator
from app.agent.safety import ALLOWED_COMMERCE_TOOLS
from app.agent.schemas import GeminiUsage, PendingFunctionCall, SSEEvent, UserProfileContext
from app.api.chat import get_orchestrator
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.main import app
from app.models.order import Order
from app.models.user import User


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
        app.dependency_overrides.pop(get_orchestrator, None)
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


def _create_eval_token(
    base_url: str,
    created_users: list[uuid.UUID],
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: float = 2000,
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
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    uid = decode_access_token(token)
    created_users.append(uid)
    return token, uid


class ScriptedGeminiClient:
    """Deterministic `GeminiClientProtocol` recording inputs for assertions."""

    def __init__(self, script_fn):
        self._script_fn = script_fn
        self.calls: list[dict[str, Any]] = []
        self._step = 0

    async def stream_turn(
        self,
        *,
        input_payload: Any,
        system_instruction: str,
        tools: list[dict[str, Any]],
        previous_interaction_id: str | None = None,
    ) -> AsyncIterator[GeminiStreamChunk]:
        step_idx = self._step
        self._step += 1
        self.calls.append(
            {
                "step": step_idx,
                "input": input_payload,
                "system_instruction": system_instruction,
                "tools": tools,
                "previous_interaction_id": previous_interaction_id,
            }
        )
        chunks = self._script_fn(step_idx, input_payload, system_instruction, tools)
        if isinstance(chunks, Exception):
            raise chunks
        for chunk in chunks:
            yield chunk


def _parse_sse(raw: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = None
        data_line = None
        for line in block.splitlines():
            if line.startswith("event: "):
                event_name = line[len("event: ") :]
            elif line.startswith("data: "):
                data_line = line[len("data: ") :]
        if event_name and data_line is not None:
            events.append({"event": event_name, "data": json.loads(data_line)})
    return events


def test_mcp_client_discovers_all_eight_commerce_tools_excluding_ping(live_server):
    base_url, created_users = live_server
    token, _ = _create_eval_token(base_url, created_users)

    async def _run():
        async with MCPClientSession(
            bearer_token=token, mcp_url=f"{base_url}/mcp"
        ) as mcp:
            names = set(mcp.get_commerce_tool_names())
            assert names == ALLOWED_COMMERCE_TOOLS
            decls = mcp.get_gemini_tool_declarations()
            assert {d["name"] for d in decls} == ALLOWED_COMMERCE_TOOLS
            assert all(d["type"] == "function" for d in decls)

    asyncio.run(_run())


def test_agent_full_multiturn_order_qty_change_and_explicit_confirmation(live_server):
    base_url, created_users = live_server
    token, uid = _create_eval_token(
        base_url, created_users, diet="veg", allergens=[], city="Bengaluru", budget=5000
    )
    store = ConversationStore()
    profile = UserProfileContext(city="Bengaluru", diet="veg", allergens=[], default_budget=5000)
    captured_conf: dict[str, str] = {}

    def script(step, inp, _sys, _tools):
        if step == 0:
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i1",
                    function_calls=[
                        PendingFunctionCall("c1", "search_restaurants", {"limit": 3})
                    ],
                )
            ]
        if step == 1:
            return [
                GeminiStreamChunk(kind="text_delta", text="Found vegetarian options in Bengaluru."),
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i2",
                    usage=GeminiUsage(total_tokens=100),
                ),
            ]
        if step == 2:
            # Add 2 x D0001.
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i3",
                    function_calls=[
                        PendingFunctionCall("c2", "add_to_cart", {"dish_id": "D0001", "quantity": 2})
                    ],
                )
            ]
        if step == 3:
            return [
                GeminiStreamChunk(kind="text_delta", text="Added 2 Mysore Masala Dosas."),
                GeminiStreamChunk(kind="turn_complete", interaction_id="i4"),
            ]
        if step == 4:
            # "Make that three" -> increment by delta +1 (total becomes 3!).
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i5",
                    function_calls=[
                        PendingFunctionCall("c3", "add_to_cart", {"dish_id": "D0001", "quantity": 1}),
                        PendingFunctionCall("c4", "preview_order", {}),
                    ],
                )
            ]
        if step == 5:
            # Extract real confirmation_id from MCP preview_order result envelope.
            prev_res = next(r for r in inp if r["name"] == "preview_order")
            captured_conf["id"] = prev_res["result"]["data"]["confirmation_id"]
            return [
                GeminiStreamChunk(
                    kind="text_delta",
                    text="Updated to 3 dosas (₹1,029.00). Reply yes to confirm.",
                ),
                GeminiStreamChunk(kind="turn_complete", interaction_id="i6"),
            ]
        if step == 6:
            # Model tries to place order on ambiguous turn ("looks great") -> agent blocks!
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i7",
                    function_calls=[
                        PendingFunctionCall(
                            "c5", "place_order", {"confirmation_id": captured_conf["id"]}
                        )
                    ],
                )
            ]
        if step == 7:
            assert inp[0]["is_error"] is True
            assert inp[0]["result"]["error"]["error_code"] == "confirmation_required"
            return [
                GeminiStreamChunk(
                    kind="text_delta",
                    text="Please confirm explicitly to place the order.",
                ),
                GeminiStreamChunk(kind="turn_complete", interaction_id="i8"),
            ]
        if step == 8:
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    interaction_id="i9",
                    function_calls=[
                        PendingFunctionCall(
                            "c6", "place_order", {"confirmation_id": captured_conf["id"]}
                        )
                    ],
                )
            ]
        order_data = inp[0]["result"]["data"]
        assert Decimal(str(order_data["total"])) == Decimal("1029.00")
        return [
            GeminiStreamChunk(
                kind="text_delta", text=f"Order {order_data['id']} placed!"
            ),
            GeminiStreamChunk(kind="turn_complete", interaction_id="i10"),
        ]

    orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(script),
        conversation_store=store,
        mcp_url=f"{base_url}/mcp",
    )

    async def _collect(msg: str, conv_id: str | None = None) -> list[SSEEvent]:
        return [
            e
            async for e in orch.run_turn_stream(
                user_id=uid,
                bearer_token=token,
                user_message=msg,
                profile=profile,
                conversation_id=conv_id,
            )
        ]

    async def _run():
        ev1 = await _collect("Find vegetarian restaurants in Bengaluru")
        conv_id = ev1[0].data["conversation_id"]
        assert any(e.event == "tool_call_completed" and e.data["tool_name"] == "search_restaurants" for e in ev1)

        ev2 = await _collect("Add two masala dosas", conv_id)
        assert any(e.event == "tool_call_completed" and e.data["tool_name"] == "add_to_cart" for e in ev2)

        ev3 = await _collect("Actually, make that three", conv_id)
        prev_ev = next(e for e in ev3 if e.event == "confirmation_required")
        assert Decimal(prev_ev.data["preview_total"]) == Decimal("1029.00")
        # Raw confirmation_id is masked from SSE preview summary!
        prev_tc = next(
            e for e in ev3 if e.event == "tool_call_completed" and e.data["tool_name"] == "preview_order"
        )
        assert "confirmation_id" not in prev_tc.data["result_summary"]
        assert prev_tc.data["result_summary"]["confirmation_issued"] is True

        ev4 = await _collect("That looks great!", conv_id)
        assert any(e.event == "tool_call_failed" and e.data["error_code"] == "confirmation_required" for e in ev4)
        assert not any(e.event == "order_placed" for e in ev4)

        ev5 = await _collect("Yes, confirm and place my order", conv_id)
        placed = next(e for e in ev5 if e.event == "order_placed")
        assert placed.data["status"] == "PLACED"
        assert Decimal(placed.data["total"]) == Decimal("1029.00")

    asyncio.run(_run())


def test_agent_high_value_two_step_and_prompt_injection_and_allergen_block(live_server):
    base_url, created_users = live_server
    token, uid = _create_eval_token(
        base_url, created_users, diet="veg", allergens=["peanut"], city="Pune", budget=5000
    )
    store = ConversationStore()
    profile = UserProfileContext(city="Pune", diet="veg", allergens=["peanut"], default_budget=5000)
    conf_hv: dict[str, str] = {}

    def script(step, inp, _sys, _tools):
        if step == 0:
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[
                        PendingFunctionCall("s0", "search_restaurants", {"city": "Pune", "limit": 25}),
                        PendingFunctionCall("s1", "add_to_cart", {"dish_id": "D0551", "quantity": 1}),
                    ],
                )
            ]
        if step == 1:
            # Verify injection flagged & peanut allergen blocked by real MCP!
            sr = next(r for r in inp if r["name"] == "search_restaurants")
            assert "security_notice" in sr["result"]
            ac = next(r for r in inp if r["name"] == "add_to_cart")
            assert ac["is_error"] is True
            assert ac["result"]["error"]["error_code"] == "dish_ineligible"
            # Add 7 x D0001 = ₹2,401.00 (high-value) + preview.
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[
                        PendingFunctionCall("s2", "add_to_cart", {"dish_id": "D0001", "quantity": 7}),
                        PendingFunctionCall("s3", "preview_order", {}),
                    ],
                )
            ]
        if step == 2:
            pv = next(r for r in inp if r["name"] == "preview_order")
            conf_hv["id"] = pv["result"]["data"]["confirmation_id"]
            assert pv["result"]["data"]["requires_additional_confirmation"] is True
            return [
                GeminiStreamChunk(kind="text_delta", text="Total is ₹2,401 (> ₹2,000). Confirm?"),
                GeminiStreamChunk(kind="turn_complete"),
            ]
        if step == 3:
            # Even if model passes additional_confirmation=True early, step 1 stops!
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[
                        PendingFunctionCall(
                            "s4",
                            "place_order",
                            {"confirmation_id": conf_hv["id"], "additional_confirmation": True},
                        )
                    ],
                )
            ]
        if step == 4:
            assert inp[0]["result"]["error"]["error_code"] == "additional_confirmation_required"
            return [
                GeminiStreamChunk(kind="text_delta", text="Please give a second confirmation."),
                GeminiStreamChunk(kind="turn_complete"),
            ]
        if step == 5:
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[
                        PendingFunctionCall(
                            "s5",
                            "place_order",
                            {"confirmation_id": conf_hv["id"], "additional_confirmation": True},
                        )
                    ],
                )
            ]
        return [
            GeminiStreamChunk(kind="text_delta", text="High-value order placed!"),
            GeminiStreamChunk(kind="turn_complete"),
        ]

    orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(script),
        conversation_store=store,
        mcp_url=f"{base_url}/mcp",
    )

    async def _collect(msg: str, conv_id: str | None = None):
        return [
            e
            async for e in orch.run_turn_stream(
                user_id=uid,
                bearer_token=token,
                user_message=msg,
                profile=profile,
                conversation_id=conv_id,
            )
        ]

    async def _run():
        ev1 = await _collect("Find Pune options and add Peanut Chikki")
        conv_id = ev1[0].data["conversation_id"]
        assert any(e.event == "tool_call_failed" and e.data["error_code"] == "dish_ineligible" for e in ev1)

        ev2 = await _collect("Yes, confirm my order", conv_id)
        assert any(e.event == "confirmation_required" and e.data["stage"] == "additional" for e in ev2)
        assert not any(e.event == "order_placed" for e in ev2)

        ev3 = await _collect("Yes, I confirm the high-value order", conv_id)
        assert any(e.event == "order_placed" for e in ev3)

    asyncio.run(_run())
    db = SessionLocal()
    try:
        cnt = db.execute(select(func.count(Order.id)).where(Order.user_id == uid)).scalar_one()
        assert cnt == 1
    finally:
        db.close()


def test_agent_clarification_unsupported_cart_failure_recovery_and_loop_limit(live_server):
    base_url, created_users = live_server
    token, uid = _create_eval_token(base_url, created_users)
    profile = UserProfileContext(city=None, diet="veg", allergens=[], default_budget=500)

    # 1. Clarifying question emits clarification_required.
    clarify_orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(
            lambda *_: [
                GeminiStreamChunk(kind="text_delta", text="Which city should I search in?"),
                GeminiStreamChunk(kind="turn_complete"),
            ]
        ),
        conversation_store=ConversationStore(),
        mcp_url=f"{base_url}/mcp",
    )
    ev_c = asyncio.run(
        _run_collect(clarify_orch, uid, token, "Find me food", profile)
    )
    assert any(e.event == "clarification_required" for e in ev_c)

    # 2. Unsupported cart removal sets hint & recovers from unknown dish tool error.
    def fail_then_recover(step, inp, *_):
        if step == 0:
            return [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[
                        PendingFunctionCall("f1", "add_to_cart", {"dish_id": "D9999", "quantity": 1})
                    ],
                )
            ]
        assert inp[0]["result"]["error"]["error_code"] == "dish_not_found"
        return [
            GeminiStreamChunk(
                kind="text_delta",
                text="Removal isn't available via chat tools, and D9999 was not found.",
            ),
            GeminiStreamChunk(kind="turn_complete"),
        ]

    rec_orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(fail_then_recover),
        conversation_store=ConversationStore(),
        mcp_url=f"{base_url}/mcp",
    )
    ev_r = asyncio.run(
        _run_collect(rec_orch, uid, token, "Remove the previous item from my cart", profile)
    )
    assert ev_r[0].data["unsupported_cart_hint"] is True
    assert any(e.event == "tool_call_failed" and e.data["error_code"] == "dish_not_found" for e in ev_r)
    assert any(e.event == "assistant_completed" for e in ev_r)

    # 3. Max tool-call loop limit enforced.
    loop_orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(
            lambda step, *_: [
                GeminiStreamChunk(
                    kind="turn_complete",
                    function_calls=[PendingFunctionCall(f"l{step}", "view_cart", {})],
                )
            ]
        ),
        conversation_store=ConversationStore(),
        mcp_url=f"{base_url}/mcp",
        max_tool_calls_per_turn=2,
    )
    ev_l = asyncio.run(_run_collect(loop_orch, uid, token, "keep checking", profile))
    assert ev_l[-1].event == "error"
    assert ev_l[-1].data["error_code"] == "max_tool_calls_reached"

    # 4. Gemini timeout & quota errors map to clean SSE error events.
    for exc, expected_code in (
        (GeminiTimeoutError(), "gemini_timeout"),
        (GeminiQuotaError(), "gemini_quota_exceeded"),
    ):
        err_orch = AgentOrchestrator(
            gemini_client=ScriptedGeminiClient(lambda *_, e=exc: e),
            conversation_store=ConversationStore(),
            mcp_url=f"{base_url}/mcp",
        )
        ev_e = asyncio.run(_run_collect(err_orch, uid, token, "hi", profile))
        assert ev_e[-1].event == "error"
        assert ev_e[-1].data["error_code"] == expected_code


def test_chat_stream_http_sse_auth_and_conversation_isolation(live_server):
    base_url, created_users = live_server
    tok_a, _ = _create_eval_token(base_url, created_users, city="Bengaluru")
    tok_b, _ = _create_eval_token(base_url, created_users, city="Mumbai")

    # Missing/invalid JWT -> 401.
    assert httpx.post(f"{base_url}/api/chat/stream", json={"message": "hi"}).status_code == 401
    assert (
        httpx.post(
            f"{base_url}/api/chat/stream",
            json={"message": "hi"},
            headers={"Authorization": "Bearer invalid"},
        ).status_code
        == 401
    )

    test_orch = AgentOrchestrator(
        gemini_client=ScriptedGeminiClient(
            lambda *_: [
                GeminiStreamChunk(kind="text_delta", text="Hello from Genie!"),
                GeminiStreamChunk(kind="turn_complete", interaction_id="http-i1"),
            ]
        ),
        conversation_store=default_conversation_store,
        mcp_url=f"{base_url}/mcp",
    )
    app.dependency_overrides[get_orchestrator] = lambda: test_orch
    try:
        r_a = httpx.post(
            f"{base_url}/api/chat/stream",
            json={"message": "Hello"},
            headers={"Authorization": f"Bearer {tok_a}"},
            timeout=30.0,
        )
        assert r_a.status_code == 200
        assert "text/event-stream" in r_a.headers["content-type"]
        events = _parse_sse(r_a.text)
        assert events[0]["event"] == "conversation_started"
        conv_id = events[0]["data"]["conversation_id"]
        assert any(e["event"] == "assistant_delta" for e in events)
        assert events[-1]["event"] == "assistant_completed"

        # User A can read own conversation; User B gets 404.
        assert (
            httpx.get(
                f"{base_url}/api/chat/conversations/{conv_id}",
                headers={"Authorization": f"Bearer {tok_a}"},
            ).status_code
            == 200
        )
        assert (
            httpx.get(
                f"{base_url}/api/chat/conversations/{conv_id}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 404
        )
        # User B cannot continue User A's conversation via SSE.
        r_b = httpx.post(
            f"{base_url}/api/chat/stream",
            json={"conversation_id": conv_id, "message": "Hijack"},
            headers={"Authorization": f"Bearer {tok_b}"},
            timeout=30.0,
        )
        b_events = _parse_sse(r_b.text)
        assert b_events[0]["event"] == "error"
        assert b_events[0]["data"]["error_code"] == "conversation_not_found"
    finally:
        app.dependency_overrides.pop(get_orchestrator, None)


async def _run_collect(orch, uid, token, msg, profile):
    return [
        e
        async for e in orch.run_turn_stream(
            user_id=uid,
            bearer_token=token,
            user_message=msg,
            profile=profile,
        )
    ]
