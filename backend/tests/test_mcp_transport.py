"""Real Streamable HTTP MCP transport & official client end-to-end tests.

Starts the actual FastAPI app (with `/mcp` mounted and lifespan active) on an
ephemeral `127.0.0.1` port using Uvicorn and connects using the official
`mcp.client.streamable_http.streamable_http_client` + `ClientSession`.
"""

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


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_for_server(base_url: str, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise RuntimeError(f"Server at {base_url} did not start within {timeout}s")


@pytest.fixture(scope="module")
def live_server():
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="error",
        lifespan="on",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    created_user_ids: list[uuid.UUID] = []
    try:
        _wait_for_server(base_url)
        yield base_url, created_user_ids
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        if created_user_ids:
            db = SessionLocal()
            try:
                db.execute(delete(User).where(User.id.in_(created_user_ids)))
                db.commit()
            finally:
                db.close()


def _parse_ping_payload(result) -> dict:
    if result.structured_content is not None:
        return dict(result.structured_content)
    assert result.content
    text_block = result.content[0]
    return json.loads(text_block.text)


async def _connect_discover_and_ping(
    mcp_url: str,
    token: str,
    *,
    extra_args: dict | None = None,
    ping_count: int = 1,
) -> tuple[list[str], dict, list[dict]]:
    headers = {"Authorization": f"Bearer {token}"}
    async with create_mcp_http_client(headers=headers) as http_client:
        async with streamable_http_client(mcp_url, http_client=http_client) as (
            read_stream,
            write_stream,
        ):
            async with ClientSession(read_stream, write_stream) as session:
                init_result = await session.initialize()
                assert init_result.server_info.name == "twiggy-genie-mcp"

                tools_result = await session.list_tools()
                tool_names = [t.name for t in tools_result.tools]
                ping_tool = next(t for t in tools_result.tools if t.name == "ping")
                ping_schema = ping_tool.input_schema or {}

                responses = []
                for _ in range(ping_count):
                    call_res = await session.call_tool("ping", arguments=extra_args)
                    assert call_res.is_error is False
                    responses.append(_parse_ping_payload(call_res))

                return tool_names, ping_schema, responses


def test_mcp_rejects_unauthenticated_and_invalid_tokens(live_server):
    base_url, _ = live_server
    mcp_url = f"{base_url}/mcp"
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0"},
        },
    }
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    # Missing Authorization header -> 401 (and no 307 redirect!).
    r_missing = httpx.post(mcp_url, json=init_body, headers=headers, follow_redirects=False)
    assert r_missing.status_code == 401
    assert "bearer" in r_missing.headers.get("www-authenticate", "").lower()

    # Invalid JWT -> 401.
    r_bad = httpx.post(
        mcp_url,
        json=init_body,
        headers={**headers, "Authorization": "Bearer not-a-valid-jwt"},
        follow_redirects=False,
    )
    assert r_bad.status_code == 401


def test_mcp_official_client_with_register_login_and_eval_tokens(live_server):
    base_url, created_user_ids = live_server
    mcp_url = f"{base_url}/mcp"

    # 1. Registered user token.
    email = f"mcp-reg-{uuid.uuid4().hex}@example.com"
    password = "StrongPassword!123"
    reg_resp = httpx.post(
        f"{base_url}/api/auth/register",
        json={
            "email": email,
            "password": password,
            "city": "Mumbai",
            "diet": "veg",
            "allergens": [],
            "default_budget": 500,
        },
    )
    assert reg_resp.status_code == 201
    reg_token = reg_resp.json()["access_token"]
    reg_uid = decode_access_token(reg_token)
    created_user_ids.append(reg_uid)

    # 2. Login token for the same user.
    login_resp = httpx.post(
        f"{base_url}/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200
    login_token = login_resp.json()["access_token"]

    # 3. Evaluation token.
    eval_resp = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "jain", "allergens": ["dairy"], "city": "Pune", "budget": 600},
    )
    assert eval_resp.status_code == 201
    eval_token = eval_resp.json()["access_token"]
    eval_uid = decode_access_token(eval_token)
    created_user_ids.append(eval_uid)

    async def _run():
        # Registered token: handshake, discover ONLY ping, no user_id arg, invoke twice.
        tools, ping_schema, pings = await _connect_discover_and_ping(
            mcp_url, reg_token, ping_count=2
        )
        expected_tools = {
            "ping",
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        }
        assert set(tools) == expected_tools
        assert "user_id" not in (ping_schema.get("properties") or {})
        assert len(pings) == 2
        for p in pings:
            assert p["success"] is True
            assert p["message"] == "pong"
            assert p["user_id"] == str(reg_uid)
            assert p["service"] == "twiggy-genie-mcp"
            assert "email" not in p
            assert "password" not in p

        # Login token returns same user identity (even if spoofed user_id passed).
        _, _, login_pings = await _connect_discover_and_ping(
            mcp_url,
            login_token,
            extra_args={"user_id": str(uuid.uuid4())},
        )
        assert login_pings[0]["user_id"] == str(reg_uid)

        # Eval token returns distinct eval user identity.
        _, _, eval_pings = await _connect_discover_and_ping(mcp_url, eval_token)
        assert eval_pings[0]["user_id"] == str(eval_uid)
        assert eval_pings[0]["user_id"] != str(reg_uid)

    asyncio.run(_run())


def test_mcp_concurrent_users_isolated_and_rest_routes_healthy(live_server):
    base_url, created_user_ids = live_server
    mcp_url = f"{base_url}/mcp"

    eval_a = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    )
    eval_b = httpx.post(
        f"{base_url}/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Delhi", "budget": 800},
    )
    assert eval_a.status_code == 201 and eval_b.status_code == 201
    tok_a = eval_a.json()["access_token"]
    tok_b = eval_b.json()["access_token"]
    uid_a = decode_access_token(tok_a)
    uid_b = decode_access_token(tok_b)
    created_user_ids.extend([uid_a, uid_b])

    async def _run():
        res_a, res_b = await asyncio.gather(
            _connect_discover_and_ping(mcp_url, tok_a, ping_count=3),
            _connect_discover_and_ping(mcp_url, tok_b, ping_count=3),
        )
        assert all(p["user_id"] == str(uid_a) for p in res_a[2])
        assert all(p["user_id"] == str(uid_b) for p in res_b[2])

    asyncio.run(_run())

    # Verify cross-user session ID reuse is blocked if attempted.
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "hijack-test", "version": "1.0"},
        },
    }
    base_headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    init_a = httpx.post(
        mcp_url,
        json=init_body,
        headers={**base_headers, "Authorization": f"Bearer {tok_a}"},
    )
    assert init_a.status_code == 200
    session_id_a = init_a.headers.get("mcp-session-id")
    if session_id_a:
        hijack = httpx.post(
            mcp_url,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            headers={
                **base_headers,
                "Authorization": f"Bearer {tok_b}",
                "mcp-session-id": session_id_a,
            },
        )
        assert hijack.status_code in (401, 403, 404)

    # Existing REST endpoints continue working cleanly on the same server.
    assert httpx.get(f"{base_url}/").status_code == 200
    assert httpx.get(f"{base_url}/health").status_code == 200
    assert httpx.get(f"{base_url}/health/db").status_code == 200
    assert (
        httpx.get(
            f"{base_url}/api/auth/me", headers={"Authorization": f"Bearer {tok_a}"}
        ).json()["id"]
        == str(uid_a)
    )
    assert httpx.get(f"{base_url}/api/restaurants").json()["total"] == 120
