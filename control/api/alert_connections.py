"""Admin API for alert & incident-channel webhook setup, token rotation, and health checks (M05-02).

Covers:
- REQ-WEB-054: Create webhook action returning endpoint URL and token once; later reads return
  only the token prefix and creation timestamp.
- REQ-INT-122: Test endpoint running the connection's normalising template against a sample payload
  and returning normalized alerts or the health-check error list (missing `id`, `time`, `action`
  or invalid JSON).
- Token rotation: generates a fresh 32-byte base64url token, updates `token_hash` (and encrypted
  copy in M02 SecretStore when configured), and returns the new token once.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from secrets_store import redact_text

from ..authz import require
from ..ingest.alerts import AlertTemplateError, render_alert_payload
from ..ingest.cloudwatch import CLOUDWATCH_DISABLED_MESSAGE, aws_connector_connected
from ..ingest.poller import DEFAULT_POLL_TOOLS
from tools.server import ToolServerError
from ..ingest.store import (
    VALID_CONNECTION_KINDS,
    VALID_MIN_SEVERITIES,
    AlertConnection,
    AlertStore,
    MemoryAlertStore,
    generate_ingest_token,
    hash_ingest_token,
    ingest_token_prefix,
)
from ..store import User

log = logging.getLogger("cinipal.control.alert_connections")
router = APIRouter(prefix="/api/v1/alert-connections")

_SOURCE_TO_KIND: dict[str, str] = {
    "grafana": "grafana",
    "sentry": "sentry",
    "cloudwatch": "cloudwatch",
    "poller": "poller",
    "incident_channel": "channel",
    "channel": "channel",
    "pagerduty": "generic",
    "datadog": "generic",
    "opsgenie": "generic",
    "custom": "generic",
    "generic": "generic",
}

VALID_SOURCES = frozenset({
    "grafana",
    "pagerduty",
    "datadog",
    "opsgenie",
    "custom",
    "sentry",
    "cloudwatch",
    "incident_channel",
    "poller",
})


class CreateAlertConnectionRequest(BaseModel):
    name: str
    kind: str | None = None
    source: str | None = None
    template: dict[str, Any] = Field(default_factory=dict)
    auto_investigate: bool = True
    min_severity: str = "warning"
    poll_every_s: int | None = None
    poll_config: dict[str, Any] = Field(default_factory=dict)


class UpdateAlertConnectionRequest(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    auto_investigate: bool | None = None
    min_severity: str | None = None
    template: dict[str, Any] | None = None
    poll_every_s: int | None = None
    poll_config: dict[str, Any] | None = None


def _alert_store(request: Request) -> AlertStore:
    store = getattr(request.app.state, "alert_store", None)
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The alert connection store is not configured.")
    return store


def _store_encrypted_token(request: Request, org_id: str, connection_id: str, token: str) -> str | None:
    secret_store = getattr(request.app.state, "secret_store", None)
    if secret_store is None:
        return None
    try:
        # Alert connections are distinct from tool connections. Bind the credential by
        # its stable name and keep the foreign-key reference on the alert connection.
        name = f"ALERT_TOKEN_{connection_id.replace('-', '_')}"
        return secret_store.put(org_id, None, "read", token, name=name).secret_id
    except Exception as exc:
        log.error("alert connection secret store write failed: %s", redact_text(str(exc), (token,)))
        raise ApiError(ErrorCode.unavailable, "The alert credential could not be stored.") from None


def _serialize_connection(request: Request, store: AlertStore, conn: AlertConnection) -> dict[str, Any]:
    public_url = request.app.state.settings.public_url.rstrip("/")
    alert_url = f"{public_url}/hooks/alerts/{conn.id}"
    channel_url = f"{public_url}/hooks/channels/{conn.id}"
    endpoint_url = channel_url if conn.kind == "channel" else alert_url
    now = request.app.state.sessions.clock()
    deliveries_24h = store.count_recent_alerts(conn.org_id, conn.id, since=now - timedelta(hours=24))
    token_created = conn.token_created_at or conn.created_at
    cloudwatch_connected = None
    cloudwatch_message = None
    if conn.kind == "cloudwatch":
        cloudwatch_connected = aws_connector_connected(getattr(request.app.state, "connection_store", None), conn.org_id)
        cloudwatch_message = None if cloudwatch_connected else CLOUDWATCH_DISABLED_MESSAGE
    return {
        "id": conn.id,
        "name": conn.name,
        "kind": conn.kind,
        "source": conn.source,
        "template": dict(conn.template),
        "endpoint_url": endpoint_url,
        "channel_endpoint_url": channel_url,
        "token_prefix": conn.token_prefix,
        "token_created_at": token_created.isoformat() if token_created else None,
        "created_at": conn.created_at.isoformat() if conn.created_at else None,
        "disabled_at": conn.disabled_at.isoformat() if conn.disabled_at else None,
        "enabled": conn.disabled_at is None,
        "auto_investigate": conn.auto_investigate,
        "min_severity": conn.min_severity,
        "deliveries_24h": deliveries_24h,
        "health_status": conn.last_health_status,
        "last_health_at": conn.last_health_at.isoformat() if conn.last_health_at else None,
        "last_health_errors": list(conn.last_health_errors),
        "poll_every_s": conn.poll_every_s,
        "poll_cursor": dict(conn.poll_cursor or {}),
        "poll_config": dict(conn.poll_config or {}),
        "cloudwatch_connected": cloudwatch_connected,
        "cloudwatch_message": cloudwatch_message,
    }


def _resolve_kind_and_source(body: CreateAlertConnectionRequest) -> tuple[str, str]:
    raw_source = (body.source or "").strip().lower()
    raw_kind = (body.kind or "").strip().lower()
    if raw_source and raw_source not in VALID_SOURCES:
        raise ApiError(ErrorCode.invalid_argument, f"Unsupported alert source: {raw_source!r}.")
    if raw_kind and raw_kind not in VALID_CONNECTION_KINDS:
        raise ApiError(ErrorCode.invalid_argument, f"Unsupported alert connection kind: {raw_kind!r}.")

    if raw_kind:
        kind = raw_kind
        source = raw_source or ("incident_channel" if kind == "channel" else (kind if kind in VALID_SOURCES else "custom"))
    elif raw_source:
        source = raw_source
        kind = _SOURCE_TO_KIND.get(raw_source, "generic")
    else:
        kind = "generic"
        source = "custom"
    return kind, source


def _validate_poll_source(request: Request, org_id: str, config: dict) -> None:
    try:
        source = str(uuid.UUID(str(config.get("connection_id") or config.get("source_connection_id") or "")))
    except ValueError:
        raise ApiError(ErrorCode.invalid_argument, "A source connection ID is required for an alert poller.") from None
    lookup = request.app.state.connection_job_operation
    if lookup is None:
        raise ApiError(ErrorCode.unavailable, "The alert polling adapter is unavailable.")
    tool = str(config.get("tool") or DEFAULT_POLL_TOOLS["poller"]).strip()
    if not isinstance(config.get("arguments", {}), dict):
        raise ApiError(ErrorCode.invalid_argument, "Poll arguments must be an object.")
    try:
        lookup(org_id, source, tool)
    except ToolServerError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from None


@router.get("")
def list_alert_connections(request: Request, user: User = Depends(require("connections.manage"))):
    """List alert and incident-channel webhook connections (never returns plaintext tokens)."""
    store = _alert_store(request)
    rows = store.list_connections(user.org_id)
    return {"items": [_serialize_connection(request, store, row) for row in rows], "next_cursor": None}


@router.get("/{connection_id}")
def get_alert_connection(connection_id: str, request: Request, user: User = Depends(require("connections.manage"))):
    """Read one alert connection's metadata and token prefix (never returns the plaintext token)."""
    store = _alert_store(request)
    conn = store.get_connection(user.org_id, connection_id)
    if conn is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    return _serialize_connection(request, store, conn)


