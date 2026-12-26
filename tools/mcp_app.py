"""Official Python MCP SDK (Streamable HTTP) wrapper for the Cinipal tool server (M02-05, D25).

Exposes two MCP tools over Streamable HTTP at ``/mcp``:
  - ``read(connection, tool, arguments, investigation_id=None, call_id=None)``
  - ``list_tools(investigation_id=None)``

Authentication uses the per-turn bearer token in ``Authorization: Bearer <token>``.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import hashlib
import logging
import os
import re
from collections.abc import Callable
from threading import Event, Thread
from typing import Any
from uuid import UUID

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from common.crypto import EnvelopeCrypto, kek_provider_from_env
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore
from app.store.migrate import check_startup_schema
from connectors.store import ConnectionConflictError, PostgresConnectionStore, parse_destination_url
from gateway.http import EgressConfig
from secrets_store import SecretStore, redact_text
from tools.mcp_sync import McpSync
from tools.policy_resolve import TaskOverride
from tools.registry import ToolPermission, ToolRegistryBase, registry_for_store
from tools.server import (
    BUILTIN_LOKI_CONNECTION_ID,
    BUILTIN_PROM_CONNECTION_ID,
    ToolServer,
    _default_loki_url,
    _default_prom_url,
    register_builtin_read_tools,
)

log = logging.getLogger(__name__)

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
        call_id: UUID | None = None,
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
            call_id=call_id,
        )
        return result.to_dict()

    @mcp.tool(name="list_tools", description="List permitted read tools for the current org.")
    def list_tools_tool(investigation_id: str | None = None) -> list[dict[str, Any]]:
        token = _current_bearer_token.get()
        header_inv = _current_header_inv.get()
        expected_inv = investigation_id or header_inv
        return tool_server.list_tools(token, expected_investigation_id=expected_inv)

    return mcp


def _personal_key_actor(store: PostgresStore, authorization: str) -> tuple[str, str, str] | None:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not re.fullmatch(r"nk_personal_[A-Za-z0-9_-]{43}", token):
        return None
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE api_keys k SET last_used_at = now() FROM users u
            WHERE k.key_hash = %s AND k.kind = 'personal' AND k.revoked_at IS NULL
              AND u.id = k.owner_user_id AND u.org_id = k.org_id AND u.status = 'active'
            RETURNING u.org_id, u.id, u.role
            """,
            (hashlib.sha256(token.encode()).hexdigest(),),
        ).fetchone()
    return (str(row["org_id"]), str(row["id"]), row["role"]) if row else None


def create_asgi_app(
    tool_server: ToolServer,
    *,
    override_actor: Callable[[str], tuple[str, str, str] | None] | None = None,
) -> Starlette:
    """Build the Starlette ASGI application serving /healthz and Streamable HTTP MCP at /mcp."""
    mcp = build_mcp_server(tool_server)
    mcp_http = mcp.streamable_http_app()

    async def healthz(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "service": "cinipal-tools"})

    async def put_task_override(request: Request) -> JSONResponse:
        authorization = request.headers.get("authorization", "")
        actor = await asyncio.to_thread(override_actor, authorization) if override_actor else None
        if actor is None:
            return JSONResponse({"detail": "A personal API key is required."}, status_code=401)
        org_id, user_id, role = actor
        if role not in ("admin", "member"):
            return JSONResponse({"detail": "This role cannot set task overrides."}, status_code=403)
        task_id = request.path_params["task_id"].strip()
        try:
            tool_id = str(UUID(request.path_params["id"]))
            data = await request.json()
            permission = ToolPermission(data["permission"])
            if not task_id:
                raise ValueError("missing task")
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"detail": "A tool UUID, task ID and valid permission are required."}, status_code=422)
        override = TaskOverride(permission, user_id, role)
        try:
            scope_id = await asyncio.to_thread(tool_server.set_task_override, org_id, tool_id, task_id, override)
        except KeyError:
            return JSONResponse({"detail": "Tool or investigation not found."}, status_code=404)
        except PermissionError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=403)
        return JSONResponse({
            "tool_id": tool_id, "scope": "task", "scope_id": scope_id, "permission": permission.value,
            "set_by": user_id, "set_by_role": role,
        })

    @contextlib.asynccontextmanager
    async def lifespan(_app: Starlette):
        async with mcp.session_manager.run():
            yield

    app = Starlette(
        routes=[
            Route("/healthz", healthz, methods=["GET"]),
            Route("/tools/{id}/overrides/task/{task_id}", put_task_override, methods=["PUT"]),
            Mount("/", app=mcp_http),
        ],
        lifespan=lifespan,
    )
    app.add_middleware(_AuthContextMiddleware)
    return app


