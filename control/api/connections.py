"""Connection administration endpoints (M02-02 revocation, M02-03 model and health)."""

from __future__ import annotations

import logging
import uuid
from functools import partial
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from app.audit import tool_permissions_updated_event
from app.store.audit import insert_audit_events
from connectors.health import check_connections, health_badge, health_period_s
from connectors.mcp import McpHostNotAllowedError, require_allowed_host
from connectors.service import ConnectionValidationError
from connectors.store import (
    ConnectionConflictError,
    ConnectionNotFoundError,
    ConnectionRecord,
    normalize_host,
    normalize_port,
    normalize_scheme,
    parse_destination_url,
)
from secrets_store import SecretStoreError, redact_text
from secrets_store.store import secret_repo_for_store
from tools.mcp_auth import OAUTH, McpAuthError, OAuthSecrets
from tools.mcp_oauth import FLOW_TTL_S, finish_flow, start_flow

from ..authz import require
from ..security import new_token
from ..store import User
from .slack_actor import require_connector_service_key

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/connections")
internal_router = APIRouter()
oauth_callback_router = APIRouter()
OAUTH_CALLBACK_PATH = "/auth/mcp-oauth/callback"
OAUTH_COOKIE = "cinipal_mcp_oauth"
INTERNAL_HEALTH_PATH = "/api/v1/internal/connections/health"


@internal_router.post(INTERNAL_HEALTH_PATH, dependencies=[Depends(require_connector_service_key)])
def refresh_connection_health(request: Request):
    service = request.app.state.connection_service
    if service is None:
        raise ApiError(ErrorCode.unavailable, "The connection health service is not configured.")
    check_connections(service)
    return {"ok": True}


class ConnectionCreateRequest(BaseModel):
    name: str
    plugin: str | None = None
    environments: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, str] = Field(default_factory=dict)
    write_enabled: bool = False
    access_level: Literal["read_only", "read_write"] | None = None
    # Compatibility with the integrations form: vendor/url/token map onto plugin/config/credentials.
    vendor: str | None = None
    url: str | None = None
    token: str | None = None


class DestinationCreateRequest(BaseModel):
    url: str | None = None
    host: str | None = None
    port: int | None = None
    scheme: str | None = None


class AccessLevelRequest(BaseModel):
    access_level: Literal["read_only", "read_write"]


class RotateConnectionRequest(BaseModel):
    credentials: dict[str, str] = Field(default_factory=dict)
    token: str | None = None
    config: dict[str, Any] | None = None
    environments: list[str] | None = None


def _connection_store(request: Request):
    store = getattr(request.app.state, "connection_store", None)
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The connection store is not configured.")
    return store


def _connection_parts(request: Request):
    store = _connection_store(request)
    service = getattr(request.app.state, "connection_service", None)
    if service is None or service.secret_store is None:
        raise ApiError(ErrorCode.unavailable, "The connection credential service is not configured.")
    return store, service


def _serialize_connection(row: ConnectionRecord, health=None) -> dict[str, Any]:
    health_payload = health.public_dict() if health is not None else None
    last_error = None
    if health is not None and not health.ok:
        last_error = health.detail_redacted
    if row.status == "healthy":
        legacy_health = "healthy"
    elif row.status == "credentials_revoked":
        legacy_health = "revoked"
    elif row.status == "unhealthy" or (health is not None and not health.ok):
        legacy_health = "failed"
    else:
        legacy_health = "stale"
    return {
        **row.public_dict(),
        "last_health": health_payload,
        # Compatibility fields consumed by the existing integrations web client.
        "vendor": row.plugin,
        "url": row.config.get("base_url") or row.config.get("url") or row.config.get("region", ""),
        "access": row.access_level,
        "health": legacy_health,
        "last_checked_at": row.last_health_at.isoformat() if row.last_health_at else None,
        "last_error": last_error,
    }


