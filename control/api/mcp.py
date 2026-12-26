"""MCP OAuth entry, RFC 9728 metadata, org sign-in gate, and list_investigations access rule (M04-04).

REQ-MCP-010: `/mcp` without Authorization returns 401 with WWW-Authenticate pointing at OAuth metadata (RFC 9728).
REQ-MCP-011: After sign-in, if `orgs.oidc_enabled` is false, return 403 naming the sign-in setting.
REQ-MCP-018: `list_investigations` lists every org investigation only for an Org admin signed in through OAuth.
"""

from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Request
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode

from ..auth import Principal
from ..store import InvestigationRecord
from .investigations import get_investigation
from .sessions import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT, decode_cursor, encode_cursor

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
    def read_investigation(investigation_id: UUID, ctx: Context) -> dict:
        """Read an investigation visible to the authenticated user."""
        request, principal = session(ctx)
        return get_investigation(investigation_id, request, principal.user)

    return server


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
def oauth_protected_resource_metadata(request: Request):
    """RFC 9728 OAuth 2.0 Protected Resource Metadata for `/mcp`."""
    settings = request.app.state.settings
    auth_server = settings.oidc_issuer or settings.public_url
    return {
        "resource": f"{settings.public_url}/mcp",
        "authorization_servers": [auth_server],
        "bearer_methods_supported": ["header"],
        "scopes_supported": settings.oidc_scopes.split(),
    }


@well_known_router.get("/oauth-authorization-server")
def oauth_authorization_server_metadata(request: Request):
    """RFC 8414 OAuth 2.0 Authorization Server Metadata pointing at M04-01 OIDC login."""
    settings = request.app.state.settings
    issuer = settings.oidc_issuer or settings.public_url
    return {
        "issuer": issuer,
        "authorization_endpoint": f"{settings.public_url}/auth/oidc/login",
        "token_endpoint": f"{settings.public_url}/auth/oidc/callback",
        "response_types_supported": ["code"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": settings.oidc_scopes.split(),
    }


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