@router.post("", status_code=201)
def create_alert_connection(
    body: CreateAlertConnectionRequest,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Create a webhook connection and return its endpoint URL and bearer token exactly once."""
    name = (body.name or "").strip()
    if not name:
        raise ApiError(ErrorCode.invalid_argument, "Enter a connection name.")
    min_severity = (body.min_severity or "warning").strip().lower()
    if min_severity not in VALID_MIN_SEVERITIES:
        raise ApiError(ErrorCode.invalid_argument, f"Invalid min_severity: {min_severity!r}.")
    kind, source = _resolve_kind_and_source(body)
    if kind == "poller":
        _validate_poll_source(request, user.org_id, body.poll_config)
    if body.poll_every_s is not None and int(body.poll_every_s) <= 0:
        raise ApiError(ErrorCode.invalid_argument, "poll_every_s must be positive.")
    poll_every_s = body.poll_every_s
    if poll_every_s is None and kind in {"poller", "cloudwatch"}:
        poll_every_s = 300

    store = _alert_store(request)
    connection_id = str(uuid.uuid4())
    plain_token = generate_ingest_token()
    prefix = ingest_token_prefix(plain_token)
    token_hash = hash_ingest_token(plain_token)
    try:
        with store.credential_transaction():
            if isinstance(store, MemoryAlertStore) and any(
                row.name == name for row in store.list_connections(user.org_id)
            ):
                raise ApiError(ErrorCode.conflict, f"An alert connection named {name!r} already exists.")
            token_ref = _store_encrypted_token(request, user.org_id, connection_id, plain_token)
            conn = store.create_connection(
                user.org_id,
                name=name,
                kind=kind,
                template=body.template,
                token_hash=token_hash,
                token_ref=token_ref,
                token_prefix=prefix,
                source=source,
                auto_investigate=body.auto_investigate,
                min_severity=min_severity,
                connection_id=connection_id,
                poll_every_s=poll_every_s,
                poll_config=body.poll_config,
            )
    except ApiError:
        raise
    except ValueError as exc:
        msg = str(exc)
        if "duplicate" in msg.lower():
            raise ApiError(ErrorCode.conflict, f"An alert connection named {name!r} already exists.") from None
        raise ApiError(ErrorCode.invalid_argument, msg) from None
    except Exception as exc:
        text = redact_text(str(exc), (plain_token,))
        if "unique" in text.lower() or "duplicate" in text.lower():
            raise ApiError(ErrorCode.conflict, f"An alert connection named {name!r} already exists.") from None
        log.error("alert connection create failed: %s", text)
        raise ApiError(ErrorCode.internal, "The alert connection could not be created.") from None

    log.info(
        "alert connection created: id=%s kind=%s source=%s prefix=%s by=%s",
        conn.id,
        conn.kind,
        conn.source,
        conn.token_prefix,
        user.id,
    )
    return {**_serialize_connection(request, store, conn), "token": plain_token}


@router.put("/{connection_id}")
def update_alert_connection(
    connection_id: str,
    body: UpdateAlertConnectionRequest,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Update an alert connection's enabled state, severity threshold, auto-investigate flag, or template."""
    store = _alert_store(request)
    if body.min_severity is not None and body.min_severity.strip().lower() not in VALID_MIN_SEVERITIES:
        raise ApiError(ErrorCode.invalid_argument, f"Invalid min_severity: {body.min_severity!r}.")
    if body.poll_every_s is not None and int(body.poll_every_s) <= 0:
        raise ApiError(ErrorCode.invalid_argument, "poll_every_s must be positive.")
    clean_name = body.name.strip() if body.name is not None else None
    if clean_name is not None and not clean_name:
        raise ApiError(ErrorCode.invalid_argument, "Enter a connection name.")
    current = store.get_connection(user.org_id, connection_id)
    if current is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    if current.kind == "poller" and (body.poll_config is not None or body.enabled is True):
        _validate_poll_source(request, user.org_id, body.poll_config if body.poll_config is not None else current.poll_config)
    try:
        updated = store.update_connection(
            user.org_id,
            connection_id,
            enabled=body.enabled,
            auto_investigate=body.auto_investigate,
            min_severity=body.min_severity.strip().lower() if body.min_severity is not None else None,
            template=body.template,
            name=clean_name,
            poll_every_s=body.poll_every_s,
            poll_config=body.poll_config,
        )
    except ValueError as exc:
        msg = str(exc)
        if "duplicate" in msg.lower():
            raise ApiError(ErrorCode.conflict, msg) from None
        raise ApiError(ErrorCode.invalid_argument, msg) from None
    if updated is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    return _serialize_connection(request, store, updated)


@router.post("/{connection_id}/rotate-token")
def rotate_alert_connection_token(
    connection_id: str,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Rotate a connection's webhook token, invalidating the old token immediately; returns the new token once."""
    store = _alert_store(request)
    plain_token = generate_ingest_token()
    prefix = ingest_token_prefix(plain_token)
    token_hash = hash_ingest_token(plain_token)
    now = request.app.state.sessions.clock()
    with store.credential_transaction():
        existing = store.get_connection(user.org_id, connection_id, lock=True)
        if existing is None:
            raise ApiError(ErrorCode.not_found, "Alert connection not found.")
        token_ref = _store_encrypted_token(request, user.org_id, existing.id, plain_token)
        if existing.token_ref and not token_ref:
            raise ApiError(ErrorCode.unavailable, "The alert credential store is unavailable.")
        updated = store.rotate_connection_token(
            user.org_id, existing.id, token_hash=token_hash,
            token_prefix=prefix, token_ref=token_ref, rotated_at=now,
        )
        if updated is None:
            raise ApiError(ErrorCode.not_found, "Alert connection not found.")

    log.info(
        "alert connection token rotated: id=%s prefix=%s by=%s",
        updated.id,
        updated.token_prefix,
        user.id,
    )
    return {**_serialize_connection(request, store, updated), "token": plain_token}


@router.post("/{connection_id}/test")
async def test_alert_connection(
    connection_id: str,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Run the connection's normalising template against a sample payload (REQ-INT-122 health check)."""
    store = _alert_store(request)
    conn = store.get_connection(user.org_id, connection_id)
    if conn is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")

    now = request.app.state.sessions.clock()
    raw_bytes = await request.body()
    if not raw_bytes or not raw_bytes.strip():
        errors = ["Invalid JSON: empty payload"]
        store.record_health(user.org_id, conn.id, status="unhealthy", errors=errors, checked_at=now)
        return {
            "ok": False,
            "status": "unhealthy",
            "errors": errors,
            "missing_fields": [],
            "alerts": [],
            "checked_at": now.isoformat(),
        }

    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors = [f"Invalid JSON: {exc}"]
        store.record_health(user.org_id, conn.id, status="unhealthy", errors=errors, checked_at=now)
        return {
            "ok": False,
            "status": "unhealthy",
            "errors": errors,
            "missing_fields": [],
            "alerts": [],
            "checked_at": now.isoformat(),
        }

    template_override: dict[str, Any] | None = None
    sample_payload: Any = parsed
    if isinstance(parsed, dict) and "payload" in parsed and set(parsed.keys()).issubset({"payload", "template"}):
        sample_payload = parsed["payload"]
        if isinstance(parsed.get("template"), dict):
            template_override = parsed["template"]
        if isinstance(sample_payload, str):
            try:
                sample_payload = json.loads(sample_payload)
            except json.JSONDecodeError as exc:
                errors = [f"Invalid JSON: {exc}"]
                store.record_health(user.org_id, conn.id, status="unhealthy", errors=errors, checked_at=now)
                return {
                    "ok": False,
                    "status": "unhealthy",
                    "errors": errors,
                    "missing_fields": [],
                    "alerts": [],
                    "checked_at": now.isoformat(),
                }

    effective_template = template_override if template_override is not None else conn.template
    try:
        alerts = render_alert_payload(sample_payload, effective_template, kind=conn.kind)
    except AlertTemplateError as exc:
        errors = [f"Missing or invalid required field: {field}" for field in exc.missing_fields]
        store.record_health(user.org_id, conn.id, status="unhealthy", errors=errors, checked_at=now)
        return {
            "ok": False,
            "status": "unhealthy",
            "errors": errors,
            "missing_fields": list(exc.missing_fields),
            "alerts": [],
            "checked_at": now.isoformat(),
        }

    if not alerts:
        errors = ["Template produced no alerts from the sample payload."]
        store.record_health(user.org_id, conn.id, status="unhealthy", errors=errors, checked_at=now)
        return {
            "ok": False,
            "status": "unhealthy",
            "errors": errors,
            "missing_fields": [],
            "alerts": [],
            "checked_at": now.isoformat(),
        }

    store.record_health(user.org_id, conn.id, status="healthy", errors=(), checked_at=now)
    return {
        "ok": True,
        "status": "healthy",
        "errors": [],
        "missing_fields": [],
        "alerts": [
            {
                "id": a.source_id,
                "source_id": a.source_id,
                "fingerprint": a.fingerprint,
                "action": a.action,
                "time": a.alert_time.isoformat(),
                "labels": a.labels,
                "annotations": a.annotations,
            }
            for a in alerts
        ],
        "checked_at": now.isoformat(),
    }
