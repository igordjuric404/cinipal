"""Incident channel auto-join webhook route (M05-02, REQ-INT-126 / REQ-INT-127 error path).

Accepts `POST /hooks/channels/{connection_id}` with `Authorization: Bearer <token>` and JSON body
`{"channelId": "...", "channelType": "public|private"}`, joins the Slack channel via the Slack
adapter, and records a `channel_seen` event. Returns 409 naming `channels:join` when Slack reports
the missing scope, and 401 with an empty body on missing or invalid bearer tokens.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from api.errors import ErrorCode, error_response
from app import audit as audit_model
from app.store import events as events_repo

from .alerts import WebhookLimitExceeded, _log_access, read_webhook_payload
from .store import AlertStore, verify_ingest_token

HOOKS_CHANNELS_PREFIX = "/hooks/channels/"
VALID_CHANNEL_TYPES = frozenset({"public", "private"})
REQUIRED_SLACK_SCOPE = "channels:join"

log = logging.getLogger("cinipal.control.channels")


def _extract_bearer_only(request: Request) -> str | None:
    auth_header = request.headers.get("authorization")
    if not auth_header:
        return None
    parts = auth_header.strip().split()
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1]:
        return parts[1]
    return None


class ConnectorChannelClient:
    """Request a policy-checked join from the service that owns the Slack identity."""

    def __init__(self, service_key: str, base_url: str) -> None:
        self._service_key = service_key
        self._base_url = base_url.rstrip("/")

    def conversations_join(self, *, channel: str) -> dict[str, Any]:
        response = httpx.post(
            f"{self._base_url}/internal/slack/channel-join",
            json={"channel": channel}, headers={"Authorization": f"Bearer {self._service_key}"},
            timeout=15, follow_redirects=False, trust_env=False,
        )
        response.raise_for_status()
        return response.json()


def _resolve_slack_client(request: Request) -> Any | None:
    client = getattr(request.app.state, "slack_client", None)
    if client is not None:
        return client
    service_key = request.app.state.settings.connector_service_key
    if service_key:
        return ConnectorChannelClient(service_key, os.environ.get("CINIPAL_CONNECTOR_URL") or "http://connector:8070")
    return None


def _extract_slack_error(obj: Any) -> tuple[str, str]:
    """Return `(error_code, needed_scope)` from a Slack response dict or SDK exception."""
    payload = None
    if isinstance(obj, dict):
        payload = obj
    elif hasattr(obj, "response"):
        resp = obj.response
        if isinstance(resp, dict):
            payload = resp
        elif hasattr(resp, "data") and isinstance(resp.data, dict):
            payload = resp.data
    if isinstance(payload, dict):
        err = str(payload.get("error") or "").strip().lower()
        needed = str(payload.get("needed") or "").strip().lower()
        return err, needed
    text = str(obj).lower()
    err = "missing_scope" if "missing_scope" in text else ""
    needed = REQUIRED_SLACK_SCOPE if REQUIRED_SLACK_SCOPE in text else ""
    return err, needed


def _is_missing_join_scope(err: str, needed: str) -> bool:
    if err != "missing_scope":
        return False
    if not needed:
        return True
    scopes = {s.strip() for s in needed.split(",") if s.strip()}
    return REQUIRED_SLACK_SCOPE in scopes


def _record_channel_seen(
    request: Request,
    *,
    org_id: str,
    connection_id: str,
    channel_id: str,
    channel_type: str,
) -> dict[str, Any] | None:
    event_store = getattr(request.app.state, "event_store", None)
    if event_store is None:
        auth_store = getattr(request.app.state, "store", None)
        event_store = getattr(auth_store, "db", None)
    if event_store is None:
        return None
    now = request.app.state.sessions.clock()
    data = {
        "channel_id": channel_id,
        "channel_type": channel_type,
        "connection_id": connection_id,
        "source": "auto_join_webhook",
    }
    audit_row = audit_model.AuditEvent(
        org_id=org_id,
        time=now,
        category="system",
        activity_type="channel_seen",
        actor_type="system",
        actor_id=connection_id,
        actor_surface="api",
        outcome="applied",
        payload={"type": "channel_seen", **data},
    ).to_row()
    return events_repo.append_event(
        event_store,
        org_id,
        incident_id=channel_id,
        type_="channel_seen",
        data=data,
        ts=now,
        audit_row=audit_row,
    )


router = APIRouter()


@router.post("/hooks/channels/{connection_id}")
async def auto_join_channel_webhook(connection_id: str, request: Request) -> Response:
    status_code = 500
    try:
        alert_store: AlertStore | None = getattr(request.app.state, "alert_store", None)
        org_id: str = request.app.state.org_id
        token = _extract_bearer_only(request)
        if alert_store is None or not token:
            status_code = 401
            return Response(status_code=401)

        conn = await run_in_threadpool(alert_store.get_connection, org_id, connection_id)
        if (conn is None or conn.kind != "channel" or conn.disabled_at is not None
                or not verify_ingest_token(token, conn.token_hash)):
            status_code = 401
            return Response(status_code=401)

        try:
            body = await read_webhook_payload(request, limit=8192)
        except WebhookLimitExceeded:
            status_code = 413
            return error_response(413, ErrorCode.invalid_argument, "Webhook payload exceeds the allowed size.")
        except (ValueError, UnicodeError):
            status_code = 400
            return error_response(400, ErrorCode.invalid_argument, "Invalid JSON body.")

        if not isinstance(body, dict):
            status_code = 400
            return error_response(400, ErrorCode.invalid_argument, "JSON body must be an object.")

        channel_id = str(body.get("channelId") or "").strip()
        if not channel_id:
            status_code = 400
            return error_response(400, ErrorCode.invalid_argument, "channelId is required.")

        raw_type = body.get("channelType", "public")
        channel_type = str(raw_type).strip().lower() if raw_type is not None else "public"
        if channel_type not in VALID_CHANNEL_TYPES:
            status_code = 400
            return error_response(
                400,
                ErrorCode.invalid_argument,
                "channelType must be 'public' or 'private'.",
            )

        slack_client = _resolve_slack_client(request)
        if slack_client is None:
            status_code = 503
            return error_response(503, ErrorCode.unavailable, "Slack integration is not configured.")

        try:
            result = await run_in_threadpool(slack_client.conversations_join, channel=channel_id)
        except Exception as exc:
            err, needed = _extract_slack_error(exc)
            if _is_missing_join_scope(err, needed):
                status_code = 409
                return JSONResponse(
                    status_code=409,
                    content={
                        "error": {
                            "code": ErrorCode.conflict.value,
                            "message": (
                                f"Slack app lacks the required '{REQUIRED_SLACK_SCOPE}' scope "
                                "to join this channel."
                            ),
                        },
                        "missing_scope": REQUIRED_SLACK_SCOPE,
                    },
                )
            log.warning(
                "auto-join failed for connection=%s channel=%s error=%s",
                conn.id,
                channel_id,
                err or type(exc).__name__,
            )
            status_code = 502
            return error_response(502, ErrorCode.unavailable, "Slack channel join failed.")

        if isinstance(result, dict) and result.get("ok") is False:
            err, needed = _extract_slack_error(result)
            if err == "already_in_channel":
                pass
            elif _is_missing_join_scope(err, needed):
                status_code = 409
                return JSONResponse(
                    status_code=409,
                    content={
                        "error": {
                            "code": ErrorCode.conflict.value,
                            "message": (
                                f"Slack app lacks the required '{REQUIRED_SLACK_SCOPE}' scope "
                                "to join this channel."
                            ),
                        },
                        "missing_scope": REQUIRED_SLACK_SCOPE,
                    },
                )
            else:
                log.warning(
                    "auto-join refused by Slack for connection=%s channel=%s error=%s",
                    conn.id,
                    channel_id,
                    err or "unknown",
                )
                status_code = 422
                return error_response(
                    422,
                    ErrorCode.invalid_argument,
                    f"Slack refused to join channel ({err or 'unknown_error'}).",
                )

        ev = await run_in_threadpool(
            _record_channel_seen,
            request,
            org_id=org_id,
            connection_id=conn.id,
            channel_id=channel_id,
            channel_type=channel_type,
        )
        status_code = 200
        return JSONResponse(
            status_code=200,
            content={
                "ok": True,
                "connection_id": conn.id,
                "channel_id": channel_id,
                "channel_type": channel_type,
                "joined": True,
                "event_id": ev["id"] if ev is not None else None,
            },
        )
    finally:
        _log_access(request, status_code)
