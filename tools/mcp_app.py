"""Official Python MCP SDK (Streamable HTTP) wrapper for the Cinipal tool server (M02-05, D25).

Exposes two MCP tools over Streamable HTTP at ``/mcp``:
  - ``read(connection, tool, arguments, investigation_id=None)``
  - ``list_tools(investigation_id=None)``

Authentication uses the per-turn bearer token in ``Authorization: Bearer <token>``.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import os
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from connector.app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore
from connector.app.store.migrate import apply_migrations
from gateway.http import EgressConfig
from tools.registry import ToolRegistryBase, registry_for_store
from tools.server import (
    BUILTIN_LOKI_CONNECTION_ID,
    BUILTIN_PROM_CONNECTION_ID,
    ToolServer,
    register_builtin_read_tools,
)

_current_bearer_token: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "cinipal_tools_bearer_token",
    default=None,
)
_current_header_inv: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "cinipal_tools_header_investigation_id",
    default=None,
)


class _AuthContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        auth = request.headers.get("authorization")
        header_inv = request.headers.get("x-cinipal-investigation-id")
        tok_token = _current_bearer_token.set(auth)
        inv_token = _current_header_inv.set(header_inv)
        try:
            return await call_next(request)
        finally:
            _current_bearer_token.reset(tok_token)
            _current_header_inv.reset(inv_token)


def build_mcp_server(tool_server: ToolServer) -> FastMCP:
    """Create the official MCP SDK FastMCP server bound to a ToolServer instance."""
    mcp = FastMCP(
        name="cinipal-tools",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/mcp",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @mcp.tool(name="read", description="Run an allowlisted read-only tool and record evidence.")
    async def read_tool(
        connection: str,
        tool: str,
        arguments: dict[str, Any],
        investigation_id: str | None = None,
    ) -> dict[str, Any]:
        token = _current_bearer_token.get()
        header_inv = _current_header_inv.get()
        expected_inv = investigation_id or header_inv
        result = await asyncio.to_thread(
            tool_server.read,
            token=token,
            connection=connection,
            tool=tool,
            arguments=arguments,
            expected_investigation_id=expected_inv,
        )
        return result.to_dict()

    @mcp.tool(name="list_tools", description="List permitted read tools for the current org.")
    def list_tools_tool(investigation_id: str | None = None) -> list[dict[str, Any]]:
        token = _current_bearer_token.get()
        header_inv = _current_header_inv.get()
        expected_inv = investigation_id or header_inv
        return tool_server.list_tools(token, expected_investigation_id=expected_inv)

    return mcp


def create_asgi_app(tool_server: ToolServer) -> Starlette:
    """Build the Starlette ASGI application serving /healthz and Streamable HTTP MCP at /mcp."""
    mcp = build_mcp_server(tool_server)
    mcp_http = mcp.streamable_http_app()

    async def healthz(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "service": "cinipal-tools"})

    @contextlib.asynccontextmanager
    async def lifespan(_app: Starlette):
        async with mcp.session_manager.run():
            yield

    app = Starlette(
        routes=[
            Route("/healthz", healthz, methods=["GET"]),
            Mount("/", app=mcp_http),
        ],
        lifespan=lifespan,
    )
    app.add_middleware(_AuthContextMiddleware)
    return app


def _egress_config_from_env() -> EgressConfig | None:
    allow_all = os.environ.get("TOOLS_EGRESS_ALLOW_ALL", "").strip().lower() in ("1", "true", "yes")
    raw_list = os.environ.get("TOOLS_EGRESS_ALLOW_LIST", "").strip()
    if not allow_all and not raw_list:
        return None
    domains = tuple(d.strip() for d in raw_list.split(",") if d.strip())
    return EgressConfig(domain_allow_list=domains, allow_all_domains=allow_all)


def create_default_app() -> Starlette:
    """Entrypoint factory for the cinipal-tools container."""
    dsn = (os.environ.get("DATABASE_URL") or "").strip()
    default_org = (os.environ.get("CINIPAL_DEFAULT_ORG_ID") or DEFAULT_ORG_ID).strip()
    if dsn:
        apply_migrations(dsn)
        store = PostgresStore(dsn)
        with store.connection() as conn:
            for connection_id, name in (
                (BUILTIN_LOKI_CONNECTION_ID, "loki"),
                (BUILTIN_PROM_CONNECTION_ID, "prometheus"),
            ):
                conn.execute(
                    """INSERT INTO connections (id, org_id, name, plugin)
                       VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO NOTHING""",
                    (connection_id, default_org, name, name),
                )
    else:
        store = MemoryStore()
    registry: ToolRegistryBase = registry_for_store(store)

    register_builtin_read_tools(registry, default_org)

    server = ToolServer(
        tool_registry=registry,
        evidence_store=store,
        egress_config=_egress_config_from_env(),
    )
    return create_asgi_app(server)


app = None


def main() -> None:
    import uvicorn

    port = int(os.environ.get("TOOLS_PORT", "8075"))
    application = create_default_app()
    uvicorn.run(application, host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    main()
