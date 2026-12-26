"""Generic alert webhook ingestion route, template renderer, and access-log token redactor (M05-01).

Covers:
- REQ-INT-120 / REQ-API-067: POST /hooks/alerts/{connection_id} accepts the ingest token as
  `Authorization: Bearer <token>` or `?token=<token>`, checked with `hmac.compare_digest`
  against the per-row salted SHA-256 `token_hash`, returning 401 with no body detail on mismatch.
- REQ-INT-121 / REQ-API-068: renders the source payload through the connection's JSON path
  template into normalized alerts with required `id`, `time` (ISO 8601), and `action`
  (`fire`, `warn`, `resolve`); rejects missing/invalid required fields with HTTP 422 naming them.
- Deduplicates stored alerts on `(org_id, connection_id, fingerprint, action, alert_time)`.
- Redacts `raw` payloads before storage and redacts `?token=` values in access logs.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.audit_redact import is_sensitive_header, redact_secrets
from app.store import investigations as inv_repo
from app.store import alerts as investigation_alerts

from .filters import evaluate_alert_filters
from .store import (
    VALID_ALERT_ACTIONS,
    AlertRecord,
    AlertStore,
    verify_ingest_token,
)

HOOKS_ALERTS_PREFIX = "/hooks/alerts/"
ALLOWED_ACTIONS = VALID_ALERT_ACTIONS

access_log = logging.getLogger("cinipal.control.access")

_QUERY_TOKEN_RE = re.compile(r"([?&])token=([^&\s\"']+)", re.IGNORECASE)
_BEARER_HEADER_RE = re.compile(r"(Authorization\s*:\s*Bearer\s+)([^\s\"']+)", re.IGNORECASE)
_INDEX_SEGMENT_RE = re.compile(r"^([^\[\]]+)(?:\[(\d+)\])+$")
_BRACKET_INDEX_RE = re.compile(r"\[(\d+)\]")

GRAFANA_TEMPLATE: dict[str, Any] = {
    "items_path": "alerts",
    "id": ["fingerprint", "labels.alertname"],
    "fingerprint": ["fingerprint", "labels.alertname"],
    "time": ["startsAt", "endsAt"],
    "action": "status",
    "action_map": {
        "firing": "fire",
        "resolved": "resolve",
        "warning": "warn",
        "warn": "warn",
    },
    "severity_path": "labels.severity",
    "warn_severities": ["warning", "warn"],
    "labels": "labels",
    "annotations": "annotations",
}

SENTRY_TEMPLATE: dict[str, Any] = {
    "id": [
        "data.metric_alert.id",
        "data.event.event_id",
        "data.event.issue_id",
        "data.issue.id",
        "id",
    ],
    "fingerprint": [
        "data.metric_alert.id",
        "data.event.issue_id",
        "data.issue.id",
        "data.event.event_id",
        "id",
    ],
    "time": [
        "data.metric_alert.date_detected",
        "data.metric_alert.date_started",
        "data.event.timestamp",
        "data.issue.lastSeen",
        "time",
    ],
    "action": ["action", "data.action"],
    "action_map": {
        "created": "fire",
        "triggered": "fire",
        "critical": "fire",
        "fire": "fire",
        "warning": "warn",
        "warn": "warn",
        "resolved": "resolve",
        "resolve": "resolve",
    },
    "labels": ["data.event.tags", "data.issue.labels"],
    "annotations": "annotations",
}

DEFAULT_GENERIC_TEMPLATE: dict[str, Any] = {
    "id": "id",
    "time": "time",
    "action": "action",
    "fingerprint": ["fingerprint", "id"],
    "action_map": {
        "fire": "fire",
        "firing": "fire",
        "warn": "warn",
        "warning": "warn",
        "resolve": "resolve",
        "resolved": "resolve",
    },
    "labels": "labels",
    "annotations": "annotations",
}


class AlertTemplateError(ValueError):
    """Raised when template rendering fails to produce required id, time, or action."""

    def __init__(self, missing_fields: list[str] | tuple[str, ...], detail: str | None = None) -> None:
        ordered = tuple(dict.fromkeys(missing_fields))
        self.missing_fields: tuple[str, ...] = ordered
        self.detail = detail or f"Template output missing or invalid required fields: {', '.join(ordered)}"
        super().__init__(self.detail)


@dataclass(frozen=True)
class NormalizedAlert:
    source_id: str
    fingerprint: str
    action: str
    alert_time: datetime
    labels: dict[str, Any]
    annotations: dict[str, Any]
    raw: dict[str, Any]


def redact_query_token(text: str) -> str:
    """Replace any `?token=` / `&token=` query parameter value with `token=[redacted]`."""
    cleaned = _QUERY_TOKEN_RE.sub(r"\1token=[redacted]", str(text))
    return _BEARER_HEADER_RE.sub(r"\1[redacted]", cleaned)


class RedactingAccessLogFormatter(logging.Formatter):
    """Access log formatter that redacts `token=` query parameters and bearer headers."""

    def format(self, record: logging.LogRecord) -> str:
        return redact_query_token(super().format(record))


_SENSITIVE_RAW_KEY_SUBSTRINGS = ("token", "secret", "password", "passwd", "api_key", "apikey", "credential")


def _is_sensitive_raw_key(key: str) -> bool:
    if is_sensitive_header(key):
        return True
    low = key.strip().lower()
    return any(sub in low for sub in _SENSITIVE_RAW_KEY_SUBSTRINGS)


def redact_raw_payload(value: Any) -> Any:
    """Recursively redact secrets from a raw alert payload prior to database storage."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k).replace("\x00", "")
            if _is_sensitive_raw_key(key):
                out[key] = "[redacted]"
            else:
                out[key] = redact_raw_payload(v)
        return out
    if isinstance(value, list):
        return [redact_raw_payload(item) for item in value]
    if isinstance(value, str):
        return redact_secrets(value.replace("\x00", ""))
    return value