def _create_payload(body: ConnectionCreateRequest) -> tuple[str, str, dict[str, Any], dict[str, str]]:
    plugin = (body.plugin or body.vendor or "").strip()
    config = dict(body.config or {})
    if body.url is not None and body.url.strip():
        config.setdefault("base_url", body.url.strip())
    credentials = dict(body.credentials or {})
    if body.token is not None and body.token.strip():
        credentials.setdefault("read", body.token)
    return body.name, plugin, config, credentials


def _raise_save_error(result) -> None:
    if not result.ok:
        raise ApiError(ErrorCode.invalid_argument, result.error or "The connection could not be verified.")


def _access_audit(request: Request, user: User):
    def record(connection_id: str, previous: str, current: str) -> None:
        event = tool_permissions_updated_event(
            user.org_id, user.id, [{"field": "access_level", "from": previous, "to": current}],
            integration_key=connection_id,
        )
        if event is not None:
            insert_audit_events(request.app.state.audit_store, [event.to_row()])
    return record


@router.post("")
def create_connection(body: ConnectionCreateRequest, request: Request,
                      user: User = Depends(require("connections.manage"))):
    """Create a connection, save it as unverified, then verify its new credentials."""
    store, service = _connection_parts(request)
    del store
    name, plugin, config, credentials = _create_payload(body)
    try:
        result = service.save(
            user.org_id,
            name=name,
            plugin_id=plugin,
            environments=body.environments,
            config=config,
            credentials=credentials,
            write_enabled=body.write_enabled,
            access_level=body.access_level,
            actor_role=user.role,
            actor_id=user.id,
            audit_access_change=_access_audit(request, user),
        )
    except ConnectionValidationError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None
    except ConnectionNotFoundError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    except ConnectionConflictError as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from None
    except Exception as exc:
        text = redact_text(str(exc))
        if "already exists" in text:
            raise ApiError(ErrorCode.conflict, text) from None
        log.error("connection save failed: %s", text)
        raise ApiError(ErrorCode.internal, "The connection could not be saved.") from None
    _raise_save_error(result)
    health = service.connections.latest_health(user.org_id, result.connection.id)
    return _serialize_connection(result.connection, health)


@router.delete("/{connection_id}")
def delete_connection(connection_id: str, request: Request,
                      user: User = Depends(require("connections.manage"))):
    """Delete a connection and record the integration.deleted audit event."""
    _store, service = _connection_parts(request)
    row = _get_connection(_store, user.org_id, connection_id)
    try:
        service.delete(user.org_id, row.id, actor_id=user.id)
    except ConnectionNotFoundError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    return Response(status_code=204)


@router.get("")
def list_connections(request: Request, user: User = Depends(require("connections.manage"))):
    """List every org connection with status and latest health metadata; never credentials."""
    store = _connection_store(request)
    items = []
    for row in store.list_connections(user.org_id):
        items.append(_serialize_connection(row, store.latest_health(user.org_id, row.id)))
    return {"items": items, "next_cursor": None}


@router.get("/capabilities")
def list_connection_capabilities(request: Request, user: User = Depends(require("connections.manage"))):
    _, service = _connection_parts(request)
    return {"items": [
        {"id": name, "health": True, "intake": list(getattr(plugin, "intake", ())),
         "read": [tool.name for tool in plugin.tools() if tool.kind == "read"],
         "write": [tool.name for tool in plugin.tools() if tool.kind == "write"],
         "external_mcp": name == "mcp"}
        for name, plugin in sorted(service.plugins.items())
    ]}


class McpHostRequest(BaseModel):
    host: str


@router.get("/mcp-allowlist")
def list_mcp_hosts(request: Request, user: User = Depends(require("connections.manage"))):
    """Hosts of the provider-hosted MCP servers this org trusts."""
    return {"items": [row.public_dict() for row in _connection_store(request).list_mcp_hosts(user.org_id)]}


