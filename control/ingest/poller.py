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
from typing import Any, Callable, Mapping

from app.store import investigations as inv_repo

from .alerts import AlertTemplateError, NormalizedAlert, render_alert_payload, resolve_json_path
from .cloudwatch import (
    CLOUDWATCH_DISABLED_MESSAGE,
    aws_connector_connected,
    cloudwatch_transitions_from_payload,
)
from .filters import evaluate_alert_filters
from .normalize import alert_store_kwargs, parse_time_value
from .store import AlertConnection, AlertRecord, AlertStore

POLL_CONNECTION_KINDS = frozenset({"poller", "cloudwatch"})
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


def _associate_investigation(
    alert_store: AlertStore,
    investigation_store: Any,
    org_id: str,
    record: AlertRecord,
    *,
    auto_investigate: bool,
) -> AlertRecord:
    if investigation_store is None:
        return record
    if record.action == "fire" and auto_investigate:
        inv = inv_repo.create_investigation(
            investigation_store,
            org_id,
            alert_record_id=record.id,
            trigger_class="auto",
            trigger_source="alert",
            origin="api",
            name=str(record.labels.get("alertname") or record.source_id),
            started_at=record.alert_time,
        )
        return alert_store.set_investigation_id(org_id, record.id, inv["id"]) or record
    if record.action == "resolve":
        previous = alert_store.find_latest_investigation_id(org_id, record.connection_id, record.fingerprint)
        if previous:
            return alert_store.set_investigation_id(org_id, record.id, previous) or record
    return record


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
    if connection.poll_cursor:
        arguments.setdefault("cursor", dict(connection.poll_cursor))
    response = _read_connector(reader, tool, arguments)
    try:
        alerts = _render_poll_response(connection, response)
    except AlertTemplateError:
        raise

    cutoff = _cursor_cutoff(connection.poll_cursor)
    filters = alert_store.list_filters(org_id, connection.id)
    rows: list[dict[str, Any]] = []
    stored = duplicates = skipped_old = 0
    usable_alerts: list[NormalizedAlert] = []

    for item in alerts:
        if cutoff is not None and item.alert_time <= cutoff:
            skipped_old += 1
            continue
        usable_alerts.append(item)
        decision = evaluate_alert_filters(
            filters,
            connection,
            labels=item.labels,
            source_id=item.source_id,
        )
        record, created = alert_store.record_alert(
            org_id,
            connection_id=connection.id,
            investigable=decision.investigable,
            matched_filter_ids=decision.matched_ids,
            dropped=decision.level == "off" and item.action != "resolve",
            **alert_store_kwargs(item),
        )
        if created and record is not None:
            stored += 1
            record = _associate_investigation(
                alert_store,
                investigation_store,
                org_id,
                record,
                auto_investigate=decision.auto_investigate,
            )
            if callable(on_alert):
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

    saw_alert_items = bool(alerts)
    candidate = _candidate_cursor(response, usable_alerts or alerts, cursor_path)
    cursor_advanced = False
    if saw_alert_items and candidate and candidate != dict(connection.poll_cursor or {}):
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
