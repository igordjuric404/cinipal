"""Durable pulled-alert ingestion logic (M05-05).

A pull connection never exposes an inbound webhook. The worker passes a connector object
whose declared `tools()` include the configured read tool; this module performs one poll,
normalizes the response into the same Alert rows as webhook ingestion, evaluates the same
alert filters, and advances `alert_connections.poll_cursor` exactly once per successful
non-empty poll. Rows are idempotent through the M05-01 dedupe key, so a retried poll does
not duplicate alerts even if it dies after writing rows but before advancing the cursor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Callable, Mapping

from .alerts import AlertTemplateError, NormalizedAlert, record_and_schedule, render_alert_payload, resolve_json_path
from .cloudwatch import (
    CLOUDWATCH_DISABLED_MESSAGE,
    aws_connector_connected,
    cloudwatch_transitions_from_payload,
)
from .filters import evaluate_alert_filters
from .normalize import parse_time_value
from .store import AlertConnection, AlertRecord, AlertStore

POLL_CONNECTION_KINDS = frozenset({"poller", "cloudwatch"})
TIMESTAMP_OVERLAP = timedelta(minutes=10)
DEFAULT_POLL_TOOLS = {
    "poller": "alerts_list",
    "cloudwatch": "cloudwatch_describe_alarms",
}


@dataclass(frozen=True)
class PollOutcome:
    connection_id: str
    status: str
    received: int = 0
    stored: int = 0
    duplicates: int = 0
    skipped_old: int = 0
    cursor_advanced: bool = False
    poll_every_s: int | None = None
    message: str = ""
    alerts: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "status": self.status,
            "received": self.received,
            "stored": self.stored,
            "duplicates": self.duplicates,
            "skipped_old": self.skipped_old,
            "cursor_advanced": self.cursor_advanced,
            "poll_every_s": self.poll_every_s,
            "message": self.message,
            "alerts": list(self.alerts),
        }


def _tool_name(declared: Any) -> str:
    if isinstance(declared, Mapping):
        return str(declared.get("name") or "")
    return str(getattr(declared, "name", "") or "")


def _tool_is_read(declared: Any) -> bool:
    if isinstance(declared, Mapping):
        if "read_only" in declared:
            return bool(declared.get("read_only"))
        return str(declared.get("kind") or "read").lower() == "read"
    if hasattr(declared, "read_only"):
        return bool(getattr(declared, "read_only"))
    kind = getattr(declared, "kind", "read")
    return str(getattr(kind, "value", kind)).lower() == "read"


def validate_read_tool(reader: Any, tool: str) -> None:
    """Require the configured operation to be a declared read tool when tools() is available."""
    tools_fn = getattr(reader, "tools", None)
    if not callable(tools_fn):
        return
    declared_tools = list(tools_fn() or [])
    if not declared_tools:
        return
    matches = [item for item in declared_tools if _tool_name(item) == tool]
    if not matches:
        raise ValueError(f"tool {tool!r} is not declared by the connection's read-only connector")
    if not any(_tool_is_read(item) for item in matches):
        raise ValueError(f"tool {tool!r} is not a read tool")


def _read_connector(reader: Any, tool: str, arguments: Mapping[str, Any]) -> Mapping[str, Any]:
    validate_read_tool(reader, tool)
    read = getattr(reader, "read", None)
    if callable(read):
        result = read(tool, dict(arguments))
    elif callable(reader):
        result = reader(tool, dict(arguments))
    else:
        raise TypeError("poller reader must be callable or expose read(tool, arguments)")
    if isinstance(result, list):
        return {"alerts": result}
    if not isinstance(result, Mapping):
        raise ValueError("poll read tool must return a JSON object or array")
    return result


def poll_tool_config(connection: AlertConnection) -> tuple[str, dict[str, Any], str | None]:
    cfg = dict(connection.poll_config or {})
    tool = str(cfg.get("tool") or DEFAULT_POLL_TOOLS.get(connection.kind, "alerts_list")).strip()
    if not tool:
        raise ValueError("poll_config.tool must be non-empty")
    raw_args = cfg.get("arguments") or {}
    if not isinstance(raw_args, Mapping):
        raise ValueError("poll_config.arguments must be an object")
    cursor_path = cfg.get("cursor_path")
    return tool, dict(raw_args), str(cursor_path) if cursor_path else None


def _cursor_cutoff(cursor: Mapping[str, Any] | None) -> Any:
    if not isinstance(cursor, Mapping):
        return None
    for key in ("time", "alert_time", "since", "updated_at"):
        parsed = parse_time_value(cursor.get(key))
        if parsed is not None:
            return parsed
    return parse_time_value(cursor.get("value"))


def _explicit_cursor(response: Mapping[str, Any], cursor_path: str | None) -> Any:
    if cursor_path:
        return resolve_json_path(response, cursor_path)
    for key in ("next_cursor", "cursor", "nextToken", "NextToken"):
        value = response.get(key)
        if value not in (None, ""):
            return value
    return None


def _candidate_cursor(
    response: Mapping[str, Any],
    alerts: list[NormalizedAlert],
    cursor_path: str | None,
) -> dict[str, Any]:
    explicit = _explicit_cursor(response, cursor_path)
    if explicit is not None:
        parsed = parse_time_value(explicit)
        if parsed is not None:
            return {"time": parsed.isoformat(), "value": explicit}
        return {"value": explicit}
    if alerts:
        newest = max(alert.alert_time for alert in alerts)
        return {"time": newest.isoformat()}
    return {}


def _render_poll_response(connection: AlertConnection, response: Mapping[str, Any]) -> list[NormalizedAlert]:
    if connection.kind == "cloudwatch":
        return cloudwatch_transitions_from_payload(response)
    template = dict(connection.template or {})
    if not template.get("items_path") and isinstance(response.get("alerts"), list):
        template["items_path"] = "alerts"
    return render_alert_payload(response, template, kind="generic" if connection.kind == "poller" else connection.kind)


def poll_connection(
    alert_store: AlertStore,
    org_id: str,
    connection: AlertConnection,
    reader: Any,
    *,
    connection_store: Any = None,
    investigation_store: Any = None,
    on_alert: Callable[[AlertRecord], None] | None = None,
) -> PollOutcome:
    """Run one pull poll for `connection` and write normalized alerts idempotently."""
    if connection.kind not in POLL_CONNECTION_KINDS:
        raise ValueError(f"connection kind {connection.kind!r} is not pollable")
    if connection.disabled_at is not None:
        return PollOutcome(
            connection_id=connection.id,
            status="disabled",
            poll_every_s=connection.poll_every_s,
            message="alert connection is disabled",
        )

    if connection.kind == "cloudwatch" and not aws_connector_connected(connection_store, org_id):
        alert_store.record_health(org_id, connection.id, status="unhealthy", errors=[CLOUDWATCH_DISABLED_MESSAGE])
        return PollOutcome(
            connection_id=connection.id,
            status="disabled",
            poll_every_s=connection.poll_every_s,
            message=CLOUDWATCH_DISABLED_MESSAGE,
        )

    tool, arguments, cursor_path = poll_tool_config(connection)
    previous = dict(connection.poll_cursor or {})
    # Provider continuation tokens are opaque, even when their value resembles a timestamp.
    cutoff = _cursor_cutoff(previous) if "value" not in previous else None
    if connection.poll_cursor:
        cursor = {**previous, "time": (cutoff - TIMESTAMP_OVERLAP).isoformat()} if cutoff else previous
        arguments.setdefault("cursor", cursor)
    response = _read_connector(reader, tool, arguments)
    try:
        alerts = _render_poll_response(connection, response)
    except AlertTemplateError:
        raise

    filters = alert_store.list_filters(org_id, connection.id)
    rows: list[dict[str, Any]] = []
    stored = duplicates = skipped_old = 0
    usable_alerts: list[NormalizedAlert] = []

    for item in alerts:
        if cutoff is not None and item.alert_time < cutoff - TIMESTAMP_OVERLAP:
            skipped_old += 1
            continue
        usable_alerts.append(item)
        decision = evaluate_alert_filters(
            filters,
            connection,
            labels=item.labels,
            source_id=item.source_id,
        )
        record, created, reused = record_and_schedule(
            alert_store, investigation_store, org_id, connection, item, decision,
        )
        if created and record is not None:
            stored += 1
            if callable(on_alert) and not reused:
                on_alert(record)
        else:
            duplicates += 1
        rows.append(
            {
                "id": record.id if record is not None else None,
                "source_id": item.source_id,
                "fingerprint": item.fingerprint,
                "action": item.action,
                "alert_time": item.alert_time.isoformat(),
                "duplicate": not created,
                "investigable": record.investigable if record is not None else decision.investigable,
                "auto_investigate": decision.auto_investigate,
                "filter_matched": decision.matched,
                "filter_id": decision.filter.id if decision.filter is not None else None,
                "dropped": record.dropped if record is not None else False,
            }
        )

    candidate = _candidate_cursor(response, usable_alerts or alerts, cursor_path)
    if cutoff and "value" not in candidate and (_cursor_cutoff(candidate) or cutoff) <= cutoff:
        candidate = previous
    cursor_advanced = False
    if candidate and candidate != previous:
        alert_store.update_poll_cursor(org_id, connection.id, candidate)
        cursor_advanced = True

    alert_store.record_health(org_id, connection.id, status="healthy", errors=[])
    return PollOutcome(
        connection_id=connection.id,
        status="ok",
        received=len(alerts),
        stored=stored,
        duplicates=duplicates,
        skipped_old=skipped_old,
        cursor_advanced=cursor_advanced,
        poll_every_s=connection.poll_every_s,
        alerts=tuple(rows),
    )
