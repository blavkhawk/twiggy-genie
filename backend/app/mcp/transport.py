"""Streamable HTTP transport wiring for mounting MCP into FastAPI.

Deployment note:
    `StreamableHTTPSessionManager` keeps session state in memory inside the
    running process. Multi-worker / multi-instance deployments require sticky
    routing, a single worker, or an external `EventStore` / stateless mode.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.types import Receive, Scope, Send

from app.core.config import settings
from app.mcp.server import mcp_server


def create_mcp_asgi_app(server: MCPServer | None = None) -> Starlette:
    """Build the authenticated Streamable HTTP Starlette app serving `/mcp`.

    Mounted at `/` *after* REST routers so exact `POST /mcp` works with no 307
    trailing-slash redirect while existing `/api/*` and `/health*` routes take
    precedence.
    """
    target_server = server or mcp_server
    security_settings = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=list(settings.MCP_ALLOWED_HOSTS),
        allowed_origins=list(settings.MCP_ALLOWED_ORIGINS),
    )

    return target_server.streamable_http_app(
        streamable_http_path=settings.MCP_SERVER_PATH,
        stateless_http=False,
        session_idle_timeout=settings.MCP_SESSION_IDLE_TIMEOUT_SECONDS,
        max_sessions=settings.MCP_MAX_SESSIONS,
        transport_security=security_settings,
    )


class ManagedMCPApp:
    """ASGI wrapper provisioning a fresh `StreamableHTTPSessionManager` per lifespan.

    `StreamableHTTPSessionManager.run()` may only be called once per instance.
    Recreating the Starlette sub-app at each lifespan start reuses the exact
    same `MCPServer` (tools and auth) while cleanly supporting repeated startup
    and shutdown cycles (such as multiple `with TestClient(app):` fixtures).
    """

    def __init__(self, server: MCPServer | None = None):
        self._server = server or mcp_server
        self._app: Starlette = create_mcp_asgi_app(self._server)

    @asynccontextmanager
    async def lifespan(self):
        self._app = create_mcp_asgi_app(self._server)
        async with self._server.session_manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._app(scope, receive, send)


mcp_asgi_app = ManagedMCPApp(mcp_server)
