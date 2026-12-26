"""MCP OAuth entry, RFC 9728 metadata, org sign-in gate, and list_investigations access rule (M04-04).

REQ-MCP-010: `/mcp` without Authorization returns 401 with WWW-Authenticate pointing at OAuth metadata (RFC 9728).
REQ-MCP-011: After sign-in, if `orgs.oidc_enabled` is false, return 403 naming the sign-in setting.
REQ-MCP-018: `list_investigations` lists every org investigation only for an Org admin signed in through OAuth.
"""

import asyncio
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from app.store import investigations, revisions, sessions

from ..auth import Principal
from ..authz import has_permission
from ..store import InvestigationRecord
from .investigations import investigation_url, public_investigation, queue_investigation
from .sessions import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT, decode_cursor, encode_cursor, queue_session_followup

router = APIRouter(prefix="/mcp")
well_known_router = APIRouter(prefix="/.well-known")


def build_streamable_server(settings):
    public_url = urlsplit(settings.public_url)
    server = FastMCP(
        "Cinipal", stateless_http=True, json_response=True, streamable_http_path="/v2",
        transport_security=TransportSecuritySettings(
            allowed_hosts=[public_url.netloc],
            allowed_origins=[f"{public_url.scheme}://{public_url.netloc}"],
        ),
    )

    def session(ctx):
        request = ctx.request_context.request
        principal = getattr(request.state, "principal", None) if request is not None else None
        if not isinstance(principal, Principal):
            raise ApiError(ErrorCode.unauthenticated, "Authentication required.")
        require_org_oidc_enabled(request, principal)
        return request, principal

    @server.tool()
    def list_investigations(ctx: Context, cursor: str | None = None, limit: int = DEFAULT_PAGE_LIMIT) -> dict:
        """List investigations for an organization administrator signed in through OIDC."""
        request, principal = session(ctx)
        return _run_list_investigations(request, principal, cursor=cursor, limit=limit)

    @server.tool()
    async def read_investigation(investigation_id: UUID, ctx: Context, wait_seconds: int = 0) -> dict:
        """Read by investigation or session ID and optionally wait for a report."""
        request, principal = session(ctx)
        _validate_wait(wait_seconds)
        return await _wait_for_report(request, principal, str(investigation_id), wait_seconds)

    @server.tool()
    async def investigate(
        ctx: Context, source: str | None = None, alertId: UUID | None = None,
        mode: Literal["default", "lightning"] = "lightning", wait_seconds: int = 0,
        follow_up_session_id: UUID | None = None,
    ) -> dict:
        """Start a durable investigation or ask a follow-up in your existing session."""
        request, principal = session(ctx)
        _validate_wait(wait_seconds)
        if not has_permission(principal.role, "investigations.run"):
            raise ApiError(ErrorCode.permission_denied, "You do not have permission to run investigations.")
        if bool(source and source.strip()) == bool(alertId) or (source is not None and len(source) > 10_000):
            raise ApiError(ErrorCode.invalid_argument, "Provide exactly one of source and alertId.")
        if follow_up_session_id:
            if alertId:
                raise ApiError(ErrorCode.invalid_argument, "A follow-up requires a question.")
            store = request.app.state.audit_store
            if store is None or store.is_memory:
                raise ApiError(ErrorCode.unavailable, "The session queue is unavailable.")
            inv_id, followup_id = await asyncio.to_thread(
                queue_session_followup, store, principal.user, follow_up_session_id, source,
                request_key=str(uuid4()), key_id=principal.key_id,
            )
            return await _wait_for_report(request, principal, inv_id, wait_seconds, followup_id=followup_id)
        row, _, _ = await asyncio.to_thread(
            queue_investigation, request, principal.user, question=source or "", alert_id=alertId,
            depth="triage" if mode == "lightning" else "always_deep", origin="mcp", reserve_session=True,
        )
        return await _wait_for_report(request, principal, row["id"], wait_seconds)

    return server


def _validate_wait(wait_seconds):
    if not 0 <= wait_seconds <= 25:
        raise ApiError(ErrorCode.invalid_argument, "wait_seconds must be between 0 and 25.")