def extract_webhook_token(request: Request) -> str | None:
    """Read the ingest token from `Authorization: Bearer <token>` or `?token=<token>`."""
    auth_header = request.headers.get("authorization")
    if auth_header:
        parts = auth_header.strip().split()
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1]:
            return parts[1]
        return None
    token = request.query_params.get("token")
    if token:
        return token
    return None


def _resolve_single_path(obj: Any, path: str) -> Any:
    """Resolve a dot-separated JSON path (with optional `$.` prefix or `[idx]` segments)."""
    if not isinstance(path, str):
        return None
    cleaned = path.strip()
    if not cleaned:
        return None
    if cleaned.startswith("$."):
        cleaned = cleaned[2:]
    elif cleaned == "$":
        return obj
    current = obj
    for segment in cleaned.split("."):
        if current is None:
            return None
        if "[" in segment and _INDEX_SEGMENT_RE.match(segment):
            key = segment.split("[", 1)[0]
            if not isinstance(current, dict) or key not in current:
                return None
            current = current[key]
            for idx_str in _BRACKET_INDEX_RE.findall(segment):
                idx = int(idx_str)
                if not isinstance(current, list) or idx < 0 or idx >= len(current):
                    return None
                current = current[idx]
            continue
        if isinstance(current, dict):
            if segment not in current:
                return None
            current = current[segment]
        elif isinstance(current, list) and segment.isdigit():
            idx = int(segment)
            if idx < 0 or idx >= len(current):
                return None
            current = current[idx]
        else:
            return None
    return current


def _resolve_path(obj: Any, path_spec: Any) -> Any:
    """Resolve a JSON path string or list of fallback paths; return the first non-empty hit."""
    if path_spec is None:
        return None
    if isinstance(path_spec, str):
        return _resolve_single_path(obj, path_spec)
    if isinstance(path_spec, (list, tuple)):
        for candidate in path_spec:
            val = _resolve_single_path(obj, candidate)
            if val is not None and val != "":
                return val
    return None


def _parse_iso_time(value: Any) -> datetime | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        # Sentry event timestamps are commonly epoch seconds; accept epoch ms defensively.
        seconds = float(value) / 1000.0 if float(value) > 10_000_000_000 else float(value)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.year <= 1:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_time(obj: Any, path_spec: Any) -> datetime | None:
    if isinstance(path_spec, (list, tuple)):
        for candidate in path_spec:
            parsed = _parse_iso_time(_resolve_single_path(obj, candidate))
            if parsed is not None:
                return parsed
        return None
    return _parse_iso_time(_resolve_single_path(obj, path_spec))


def _matches_warn_rule(item: dict[str, Any], rule: dict[str, Any]) -> bool:
    path = rule.get("path")
    if not path:
        return False
    val = _resolve_path(item, path)
    if val is None:
        return False
    norm = str(val).strip().lower()
    if "equals" in rule:
        return norm == str(rule["equals"]).strip().lower()
    if "in" in rule and isinstance(rule["in"], (list, tuple, set)):
        allowed = {str(x).strip().lower() for x in rule["in"]}
        return norm in allowed
    return False