def _egress_config_from_env() -> EgressConfig:
    allow_all = os.environ.get("TOOLS_EGRESS_ALLOW_ALL", "").strip().lower() in ("1", "true", "yes")
    raw_list = os.environ.get("TOOLS_EGRESS_ALLOW_LIST", "").strip()
    domains = tuple(d.strip() for d in raw_list.split(",") if d.strip())
    return EgressConfig(domain_allow_list=domains, allow_all_domains=allow_all)


def _secret_store(store: PostgresStore, org_id: str = DEFAULT_ORG_ID) -> SecretStore | None:
    try:
        crypto = EnvelopeCrypto(kek_provider_from_env(create_if_missing=False), store)
        if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
            crypto.verify_ready(org_id)
        return SecretStore(crypto, store)
    except Exception as exc:
        if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
            raise RuntimeError("The production tools service requires a readable KEK or configured KMS.") from exc
        log.warning("credential store is off, so MCP auth cannot load secrets: %s", redact_text(str(exc)))
        return None


def create_default_app() -> Starlette:
    """Entrypoint factory for the cinipal-tools container."""
    dsn = (os.environ.get("CINIPAL_RUNTIME_DATABASE_URL") or os.environ.get("DATABASE_URL") or "").strip()
    default_org = (os.environ.get("CINIPAL_DEFAULT_ORG_ID") or DEFAULT_ORG_ID).strip()
    if dsn:
        check_startup_schema(dsn)
        store = PostgresStore(dsn, pool_size=8)
        connections = PostgresConnectionStore(dsn)
        for connection_id, name, base_url in (
            (BUILTIN_LOKI_CONNECTION_ID, "loki", _default_loki_url()),
            (BUILTIN_PROM_CONNECTION_ID, "prometheus", _default_prom_url()),
        ):
            row = connections.get_connection(connection_id, org_id=default_org)
            if row is None:
                try:
                    row = connections.create_connection(
                        default_org, name, name, (), {"base_url": base_url}, connection_id=connection_id,
                    )
                except ConnectionConflictError:
                    row = connections.get_connection(connection_id, org_id=default_org)
                    if row is None:
                        raise
            if not row.config:
                row = connections.update_connection(
                    row.id, default_org, name=row.name, plugin=row.plugin, environments=row.environments,
                    config={"base_url": base_url}, status=row.status,
                )
            if row.config.get("base_url") == base_url and connections.destination_for(default_org, row.id, base_url) is None:
                host, port, scheme = parse_destination_url(base_url)
                connections.add_destination(default_org, row.id, host=host, port=port, scheme=scheme, approved_by=default_org)
    else:
        store = MemoryStore()
        connections = None
    registry: ToolRegistryBase = registry_for_store(store)

    register_builtin_read_tools(registry, default_org)

    secrets = _secret_store(store, default_org) if dsn else None
    if secrets is not None:
        store.crypto = secrets.crypto
    server = ToolServer(
        tool_registry=registry,
        evidence_store=store,
        secret_store=secrets,
        connection_store=connections,
        egress_config=_egress_config_from_env(),
    )
    if dsn:
        from tools.mcp_servers import PostgresMcpServerStore
        sync = McpSync(connections, registry, check_outbound=server.check_outbound_policy,
                       secret_store=secrets, mcp_servers=PostgresMcpServerStore(dsn))
        Thread(target=sync.run, args=(Event(),), daemon=True).start()
    return create_asgi_app(server, override_actor=(lambda header: _personal_key_actor(store, header)) if dsn else None)


app = None


def main() -> None:
    import uvicorn

    port = int(os.environ.get("TOOLS_PORT", "8075"))
    application = create_default_app()
    uvicorn.run(application, host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    main()