@router.post("/mcp-allowlist")
def add_mcp_host(body: McpHostRequest, request: Request, user: User = Depends(require("connections.manage"))):
    store = _connection_store(request)
    try:
        return store.add_mcp_host(user.org_id, body.host, added_by=user.id).public_dict()
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None


@router.delete("/mcp-allowlist/{host}")
def remove_mcp_host(host: str, request: Request, user: User = Depends(require("connections.manage"))):
    store = _connection_store(request)
    try:
        removed = store.remove_mcp_host(user.org_id, host)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None
    if not removed:
        raise ApiError(ErrorCode.not_found, "Host is not on the allowlist.")
    return {"ok": True}


@router.get("/{connection_id}")
def get_connection(connection_id: str, request: Request,
                   user: User = Depends(require("connections.manage"))):
    """One connection with its scope text and latest health; never credentials."""
    store = _connection_store(request)
    row = _get_connection(store, user.org_id, connection_id)
    return _serialize_connection(row, store.latest_health(user.org_id, row.id))


def _get_connection(store, org_id: str, connection_id: str) -> ConnectionRecord:
    try:
        normalized_id = str(uuid.UUID(connection_id))
    except ValueError:
        raise ApiError(ErrorCode.invalid_argument, "Invalid connection id.") from None
    row = store.get_connection(normalized_id, org_id=org_id)
    if row is None:
        raise ApiError(ErrorCode.not_found, "Connection not found.")
    return row


@router.patch("/{connection_id}/access")
def set_connection_access(connection_id: str, body: AccessLevelRequest, request: Request,
                          user: User = Depends(require("connections.manage"))):
    store = _connection_store(request)
    row = _get_connection(store, user.org_id, connection_id)
    service = request.app.state.connection_service
    if service is None:
        raise ApiError(ErrorCode.unavailable, "The connection service is not configured.")
    try:
        updated = service.set_access_level(
            user.org_id, row.id, body.access_level, actor_role=user.role,
            audit_access_change=_access_audit(request, user),
        )
    except ConnectionNotFoundError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    return _serialize_connection(updated, store.latest_health(user.org_id, updated.id))


@router.get("/{connection_id}/health")
def get_connection_health(connection_id: str, request: Request,
                          user: User = Depends(require("connections.manage"))):
    store = _connection_store(request)
    row = _get_connection(store, user.org_id, connection_id)
    health = store.latest_health(user.org_id, row.id)
    return {
        "ok": health.ok if health else None,
        "checked_at": health.checked_at.isoformat() if health else None,
        "detail_redacted": health.detail_redacted if health else None,
        "badge": health_badge(health, request.app.state.sessions.clock(), health_period_s()),
    }


@router.post("/{connection_id}/test")
def recheck_connection(connection_id: str, request: Request, user: User = Depends(require("connections.manage"))):
    store, service = _connection_parts(request)
    row = _get_connection(store, user.org_id, connection_id)
    result = service.check_health(user.org_id, row.id)
    return _serialize_connection(result.connection, store.latest_health(user.org_id, row.id))


@router.post("/{connection_id}/test-query")
def run_connection_test_query(connection_id: str, request: Request,
                             user: User = Depends(require("connections.manage"))):
    row = _get_connection(_connection_store(request), user.org_id, connection_id)
    if row.status != "healthy":
        raise ApiError(ErrorCode.precondition_failed, "Connection must be healthy before running a test query.")
    check = request.app.state.connection_test_query
    if check is None:
        raise ApiError(ErrorCode.unavailable, "The connection test-query service is not configured.")
    try:
        return check(user.org_id, row.id, user.id)
    except KeyError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    except PermissionError:
        raise ApiError(ErrorCode.precondition_failed, "Test query is not available for this connection.") from None