def _read_report(request, principal, request_id, followup_id):
    store = request.app.state.audit_store
    org_id = principal.user.org_id
    if store is None:
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    row = investigations.get_investigation(store, org_id, request_id)
    if row is None:
        session = sessions.get_session(store, org_id, request_id)
        row = investigations.get_investigation(store, org_id, session["investigation_id"]) if session else None
    if row is None or (principal.role != "admin" and row["owner_id"] != principal.user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    result = public_investigation(store, org_id, row)
    result["ui_url"] = investigation_url(request, row["id"])
    if followup_id:
        followup = revisions.get_followup(store, org_id, followup_id)
        if followup is None:
            raise ApiError(ErrorCode.not_found, "Follow-up not found.")
        result["followup"] = {"id": followup_id, "state": followup["state"], "answer": followup["answer"]}
    return result


async def _wait_for_report(request, principal, request_id, wait_seconds, *, followup_id=None):
    deadline = monotonic() + wait_seconds
    while True:
        result = await asyncio.to_thread(_read_report, request, principal, request_id, followup_id)
        done = result["followup"]["state"] != "queued" if followup_id else result["isComplete"]
        remaining = deadline - monotonic()
        if done or remaining <= 0:
            return result
        await asyncio.sleep(min(1, remaining))


class McpToolCallParams(BaseModel):
    name: str
    arguments: dict = Field(default_factory=dict)


class McpJsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    method: str
    params: McpToolCallParams | None = None


def require_org_oidc_enabled(request: Request, principal: Principal) -> None:
    """Enforce REQ-MCP-011: reject MCP access with 403 when `orgs.oidc_enabled` is false."""
    org = request.app.state.store.get_org(principal.user.org_id)
    if org is None or not org.oidc_enabled:
        raise ApiError(
            ErrorCode.permission_denied,
            "OIDC sign-in (orgs.oidc_enabled) is not enabled for this organization.",
        )


def require_oauth_admin(principal: Principal | None) -> Principal:
    """Enforce REQ-MCP-018: only an Org admin signed in through OAuth may call `list_investigations`."""
    if principal is None:
        raise ApiError(ErrorCode.unauthenticated, "Authentication required.")
    if principal.auth_method != "oidc":
        raise ApiError(
            ErrorCode.permission_denied,
            "list_investigations requires an organization admin signed in through OAuth.",
        )
    if principal.role != "admin":
        raise ApiError(
            ErrorCode.permission_denied,
            "list_investigations requires an organization admin.",
        )
    return principal


def _serialize_investigation(row: InvestigationRecord) -> dict:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "owner_id": row.owner_id,
        "status": row.status,
        "slack_channel_id": row.slack_channel_id,
        "thread_ts": row.thread_ts,
        "alert_record_id": row.alert_record_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "closed_at": row.closed_at.isoformat() if row.closed_at else None,
    }


def _run_list_investigations(request: Request, principal: Principal, *, cursor: str | None = None,
                             limit: int = DEFAULT_PAGE_LIMIT) -> dict:
    require_org_oidc_enabled(request, principal)
    require_oauth_admin(principal)
    if not isinstance(limit, int) or limit < 1 or limit > MAX_PAGE_LIMIT:
        raise ApiError(ErrorCode.invalid_argument, f"limit must be between 1 and {MAX_PAGE_LIMIT}.")
    decoded_cursor = decode_cursor(cursor) if cursor is not None else None
    org_id = request.app.state.org_id
    if principal.user.org_id != org_id:
        return {"items": [], "next_cursor": None}
    rows, next_pair = request.app.state.store.list_investigations(
        org_id,
        limit=limit,
        cursor=decoded_cursor,
    )
    next_cursor = encode_cursor(*next_pair) if next_pair is not None else None
    return {
        "items": [_serialize_investigation(row) for row in rows],
        "next_cursor": next_cursor,
    }


@well_known_router.get("/oauth-protected-resource")
@well_known_router.get("/oauth-protected-resource/mcp/v2")
def oauth_protected_resource_metadata(request: Request):
    """RFC 9728 OAuth 2.0 Protected Resource Metadata for `/mcp`."""
    settings = request.app.state.settings
    if not settings.oidc_issuer:
        raise ApiError(ErrorCode.not_found, "No OAuth authorization server is configured.")
    streamable = request.url.path.endswith("/mcp/v2")
    return {
        "resource": f"{settings.public_url}/mcp" + ("/v2" if streamable else ""),
        "authorization_servers": [settings.oidc_issuer],
        "bearer_methods_supported": ["header"],
        "scopes_supported": [settings.mcp_oauth_scope],
    }


@well_known_router.get("/oauth-authorization-server")
def oauth_authorization_server_metadata(request: Request):
    settings = request.app.state.settings
    if not settings.oidc_issuer:
        raise ApiError(ErrorCode.not_found, "No OAuth authorization server is configured.")
    return RedirectResponse(f"{settings.oidc_issuer.rstrip('/')}/.well-known/openid-configuration")


@router.get("")
def mcp_entry(request: Request):
    principal: Principal | None = getattr(request.state, "principal", None)
    if principal is None:
        raise ApiError(ErrorCode.unauthenticated, "Authentication required.")
    require_org_oidc_enabled(request, principal)
    return {
        "ok": True,
        "org_id": principal.user.org_id,
        "auth_method": principal.auth_method,
        "tools": ["list_investigations"],
    }


@router.post("")
def mcp_rpc(request: Request, body: McpJsonRpcRequest):
    principal: Principal | None = getattr(request.state, "principal", None)
    if principal is None:
        raise ApiError(ErrorCode.unauthenticated, "Authentication required.")
    require_org_oidc_enabled(request, principal)
    if body.method == "tools/call" and body.params is not None and body.params.name == "list_investigations":
        args = body.params.arguments
        result = _run_list_investigations(
            request,
            principal,
            cursor=args.get("cursor"),
            limit=args.get("limit", DEFAULT_PAGE_LIMIT),
        )
        return {"jsonrpc": "2.0", "id": body.id, "result": result}
    raise ApiError(ErrorCode.not_found, f"Unknown MCP method: {body.method}")


@router.get("/tools/list_investigations")
def mcp_list_investigations(
    request: Request,
    cursor: str | None = None,
    limit: int = DEFAULT_PAGE_LIMIT,
):
    principal: Principal | None = getattr(request.state, "principal", None)
    if principal is None:
        raise ApiError(ErrorCode.unauthenticated, "Authentication required.")
    return _run_list_investigations(request, principal, cursor=cursor, limit=limit)