def _resolve_action(item: dict[str, Any], tpl: dict[str, Any]) -> str | None:
    raw_action = _resolve_path(item, tpl.get("action"))
    mapped: str | None = None
    if isinstance(raw_action, str) and raw_action.strip():
        key = raw_action.strip().lower()
        action_map = tpl.get("action_map")
        if isinstance(action_map, dict):
            lowered_map = {str(k).strip().lower(): str(v).strip().lower() for k, v in action_map.items()}
            mapped = lowered_map.get(key, key)
        else:
            mapped = key

    if mapped == "fire":
        severity_path = tpl.get("severity_path")
        warn_severities = tpl.get("warn_severities")
        if severity_path and isinstance(warn_severities, (list, tuple, set)):
            sev = _resolve_path(item, severity_path)
            if sev is not None and str(sev).strip().lower() in {str(s).strip().lower() for s in warn_severities}:
                mapped = "warn"
        warn_if = tpl.get("warn_if")
        if isinstance(warn_if, dict):
            warn_rules = [warn_if]
        elif isinstance(warn_if, list):
            warn_rules = [r for r in warn_if if isinstance(r, dict)]
        else:
            warn_rules = []
        if any(_matches_warn_rule(item, rule) for rule in warn_rules):
            mapped = "warn"

    if mapped in ALLOWED_ACTIONS:
        return mapped
    return None


def _effective_template(template: dict[str, Any] | None, kind: str) -> dict[str, Any]:
    if template:
        return template
    if kind == "grafana":
        return GRAFANA_TEMPLATE
    if kind == "sentry":
        return SENTRY_TEMPLATE
    return DEFAULT_GENERIC_TEMPLATE


def resolve_json_path(obj: Any, path_spec: Any) -> Any:
    """Public JSON-path resolver used by pull connectors for cursor extraction."""
    return _resolve_path(obj, path_spec)


def render_alert_payload(
    payload: Any,
    template: dict[str, Any] | None,
    *,
    kind: str = "generic",
) -> list[NormalizedAlert]:
    """Render an incoming webhook payload into normalized alerts using `template`.

    Raises `AlertTemplateError` (naming missing/invalid fields) if any alert lacks
    `id`, `time` (ISO 8601), or `action` in `{"fire", "warn", "resolve"}`.
    """
    tpl = _effective_template(template, kind)
    items_path = tpl.get("items_path")
    if items_path:
        extracted = _resolve_path(payload, items_path)
        if isinstance(extracted, list):
            items = extracted
        elif isinstance(payload, dict):
            items = [payload]
        else:
            raise AlertTemplateError(["id", "time", "action"])
    elif isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = [payload]
    else:
        raise AlertTemplateError(["id", "time", "action"])

    normalized: list[NormalizedAlert] = []
    for item in items:
        if not isinstance(item, dict):
            raise AlertTemplateError(["id", "time", "action"])
        missing: list[str] = []

        raw_id = _resolve_path(item, tpl.get("id"))
        if isinstance(raw_id, (str, int, float)) and not isinstance(raw_id, bool) and str(raw_id).strip():
            source_id = str(raw_id).strip()
        else:
            source_id = ""
            missing.append("id")

        alert_time = _resolve_time(item, tpl.get("time"))
        if alert_time is None:
            missing.append("time")

        action = _resolve_action(item, tpl)
        if action is None:
            missing.append("action")

        if missing:
            raise AlertTemplateError(missing)

        raw_fp = _resolve_path(item, tpl.get("fingerprint")) if tpl.get("fingerprint") else None
        if isinstance(raw_fp, (str, int, float)) and not isinstance(raw_fp, bool) and str(raw_fp).strip():
            fingerprint = str(raw_fp).strip()
        else:
            fingerprint = source_id

        raw_labels = _resolve_path(item, tpl.get("labels")) if tpl.get("labels") else None
        labels = dict(raw_labels) if isinstance(raw_labels, dict) else {}

        raw_annotations = _resolve_path(item, tpl.get("annotations")) if tpl.get("annotations") else None
        annotations = dict(raw_annotations) if isinstance(raw_annotations, dict) else {}

        normalized.append(
            NormalizedAlert(
                source_id=source_id,
                fingerprint=fingerprint,
                action=action,  # type: ignore[arg-type]
                alert_time=alert_time,  # type: ignore[arg-type]
                labels=labels,
                annotations=annotations,
                raw=redact_raw_payload(item),
            )
        )
    return normalized


def _log_access(request: Request, status_code: int) -> None:
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    access_log.info("%s %s -> %d", request.method, redact_query_token(target), status_code)