@router.post("/{connection_id}/rotate")
def rotate_connection(connection_id: str, body: RotateConnectionRequest, request: Request,
                      user: User = Depends(require("connections.manage"))):
    """Save a new credential version for an existing connection and verify it before use."""
    store, service = _connection_parts(request)
    existing = store.get_connection(connection_id, org_id=user.org_id)
    if existing is None:
        raise ApiError(ErrorCode.not_found, "Connection not found.")
    credentials = dict(body.credentials or {})
    if body.token is not None and body.token.strip():
        credentials.setdefault("read", body.token)
    if not credentials:
        raise ApiError(ErrorCode.invalid_argument, "A new credential is required for rotation.")
    try:
        result = service.save(
            user.org_id,
            name=existing.name,
            plugin_id=existing.plugin,
            environments=list(existing.environments) if body.environments is None else body.environments,
            config=dict(existing.config) if body.config is None else body.config,
            credentials=credentials,
            connection_id=connection_id,
            actor_id=user.id,
            actor_role=user.role,
        )
    except ConnectionValidationError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None
    except ConnectionNotFoundError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    except ConnectionConflictError as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from None
    except Exception as exc:
        log.error("connection credential rotation failed: %s", redact_text(str(exc)))
        raise ApiError(ErrorCode.internal, "The connection could not be saved.") from None
    _raise_save_error(result)
    return _serialize_connection(result.connection, store.latest_health(user.org_id, result.connection.id))


@router.get("/{connection_id}/destinations")
def list_destinations(connection_id: str, request: Request,
                      user: User = Depends(require("connections.manage"))):
    store = _connection_store(request)
    if store.get_connection(connection_id, org_id=user.org_id) is None:
        raise ApiError(ErrorCode.not_found, "Connection not found.")
    return {"items": [row.public_dict() for row in store.list_destinations(user.org_id, connection_id)]}


