"""Connection administration endpoints (M02-02 revocation, M02-03 model and health)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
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

from ..authz import require
from ..store import User

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/connections")


class ConnectionCreateRequest(BaseModel):
    name: str
    plugin: str | None = None
    environments: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)
    credentials: dict[str, str] = Field(default_factory=dict)
    write_enabled: bool = False
    # Compatibility with the integrations form: vendor/url/token map onto plugin/config/credentials.
    vendor: str | None = None
    url: str | None = None
    token: str | None = None


class DestinationCreateRequest(BaseModel):
    url: str | None = None
    host: str | None = None
    port: int | None = None
    scheme: str | None = None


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
    if service is None:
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
        "url": row.config.get("base_url", ""),
        "access": "read_write" if row.write_enabled else "read_only",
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


@router.get("")
def list_connections(request: Request, user: User = Depends(require("connections.manage"))):
    """List every org connection with status and latest health metadata; never credentials."""
    store = _connection_store(request)
    items = []
    for row in store.list_connections(user.org_id):
        items.append(_serialize_connection(row, store.latest_health(user.org_id, row.id)))
    return {"items": items, "next_cursor": None}


@router.get("/{connection_id}")
def get_connection(connection_id: str, request: Request,
                   user: User = Depends(require("connections.manage"))):
    """One connection with its scope text and latest health; never credentials."""
    store = _connection_store(request)
    try:
        normalized_id = str(uuid.UUID(connection_id))
    except ValueError:
        raise ApiError(ErrorCode.invalid_argument, "Invalid connection id.") from None
    row = store.get_connection(normalized_id, org_id=user.org_id)
    if row is None:
        raise ApiError(ErrorCode.not_found, "Connection not found.")
    return _serialize_connection(row, store.latest_health(user.org_id, row.id))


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