def _associate_investigation(
    request: Request,
    alert_store: AlertStore,
    org_id: str,
    record: AlertRecord,
    *,
    auto_investigate: bool = True,
) -> AlertRecord:
    """Associate an auto-investigated alert with its M01 investigation ID before job submission."""
    inv_store = getattr(request.app.state, "investigation_store", None)
    if inv_store is None:
        auth_store = getattr(request.app.state, "store", None)
        inv_store = getattr(auth_store, "db", None)
    if inv_store is None:
        return record

    if record.action == "fire" and auto_investigate:
        # Keep the original callback behavior for isolated test/embedded stores.
        if not inv_store.is_memory or hasattr(inv_store.db, "alert_links"):
            reused = investigation_alerts.duplicate_answer(inv_store, org_id, record)
            if reused:
                investigation_alerts.link_answer(inv_store, org_id, record.id, reused, "duplicate")
                return record
        alert_name = str(record.labels.get("alertname") or record.source_id)
        inv = inv_repo.create_investigation(
            inv_store,
            org_id,
            alert_record_id=record.id,
            trigger_class="auto",
            trigger_source="alert",
            origin="api",
            name=alert_name,
            started_at=record.alert_time,
        )
        updated = alert_store.set_investigation_id(org_id, record.id, inv["id"])
        return updated or record

    if record.action == "resolve":
        prev_inv_id = alert_store.find_latest_investigation_id(org_id, record.connection_id, record.fingerprint)
        if prev_inv_id:
            updated = alert_store.set_investigation_id(org_id, record.id, prev_inv_id)
            return updated or record

    return record


router = APIRouter()


@router.post("/hooks/alerts/{connection_id}")
async def ingest_alert_webhook(connection_id: str, request: Request) -> Response:
    status_code = 500
    try:
        alert_store: AlertStore | None = getattr(request.app.state, "alert_store", None)
        org_id: str = request.app.state.org_id
        token = extract_webhook_token(request)
        if alert_store is None or not token:
            status_code = 401
            return Response(status_code=401)

        conn = alert_store.get_connection(org_id, connection_id)
        if conn is None or conn.disabled_at is not None or not verify_ingest_token(token, conn.token_hash):
            status_code = 401
            return Response(status_code=401)

        try:
            payload = await request.json()
        except Exception:
            status_code = 422
            return JSONResponse(
                status_code=422,
                content={
                    "error": {
                        "code": "invalid_argument",
                        "message": "Invalid JSON payload; missing required fields: id, time, action",
                    },
                    "missing_fields": ["id", "time", "action"],
                },
            )

        try:
            alerts = render_alert_payload(payload, conn.template, kind=conn.kind)
        except AlertTemplateError as exc:
            status_code = 422
            return JSONResponse(
                status_code=422,
                content={
                    "error": {
                        "code": "invalid_argument",
                        "message": exc.detail,
                    },
                    "missing_fields": list(exc.missing_fields),
                },
            )

        on_alert = getattr(request.app.state, "on_alert_ingested", None)
        stored_count = 0
        duplicate_count = 0
        results: list[dict[str, Any]] = []

        filters = alert_store.list_filters(org_id, conn.id)
        for item in alerts:
            decision = evaluate_alert_filters(
                filters,
                conn,
                labels=item.labels,
                source_id=item.source_id,
            )
            record, created = alert_store.record_alert(
                org_id,
                connection_id=conn.id,
                source_id=item.source_id,
                fingerprint=item.fingerprint,
                action=item.action,
                alert_time=item.alert_time,
                labels=item.labels,
                annotations=item.annotations,
                raw=item.raw,
                investigable=decision.investigable,
                matched_filter_ids=decision.matched_ids,
                dropped=decision.level == "off" and item.action != "resolve",
            )
            reused_answer = None
            if created and record is not None:
                stored_count += 1
                record = _associate_investigation(
                    request,
                    alert_store,
                    org_id,
                    record,
                    auto_investigate=decision.auto_investigate,
                )
                if decision.auto_investigate and record.action == "fire" and record.investigation_id is None:
                    inv_store = getattr(getattr(request.app.state, "store", None), "db", None)
                    if inv_store is not None:
                        reused_answer = investigation_alerts.duplicate_answer(inv_store, org_id, record)
                if callable(on_alert) and not reused_answer:
                    on_alert(record)
            else:
                duplicate_count += 1

            results.append(
                {
                    "id": record.id if record is not None else None,
                    "source_id": item.source_id,
                    "fingerprint": item.fingerprint,
                    "action": item.action,
                    "alert_time": item.alert_time.isoformat(),
                    "investigation_id": record.investigation_id if record is not None else None,
                    "investigable": record.investigable if record is not None else decision.investigable,
                    "auto_investigate": decision.auto_investigate,
                    "filter_matched": decision.matched,
                    "filter_id": decision.filter.id if decision.filter is not None else None,
                    "filter_level": decision.level,
                    "filter_mode": decision.mode,
                    "dropped": record.dropped if record is not None else False,
                    "slack_channel_pattern": decision.slack_channel_pattern,
                    "duplicate": not created or bool(reused_answer),
                    "duplicate_of": reused_answer,
                }
            )

        status_code = 200
        return JSONResponse(
            status_code=200,
            content={
                "ok": True,
                "connection_id": conn.id,
                "received": len(alerts),
                "stored": stored_count,
                "duplicates": duplicate_count,
                "alerts": results,
            },
        )
    finally:
        _log_access(request, status_code)