@router.post("/{connection_id}/destinations")
def add_destination(connection_id: str, body: DestinationCreateRequest, request: Request,
                    user: User = Depends(require("connections.manage"))):
    """Approve one exact scheme/host/port destination for this connection (admin-only route)."""
    store = _connection_store(request)
    if store.get_connection(connection_id, org_id=user.org_id) is None:
        raise ApiError(ErrorCode.not_found, "Connection not found.")
    try:
        if body.url is not None and body.url.strip():
            host, port, scheme = parse_destination_url(body.url)
        else:
            if body.host is None or body.scheme is None:
                raise ValueError("destination requires either url or host and scheme")
            scheme = normalize_scheme(body.scheme)
            host = normalize_host(body.host)
            port = normalize_port(body.port, scheme)
        row = store.add_destination(
            user.org_id,
            connection_id,
            host=host,
            port=port,
            scheme=scheme,
            approved_by=user.id,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None
    except ConnectionNotFoundError:
        raise ApiError(ErrorCode.not_found, "Connection not found.") from None
    return row.public_dict()


@router.post("/{connection_id}/credentials/revoke")
def revoke_connection_credentials(
    connection_id: str,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Admin-only endpoint to revoke and zero every credential of a connection (REQ-DEP-100)."""
    try:
        normalized_id = str(uuid.UUID(connection_id))
    except ValueError:
        raise ApiError(ErrorCode.invalid_argument, "Invalid connection id.") from None

    secret_store = getattr(request.app.state, "secret_store", None)
    try:
        if secret_store is not None:
            revoked_count = secret_store.revoke_all(normalized_id, org=user.org_id)
        else:
            db = getattr(request.app.state.store, "db", None)
            repo = secret_repo_for_store(db)
            revoked_count = repo.revoke_all(normalized_id, org_id=user.org_id)
    except SecretStoreError as exc:
        log.error("credential revocation failed: %s", redact_text(str(exc)))
        raise ApiError(ErrorCode.internal, "The credentials could not be revoked.") from None
    except Exception as exc:
        log.error("credential revocation failed: %s", redact_text(str(exc)))
        raise ApiError(ErrorCode.internal, "The credentials could not be revoked.") from None

    connection_store = getattr(request.app.state, "connection_store", None)
    if connection_store is not None:
        try:
            connection_store.mark_credentials_revoked(user.org_id, normalized_id)
        except Exception as exc:
            log.error("connection revocation status update failed: %s", redact_text(str(exc)))

    log.info(
        "connection credentials revoked via API: connection=%s org=%s by=%s count=%d",
        normalized_id,
        user.org_id,
        user.id,
        revoked_count,
    )
    return {
        "connection_id": normalized_id,
        "status": "credentials_revoked",
        "revoked_count": revoked_count,
    }


def _require_ui(request: Request) -> None:
    """OAuth is started by a person in the web app, never with a key or token (REQ-MCP-026)."""
    principal = getattr(request.state, "principal", None)
    if request.headers.get("authorization") is not None or getattr(principal, "session_id", None) is None:
        raise ApiError(ErrorCode.permission_denied, "OAuth can be started from the web app only.")


@router.post("/{connection_id}/oauth/start")
def start_mcp_oauth(connection_id: str, request: Request, response: Response,
                    user: User = Depends(require("connections.manage"))):
    """Begin the authorization-code flow of an MCP connection; the browser opens the returned URL."""
    _require_ui(request)
    store, service = _connection_parts(request)
    row = _get_connection(store, user.org_id, connection_id)
    auth = row.config.get("auth") or {}
    auth_type = auth.get("type") or row.config.get("auth_type")
    if row.plugin != "mcp" or auth_type != OAUTH:
        raise ApiError(ErrorCode.precondition_failed, "This connection does not use OAuth.")
    settings = request.app.state.settings
    browser_token = new_token()
    try:
        require_allowed_host(store, user.org_id, row.config["url"])
        url = start_flow(
            org_id=user.org_id,
            connection_id=row.id,
            server_url=row.config["url"],
            scope=auth.get("scope"),
            redirect_uri=settings.public_url + OAUTH_CALLBACK_PATH,
            browser_token=browser_token,
            secrets=OAuthSecrets(service.secret_store, user.org_id, row.id),
            flows=request.app.state.mcp_oauth_flows,
            check_url=partial(store.require_destination, user.org_id, row.id),
        )
    except PermissionError as exc:
        raise ApiError(ErrorCode.precondition_failed,
                       f"Approve this destination for the connection first: {redact_text(str(exc))}") from None
    except (McpAuthError, McpHostNotAllowedError) as exc:
        raise ApiError(ErrorCode.precondition_failed, str(exc)) from None
    # Lax: the authorization server sends the browser back cross-site, without the strict session cookie.
    response.set_cookie(OAUTH_COOKIE, browser_token, path=OAUTH_CALLBACK_PATH, max_age=FLOW_TTL_S,
                        secure=settings.secure_cookies, httponly=True, samesite="lax")
    return {"authorization_url": url}


@oauth_callback_router.get(OAUTH_CALLBACK_PATH)
def finish_mcp_oauth(request: Request, state: str = "", code: str = "", error: str = ""):
    """Where the authorization server sends the browser. The one-time state and cookie identify the flow."""
    flow = request.app.state.mcp_oauth_flows.take(state, request.cookies.get(OAUTH_COOKIE, ""))
    if flow is None:
        raise ApiError(ErrorCode.invalid_argument, "This authorization has expired or is not yours. Start again.")
    if error or not code:
        raise ApiError(ErrorCode.precondition_failed, "The authorization server did not grant access.")
    store, service = _connection_parts(request)
    try:
        finish_flow(flow, code, OAuthSecrets(service.secret_store, flow.org_id, flow.connection_id),
                    check_url=partial(store.require_destination, flow.org_id, flow.connection_id))
    except (McpAuthError, PermissionError) as exc:
        raise ApiError(ErrorCode.precondition_failed, redact_text(str(exc))) from None
    result = service.check_health(flow.org_id, flow.connection_id)
    return {"connection_id": flow.connection_id, "authorized": True, "healthy": result.ok}
