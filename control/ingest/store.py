"""Storage and salted SHA-256 token hashing for alert connections and normalized alerts (M05-01)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Protocol

from psycopg.types.json import Jsonb

from app.alert_privacy import redact_raw_payload
from app.audit import AuditEvent
from app.store import audit
from common.alert_filters import (
    DEFAULT_FILTER_MODE,
    FILTER_LEVELS,
    FILTER_MODES,
    HANDLE_PAGES_MODE,
)

VALID_CONNECTION_KINDS = frozenset({"generic", "sentry", "grafana", "cloudwatch", "poller", "channel"})
VALID_ALERT_ACTIONS = frozenset({"fire", "warn", "resolve"})
VALID_MIN_SEVERITIES = frozenset({"critical", "warning", "info"})
VALID_HEALTH_STATUSES = frozenset({"healthy", "unhealthy"})
TOKEN_PREFIX_LENGTH = 8
_TOKEN_HASH_SCHEME = "sha256"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _valid_uuid(value: str) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def generate_ingest_token() -> str:
    """Return a fresh high-entropy ingest token (32 random bytes, base64url; shown once at creation)."""
    return secrets.token_urlsafe(32)


def ingest_token_prefix(token: str) -> str:
    """Return the non-secret display prefix of an ingest token."""
    return token[:TOKEN_PREFIX_LENGTH]


def hash_ingest_token(token: str, *, salt: str | None = None) -> str:
    """Hash an ingest token with SHA-256 and a per-row random salt."""
    if not token:
        raise ValueError("ingest token must be non-empty")
    salt_hex = salt if salt is not None else secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt_hex}:{token}".encode("utf-8")).hexdigest()
    return f"{_TOKEN_HASH_SCHEME}${salt_hex}${digest}"


def verify_ingest_token(token: str | None, stored_hash: str | None) -> bool:
    """Constant-time check of a plaintext ingest token against its salted SHA-256 hash."""
    if not token or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3 or parts[0] != _TOKEN_HASH_SCHEME or not parts[1] or not parts[2]:
        return False
    _, salt_hex, expected_digest = parts
    candidate = hashlib.sha256(f"{salt_hex}:{token}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(candidate.encode("ascii"), expected_digest.encode("ascii"))


@dataclass(frozen=True)
class AlertConnection:
    id: str
    org_id: str
    name: str
    kind: str
    template: dict[str, Any]
    token_hash: str
    token_ref: str | None = None
    created_at: datetime | None = None
    disabled_at: datetime | None = None
    token_prefix: str = ""
    token_created_at: datetime | None = None
    source: str = "custom"
    auto_investigate: bool = True
    min_severity: str = "warning"
    last_health_status: str | None = None
    last_health_at: datetime | None = None
    last_health_errors: tuple[str, ...] = ()
    poll_every_s: int | None = None
    poll_cursor: dict[str, Any] | None = None
    poll_config: dict[str, Any] | None = None


@dataclass(frozen=True)
class AlertRecord:
    id: str
    org_id: str
    connection_id: str
    source_id: str
    fingerprint: str
    action: str
    alert_time: datetime
    labels: dict[str, Any]
    annotations: dict[str, Any]
    raw: dict[str, Any]
    investigation_id: str | None = None
    investigable: bool = False
    created_at: datetime | None = None
    dropped: bool = False


@dataclass(frozen=True)
class AlertFilter:
    id: str
    org_id: str
    connection_id: str
    position: int
    match: dict[str, Any]
    auto_investigate: bool
    slack_channel_pattern: str
    created_at: datetime | None = None
    level: str = "investigate"
    pending_level: str | None = None
    name: str = "Alert filter"
    conditions: dict[str, Any] | None = None
    created_by: str | None = None
    updated_at: datetime | None = None
    mode: str = DEFAULT_FILTER_MODE


class AlertStore(Protocol):
    def credential_transaction(self): ...

    def create_connection(
        self,
        org_id: str,
        *,
        name: str,
        kind: str = "generic",
        template: dict[str, Any] | None = None,
        token_hash: str,
        token_ref: str | None = None,
        token_prefix: str = "",
        source: str = "custom",
        auto_investigate: bool = True,
        min_severity: str = "warning",
        connection_id: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection: ...

    def get_connection(self, org_id: str, connection_id: str, *, lock: bool = False) -> AlertConnection | None: ...

    def list_connections(self, org_id: str) -> list[AlertConnection]: ...

    def rotate_connection_token(
        self,
        org_id: str,
        connection_id: str,
        *,
        token_hash: str,
        token_prefix: str,
        token_ref: str | None = None,
        rotated_at: datetime | None = None,
    ) -> AlertConnection | None: ...

    def update_connection(
        self,
        org_id: str,
        connection_id: str,
        *,
        enabled: bool | None = None,
        auto_investigate: bool | None = None,
        min_severity: str | None = None,
        template: dict[str, Any] | None = None,
        name: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection | None: ...

    def update_poll_cursor(
        self,
        org_id: str,
        connection_id: str,
        cursor: dict[str, Any],
    ) -> AlertConnection | None: ...

    def record_health(
        self,
        org_id: str,
        connection_id: str,
        *,
        status: str,
        errors: list[str] | tuple[str, ...] = (),
        checked_at: datetime | None = None,
    ) -> AlertConnection | None: ...

    def disable_connection(
        self,
        org_id: str,
        connection_id: str,
        disabled_at: datetime | None = None,
    ) -> AlertConnection | None: ...

    def enable_connection(
        self,
        org_id: str,
        connection_id: str,
    ) -> AlertConnection | None: ...

    def count_recent_alerts(
        self,
        org_id: str,
        connection_id: str,
        *,
        since: datetime,
    ) -> int: ...

    def create_filter(
        self,
        org_id: str,
        *,
        connection_id: str,
        position: int = 1000,
        match: dict[str, Any] | None = None,
        auto_investigate: bool = True,
        slack_channel_pattern: str = "inc-*",
        filter_id: str | None = None,
        level: str | None = None,
        name: str = "Alert filter",
        conditions: dict[str, Any] | None = None,
        created_by: str | None = None,
        audit_store=None,
        mode: str | None = None,
    ) -> AlertFilter: ...

    def list_filters(self, org_id: str, connection_id: str) -> list[AlertFilter]: ...

    def get_filter(self, org_id: str, filter_id: str) -> AlertFilter | None: ...

    def count_filter_matches(
        self, org_id: str, connection_id: str, *, since: datetime, until: datetime,
    ) -> dict[str, int]: ...

    def change_filter(
        self, org_id: str, filter_id: str, *, actor_id: str, audit_store,
        updates: dict[str, Any] | None = None, delete: bool = False,
        apply_revision: datetime | None = None,
    ) -> AlertFilter | None: ...

    def find_alert(self, org_id: str, reference: str) -> AlertRecord | None: ...

    def record_alert(
        self,
        org_id: str,
        *,
        connection_id: str,
        source_id: str,
        fingerprint: str,
        action: str,
        alert_time: datetime,
        labels: dict[str, Any],
        annotations: dict[str, Any],
        raw: dict[str, Any],
        investigation_id: str | None = None,
        investigable: bool = False,
        alert_id: str | None = None,
        matched_filter_ids: tuple[str, ...] = (),
        dropped: bool = False,
    ) -> tuple[AlertRecord | None, bool]: ...

    def set_investigation_id(
        self,
        org_id: str,
        alert_id: str,
        investigation_id: str,
    ) -> AlertRecord | None: ...

    def find_latest_investigation_id(
        self,
        org_id: str,
        connection_id: str,
        fingerprint: str,
    ) -> str | None: ...

    def list_alerts(
        self,
        org_id: str,
        *,
        connection_id: str | None = None,
        limit: int = 100,
    ) -> list[AlertRecord]: ...


def _row_to_connection(row: dict[str, Any]) -> AlertConnection:
    raw_errors = row.get("last_health_errors") or []
    errors = tuple(str(e) for e in raw_errors) if isinstance(raw_errors, (list, tuple)) else ()
    return AlertConnection(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        name=row["name"],
        kind=row["kind"],
        template=dict(row.get("template") or {}),
        token_hash=row["token_hash"],
        token_ref=str(row["token_ref"]) if row.get("token_ref") is not None else None,
        created_at=row.get("created_at"),
        disabled_at=row.get("disabled_at"),
        token_prefix=str(row.get("token_prefix") or ""),
        token_created_at=row.get("token_created_at") or row.get("created_at"),
        source=str(row.get("source") or "custom"),
        auto_investigate=bool(row.get("auto_investigate", True)),
        min_severity=str(row.get("min_severity") or "warning"),
        last_health_status=row.get("last_health_status"),
        last_health_at=row.get("last_health_at"),
        last_health_errors=errors,
        poll_every_s=int(row["poll_every_s"]) if row.get("poll_every_s") is not None else None,
        poll_cursor=dict(row.get("poll_cursor") or {}),
        poll_config=dict(row.get("poll_config") or {}),
    )


def _row_to_alert(row: dict[str, Any]) -> AlertRecord:
    return AlertRecord(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        connection_id=str(row["connection_id"]),
        source_id=row["source_id"],
        fingerprint=row["fingerprint"],
        action=row["action"],
        alert_time=_as_utc(row["alert_time"]),
        labels=redact_raw_payload(row.get("labels") or {}),
        annotations=redact_raw_payload(row.get("annotations") or {}),
        raw=redact_raw_payload(row.get("raw") or {}),
        investigation_id=str(row["investigation_id"]) if row.get("investigation_id") is not None else None,
        investigable=bool(row.get("investigable", False)),
        created_at=row.get("created_at"),
        dropped=bool(row.get("dropped", False)),
    )


def _row_to_filter(row: dict[str, Any]) -> AlertFilter:
    return AlertFilter(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        connection_id=str(row["connection_id"]),
        position=int(row.get("position", 1000)),
        match=dict(row.get("match") or {}),
        auto_investigate=bool(row.get("auto_investigate", True)),
        slack_channel_pattern=str(row.get("slack_channel_pattern") or "inc-*"),
        created_at=row.get("created_at"),
        level=row["level"],
        pending_level=row["pending_level"],
        name=row["name"],
        conditions=row["conditions"],
        created_by=str(row["created_by"]) if row["created_by"] is not None else None,
        updated_at=row["updated_at"],
        mode=_stored_mode(row.get("level"), row.get("mode")),
    )


def _stored_mode(level: str | None, mode: Any) -> str:
    if level == "handle_pages":
        return HANDLE_PAGES_MODE
    value = str(mode or DEFAULT_FILTER_MODE)
    return value if value in FILTER_MODES else DEFAULT_FILTER_MODE


def _handle_pages_locked(level: str | None, pending_level: str | None) -> bool:
    return level == "handle_pages" or pending_level == "handle_pages"


def _resolve_mode(
    *,
    level: str,
    pending_level: str | None,
    requested: str | None,
    current: str | None = None,
    mode_provided: bool = False,
) -> str:
    if requested is not None and requested not in FILTER_MODES:
        raise ValueError("Invalid alert filter mode.")
    if _handle_pages_locked(level, pending_level):
        if mode_provided and requested != HANDLE_PAGES_MODE:
            raise FilterConflict("Handle pages filters always run a deep investigation and have no mode choice.")
        return HANDLE_PAGES_MODE
    if requested is not None:
        return requested
    if current in FILTER_MODES and current != HANDLE_PAGES_MODE:
        return str(current)
    return DEFAULT_FILTER_MODE


def _level_change(effective: str, requested: str) -> tuple[str, str | None]:
    if requested not in FILTER_LEVELS:
        raise ValueError("Invalid alert filter level.")
    if requested != effective and "handle_pages" in (effective, requested):
        return effective, requested
    return requested, None


def _new_filter(org_id, connection_id, position, match, auto_investigate, slack_channel_pattern,
                filter_id, level, name, conditions, created_by, mode=None) -> AlertFilter:
    pattern = str(slack_channel_pattern or "").strip()
    if not pattern:
        raise ValueError("slack_channel_pattern must be non-empty")
    if match is not None and not isinstance(match, dict):
        raise ValueError("match must be an object")
    if level == "handle_pages" and conditions is None:
        raise FilterConflict("Set explicit conditions before requesting Handle pages.")
    effective = "investigate" if auto_investigate else "off"
    effective, pending = _level_change(effective, level if level is not None else effective)
    resolved_mode = _resolve_mode(
        level=effective, pending_level=pending, requested=mode, mode_provided=mode is not None,
    )
    now = _utc_now()
    return AlertFilter(
        id=filter_id or str(uuid.uuid4()), org_id=org_id, connection_id=connection_id, position=int(position),
        match=dict(match or {}), auto_investigate=effective != "off", slack_channel_pattern=pattern,
        created_at=now, level=effective, pending_level=pending, name=name, conditions=conditions,
        created_by=created_by, updated_at=now, mode=resolved_mode,
    )


def _filter_values(row: AlertFilter) -> tuple:
    return (row.position, Jsonb(row.match), row.auto_investigate, row.slack_channel_pattern, row.level,
            row.pending_level, row.name, Jsonb(row.conditions) if row.conditions is not None else None,
            row.updated_at, row.mode)


class FilterConflict(ValueError):
    pass


def _change_filter(row: AlertFilter, updates: dict[str, Any] | None, delete: bool,
                   apply_revision: datetime | None) -> tuple[AlertFilter | None, str]:
    if delete:
        if row.level == "handle_pages":
            raise FilterConflict("Review and apply a change out of Handle pages before deleting this filter.")
        return None, "deleted"
    if apply_revision is not None:
        if row.pending_level is None or row.updated_at != apply_revision:
            raise FilterConflict("The pending change was modified. Review it again before applying.")
        applied_level = row.pending_level
        mode = HANDLE_PAGES_MODE if applied_level == "handle_pages" else (
            row.mode if row.mode in FILTER_MODES and row.mode != HANDLE_PAGES_MODE else DEFAULT_FILTER_MODE
        )
        return replace(row, level=applied_level, auto_investigate=applied_level != "off",
                       pending_level=None, mode=mode, updated_at=_utc_now()), "applied"
    changes = dict(updates or {})
    mode_provided = "mode" in changes
    requested_mode = changes.pop("mode", None)
    if "level" in changes:
        requested = changes.pop("level")
        if requested == "handle_pages" and changes.get("conditions", row.conditions) is None:
            raise FilterConflict("Set explicit conditions before requesting Handle pages.")
        level, pending = _level_change(row.level, requested)
        changes.update(level=level, pending_level=pending, auto_investigate=level != "off")
    else:
        level, pending = row.level, row.pending_level
    if row.level == "handle_pages" and mode_provided:
        raise FilterConflict("Handle pages filters always run a deep investigation and have no mode choice.")
    changes["mode"] = _resolve_mode(
        level=level, pending_level=pending, requested=requested_mode, current=row.mode,
        mode_provided=mode_provided,
    )
    return replace(row, **changes, updated_at=_utc_now()), "updated"


def _filter_audit(row: AlertFilter, actor_id: str, operation: str, before: AlertFilter | None = None) -> dict:
    return AuditEvent(
        org_id=row.org_id, category="policy", activity_type=f"alert_filter_{operation}",
        actor_type="user", actor_id=actor_id, actor_surface="web", outcome="applied",
        integration_key=row.connection_id,
        payload={"filter_id": row.id, "level": row.level, "pending_level": row.pending_level,
                 "mode": row.mode,
                 "previous_level": before.level if before else None,
                 "previous_pending_level": before.pending_level if before else None,
                 "previous_mode": before.mode if before else None},
    ).to_row()


class MemoryAlertStore:
    """In-memory alert connection and alert store for unit tests."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._connections: dict[str, AlertConnection] = {}
        self._alerts: dict[str, AlertRecord] = {}
        self._filters: dict[str, AlertFilter] = {}
        self._filter_matches: dict[tuple[str, str], datetime] = {}
        self._dedupe: dict[tuple[str, str, str, str, datetime], str] = {}

    def credential_transaction(self):
        return self._lock

    def create_connection(
        self,
        org_id: str,
        *,
        name: str,
        kind: str = "generic",
        template: dict[str, Any] | None = None,
        token_hash: str,
        token_ref: str | None = None,
        token_prefix: str = "",
        source: str = "custom",
        auto_investigate: bool = True,
        min_severity: str = "warning",
        connection_id: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection:
        if kind not in VALID_CONNECTION_KINDS:
            raise ValueError(f"invalid alert connection kind: {kind!r}")
        if min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
        if poll_every_s is not None and int(poll_every_s) <= 0:
            raise ValueError("poll_every_s must be positive")
        cid = connection_id or str(uuid.uuid4())
        now = _utc_now()
        conn = AlertConnection(
            id=cid,
            org_id=org_id,
            name=name,
            kind=kind,
            template=dict(template or {}),
            token_hash=token_hash,
            token_ref=token_ref,
            created_at=now,
            disabled_at=None,
            token_prefix=token_prefix,
            token_created_at=now,
            source=source,
            auto_investigate=auto_investigate,
            min_severity=min_severity,
            poll_every_s=int(poll_every_s) if poll_every_s is not None else None,
            poll_cursor={},
            poll_config=dict(poll_config or {}),
        )
        with self._lock:
            for existing in self._connections.values():
                if existing.org_id == org_id and existing.name == name:
                    raise ValueError(f"duplicate alert connection name {name!r} for org {org_id}")
            self._connections[cid] = conn
        return conn

    def get_connection(self, org_id: str, connection_id: str, *, lock: bool = False) -> AlertConnection | None:
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            return conn

    def list_connections(self, org_id: str) -> list[AlertConnection]:
        with self._lock:
            rows = [c for c in self._connections.values() if c.org_id == org_id]
        rows.sort(key=lambda c: c.created_at or _utc_now(), reverse=True)
        return rows

    def rotate_connection_token(
        self,
        org_id: str,
        connection_id: str,
        *,
        token_hash: str,
        token_prefix: str,
        token_ref: str | None = None,
        rotated_at: datetime | None = None,
    ) -> AlertConnection | None:
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            updated = replace(
                conn,
                token_hash=token_hash,
                token_prefix=token_prefix,
                token_ref=token_ref if token_ref is not None else conn.token_ref,
                token_created_at=rotated_at or _utc_now(),
            )
            self._connections[connection_id] = updated
            return updated

    def update_connection(
        self,
        org_id: str,
        connection_id: str,
        *,
        enabled: bool | None = None,
        auto_investigate: bool | None = None,
        min_severity: str | None = None,
        template: dict[str, Any] | None = None,
        name: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection | None:
        if min_severity is not None and min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
        if poll_every_s is not None and int(poll_every_s) <= 0:
            raise ValueError("poll_every_s must be positive")
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            if name is not None and name != conn.name:
                for existing in self._connections.values():
                    if existing.org_id == org_id and existing.name == name and existing.id != connection_id:
                        raise ValueError(f"duplicate alert connection name {name!r} for org {org_id}")
            disabled_at = conn.disabled_at
            if enabled is True:
                disabled_at = None
            elif enabled is False and disabled_at is None:
                disabled_at = _utc_now()
            updated = replace(
                conn,
                name=name if name is not None else conn.name,
                disabled_at=disabled_at,
                auto_investigate=auto_investigate if auto_investigate is not None else conn.auto_investigate,
                min_severity=min_severity if min_severity is not None else conn.min_severity,
                template=dict(template) if template is not None else conn.template,
                poll_every_s=int(poll_every_s) if poll_every_s is not None else conn.poll_every_s,
                poll_config=dict(poll_config) if poll_config is not None else dict(conn.poll_config or {}),
            )
            self._connections[connection_id] = updated
            return updated

    def update_poll_cursor(
        self,
        org_id: str,
        connection_id: str,
        cursor: dict[str, Any],
    ) -> AlertConnection | None:
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            updated = replace(conn, poll_cursor=dict(cursor))
            self._connections[connection_id] = updated
            return updated

    def record_health(
        self,
        org_id: str,
        connection_id: str,
        *,
        status: str,
        errors: list[str] | tuple[str, ...] = (),
        checked_at: datetime | None = None,
    ) -> AlertConnection | None:
        if status not in VALID_HEALTH_STATUSES:
            raise ValueError(f"invalid health status: {status!r}")
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            updated = replace(
                conn,
                last_health_status=status,
                last_health_at=checked_at or _utc_now(),
                last_health_errors=tuple(str(e) for e in errors),
            )
            self._connections[connection_id] = updated
            return updated

    def disable_connection(
        self,
        org_id: str,
        connection_id: str,
        disabled_at: datetime | None = None,
    ) -> AlertConnection | None:
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            updated = replace(conn, disabled_at=disabled_at or _utc_now())
            self._connections[connection_id] = updated
            return updated

    def enable_connection(
        self,
        org_id: str,
        connection_id: str,
    ) -> AlertConnection | None:
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                return None
            updated = replace(conn, disabled_at=None)
            self._connections[connection_id] = updated
            return updated

    def create_filter(
        self,
        org_id: str,
        *,
        connection_id: str,
        position: int = 1000,
        match: dict[str, Any] | None = None,
        auto_investigate: bool = True,
        slack_channel_pattern: str = "inc-*",
        filter_id: str | None = None,
        level: str | None = None,
        name: str = "Alert filter",
        conditions: dict[str, Any] | None = None,
        created_by: str | None = None,
        audit_store=None,
        mode: str | None = None,
    ) -> AlertFilter:
        row = _new_filter(org_id, connection_id, position, match, auto_investigate, slack_channel_pattern,
                          filter_id, level, name, conditions, created_by, mode)
        with self._lock:
            conn = self._connections.get(connection_id)
            if conn is None or conn.org_id != org_id:
                raise ValueError("alert connection not found")
            if created_by is not None:
                audit.insert_audit_events(audit_store, [_filter_audit(row, created_by, "created")])
            self._filters[row.id] = row
        return row

    def list_filters(self, org_id: str, connection_id: str) -> list[AlertFilter]:
        with self._lock:
            rows = [
                f
                for f in self._filters.values()
                if f.org_id == org_id and f.connection_id == connection_id
            ]
        rows.sort(key=lambda f: (f.position, f.created_at or _utc_now(), f.id))
        return rows

    def get_filter(self, org_id: str, filter_id: str) -> AlertFilter | None:
        with self._lock:
            row = self._filters.get(filter_id)
            return row if row and row.org_id == org_id else None

    def count_filter_matches(
        self, org_id: str, connection_id: str, *, since: datetime, until: datetime,
    ) -> dict[str, int]:
        counts: dict[str, int] = {}
        with self._lock:
            for (fid, _), ts in self._filter_matches.items():
                row = self._filters[fid]
                if row.org_id == org_id and row.connection_id == connection_id and since <= ts <= until:
                    counts[fid] = counts.get(fid, 0) + 1
        return counts

    def change_filter(
        self, org_id: str, filter_id: str, *, actor_id: str, audit_store,
        updates: dict[str, Any] | None = None, delete: bool = False,
        apply_revision: datetime | None = None,
    ) -> AlertFilter | None:
        with self._lock:
            row = self._filters.get(filter_id)
            if row is None or row.org_id != org_id:
                return None
            changed, operation = _change_filter(row, updates, delete, apply_revision)
            audit.insert_audit_events(audit_store, [_filter_audit(changed or row, actor_id, operation, row)])
            if changed is None:
                del self._filters[filter_id]
                self._filter_matches = {key: ts for key, ts in self._filter_matches.items() if key[0] != filter_id}
            else:
                self._filters[filter_id] = changed
            return changed or row

    def find_alert(self, org_id: str, reference: str) -> AlertRecord | None:
        ref = str(reference or "").strip()
        if not ref:
            return None
        with self._lock:
            direct = self._alerts.get(ref)
            if direct is not None and direct.org_id == org_id:
                return direct
            matches = [r for r in self._alerts.values() if r.org_id == org_id and r.fingerprint == ref]
        if not matches:
            return None
        matches.sort(key=lambda r: (r.alert_time, r.created_at or r.alert_time), reverse=True)
        return matches[0]

    def count_recent_alerts(
        self,
        org_id: str,
        connection_id: str,
        *,
        since: datetime,
    ) -> int:
        cutoff = _as_utc(since)
        with self._lock:
            return sum(
                1
                for r in self._alerts.values()
                if r.org_id == org_id
                and r.connection_id == connection_id
                and _as_utc(r.created_at or r.alert_time) >= cutoff
            )

    def record_alert(
        self,
        org_id: str,
        *,
        connection_id: str,
        source_id: str,
        fingerprint: str,
        action: str,
        alert_time: datetime,
        labels: dict[str, Any],
        annotations: dict[str, Any],
        raw: dict[str, Any],
        investigation_id: str | None = None,
        investigable: bool = False,
        alert_id: str | None = None,
        matched_filter_ids: tuple[str, ...] = (),
        dropped: bool = False,
    ) -> tuple[AlertRecord | None, bool]:
        if action not in VALID_ALERT_ACTIONS:
            raise ValueError(f"invalid alert action: {action!r}")
        ts = _as_utc(alert_time)
        dedupe_key = (org_id, connection_id, fingerprint, action, ts)
        with self._lock:
            if dedupe_key in self._dedupe:
                return self._alerts[self._dedupe[dedupe_key]], False
            aid = alert_id or str(uuid.uuid4())
            now = _utc_now()
            rec = AlertRecord(
                id=aid,
                org_id=org_id,
                connection_id=connection_id,
                source_id=source_id,
                fingerprint=fingerprint,
                action=action,
                alert_time=ts,
                labels=redact_raw_payload(labels),
                annotations=redact_raw_payload(annotations),
                raw=redact_raw_payload(raw),
                investigation_id=investigation_id,
                investigable=bool(investigable),
                created_at=now,
                dropped=dropped,
            )
            self._alerts[aid] = rec
            self._dedupe[dedupe_key] = aid
            for fid in matched_filter_ids:
                filt = self._filters.get(fid)
                if filt and filt.org_id == org_id and filt.connection_id == connection_id:
                    self._filter_matches[fid, aid] = now
            return rec, True

    def set_investigation_id(
        self,
        org_id: str,
        alert_id: str,
        investigation_id: str,
    ) -> AlertRecord | None:
        with self._lock:
            rec = self._alerts.get(alert_id)
            if rec is None or rec.org_id != org_id:
                return None
            updated = replace(rec, investigation_id=investigation_id)
            self._alerts[alert_id] = updated
            return updated

    def find_latest_investigation_id(
        self,
        org_id: str,
        connection_id: str,
        fingerprint: str,
    ) -> str | None:
        with self._lock:
            matches = [
                r
                for r in self._alerts.values()
                if r.org_id == org_id
                and r.connection_id == connection_id
                and r.fingerprint == fingerprint
                and r.investigation_id is not None
            ]
        if not matches:
            return None
        matches.sort(key=lambda r: (r.alert_time, r.created_at or r.alert_time), reverse=True)
        return matches[0].investigation_id

    def list_alerts(
        self,
        org_id: str,
        *,
        connection_id: str | None = None,
        limit: int = 100,
    ) -> list[AlertRecord]:
        with self._lock:
            rows = [
                r
                for r in self._alerts.values()
                if r.org_id == org_id and (connection_id is None or r.connection_id == connection_id)
            ]
        rows.sort(key=lambda r: (r.alert_time, r.created_at or r.alert_time), reverse=True)
        return rows[:limit]


_CONNECTION_COLUMNS = (
    "id, org_id, name, kind, template, token_hash, token_ref, created_at, disabled_at, "
    "token_prefix, token_created_at, source, auto_investigate, min_severity, "
    "last_health_status, last_health_at, last_health_errors, poll_every_s, poll_cursor, poll_config"
)

_ALERT_COLUMNS = (
    "id, org_id, connection_id, source_id, fingerprint, action, alert_time, labels, "
    "annotations, raw, investigation_id, investigable, created_at, dropped"
)

_FILTER_COLUMNS = (
    "id, org_id, connection_id, position, match, auto_investigate, slack_channel_pattern, created_at, "
    "level, pending_level, name, conditions, created_by, updated_at, mode"
)


class PostgresAlertStore:
    """Postgres-backed store for alert connections, filters, and alerts."""

    def __init__(self, db) -> None:
        self.db = db

    def credential_transaction(self):
        return self.db.transaction()

    def create_connection(
        self,
        org_id: str,
        *,
        name: str,
        kind: str = "generic",
        template: dict[str, Any] | None = None,
        token_hash: str,
        token_ref: str | None = None,
        token_prefix: str = "",
        source: str = "custom",
        auto_investigate: bool = True,
        min_severity: str = "warning",
        connection_id: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection:
        if kind not in VALID_CONNECTION_KINDS:
            raise ValueError(f"invalid alert connection kind: {kind!r}")
        if min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
        if poll_every_s is not None and int(poll_every_s) <= 0:
            raise ValueError("poll_every_s must be positive")
        cid = connection_id or str(uuid.uuid4())
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                INSERT INTO alert_connections (
                    id, org_id, name, kind, template, token_hash, token_ref,
                    token_prefix, source, auto_investigate, min_severity, poll_every_s, poll_config
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (
                    cid,
                    org_id,
                    name,
                    kind,
                    Jsonb(dict(template or {})),
                    token_hash,
                    token_ref,
                    token_prefix,
                    source,
                    auto_investigate,
                    min_severity,
                    int(poll_every_s) if poll_every_s is not None else None,
                    Jsonb(dict(poll_config or {})),
                ),
            ).fetchone()
        return _row_to_connection(row)

    def get_connection(self, org_id: str, connection_id: str, *, lock: bool = False) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        locking = "FOR UPDATE" if lock else ""
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                SELECT {_CONNECTION_COLUMNS}
                FROM alert_connections
                WHERE org_id = %s AND id = %s
                {locking}
                """,
                (org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def list_connections(self, org_id: str) -> list[AlertConnection]:
        with self.db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {_CONNECTION_COLUMNS}
                FROM alert_connections
                WHERE org_id = %s
                ORDER BY created_at DESC
                """,
                (org_id,),
            ).fetchall()
        return [_row_to_connection(r) for r in rows]

    def rotate_connection_token(
        self,
        org_id: str,
        connection_id: str,
        *,
        token_hash: str,
        token_prefix: str,
        token_ref: str | None = None,
        rotated_at: datetime | None = None,
    ) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET token_hash = %s,
                    token_prefix = %s,
                    token_ref = COALESCE(%s, token_ref),
                    token_created_at = COALESCE(%s, now())
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (token_hash, token_prefix, token_ref, rotated_at, org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def update_connection(
        self,
        org_id: str,
        connection_id: str,
        *,
        enabled: bool | None = None,
        auto_investigate: bool | None = None,
        min_severity: str | None = None,
        template: dict[str, Any] | None = None,
        name: str | None = None,
        poll_every_s: int | None = None,
        poll_config: dict[str, Any] | None = None,
    ) -> AlertConnection | None:
        if min_severity is not None and min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
        if poll_every_s is not None and int(poll_every_s) <= 0:
            raise ValueError("poll_every_s must be positive")
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        sets: list[str] = []
        params: list[Any] = []
        if enabled is True:
            sets.append("disabled_at = NULL")
        elif enabled is False:
            sets.append("disabled_at = COALESCE(disabled_at, now())")
        if auto_investigate is not None:
            sets.append("auto_investigate = %s")
            params.append(auto_investigate)
        if min_severity is not None:
            sets.append("min_severity = %s")
            params.append(min_severity)
        if template is not None:
            sets.append("template = %s")
            params.append(Jsonb(dict(template)))
        if name is not None:
            sets.append("name = %s")
            params.append(name)
        if poll_every_s is not None:
            sets.append("poll_every_s = %s")
            params.append(int(poll_every_s))
        if poll_config is not None:
            sets.append("poll_config = %s")
            params.append(Jsonb(dict(poll_config)))
        if not sets:
            return self.get_connection(org_id, cid)
        params.extend([org_id, cid])
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET {", ".join(sets)}
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                tuple(params),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def update_poll_cursor(
        self,
        org_id: str,
        connection_id: str,
        cursor: dict[str, Any],
    ) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET poll_cursor = %s
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (Jsonb(dict(cursor)), org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def record_health(
        self,
        org_id: str,
        connection_id: str,
        *,
        status: str,
        errors: list[str] | tuple[str, ...] = (),
        checked_at: datetime | None = None,
    ) -> AlertConnection | None:
        if status not in VALID_HEALTH_STATUSES:
            raise ValueError(f"invalid health status: {status!r}")
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET last_health_status = %s,
                    last_health_at = COALESCE(%s, now()),
                    last_health_errors = %s
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (status, checked_at, Jsonb([str(e) for e in errors]), org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def disable_connection(
        self,
        org_id: str,
        connection_id: str,
        disabled_at: datetime | None = None,
    ) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET disabled_at = COALESCE(%s, now())
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (disabled_at, org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def enable_connection(
        self,
        org_id: str,
        connection_id: str,
    ) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alert_connections
                SET disabled_at = NULL
                WHERE org_id = %s AND id = %s
                RETURNING {_CONNECTION_COLUMNS}
                """,
                (org_id, cid),
            ).fetchone()
        return _row_to_connection(row) if row else None

    def create_filter(
        self,
        org_id: str,
        *,
        connection_id: str,
        position: int = 1000,
        match: dict[str, Any] | None = None,
        auto_investigate: bool = True,
        slack_channel_pattern: str = "inc-*",
        filter_id: str | None = None,
        level: str | None = None,
        name: str = "Alert filter",
        conditions: dict[str, Any] | None = None,
        created_by: str | None = None,
        audit_store=None,
        mode: str | None = None,
    ) -> AlertFilter:
        cid = _valid_uuid(connection_id)
        if cid is None or self.get_connection(org_id, cid) is None:
            raise ValueError("alert connection not found")
        filt = _new_filter(org_id, cid, position, match, auto_investigate, slack_channel_pattern,
                           filter_id, level, name, conditions, created_by, mode)
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                INSERT INTO alert_filters (
                    id, org_id, connection_id, position, match, auto_investigate, slack_channel_pattern,
                    level, pending_level, name, conditions, updated_at, mode, created_by, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {_FILTER_COLUMNS}
                """,
                (filt.id, org_id, cid, *_filter_values(filt), created_by, filt.created_at),
            ).fetchone()
            if created_by is not None:
                audit.insert_in_transaction(conn, [_filter_audit(filt, created_by, "created")])
        return _row_to_filter(row)

    def list_filters(self, org_id: str, connection_id: str) -> list[AlertFilter]:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return []
        with self.db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {_FILTER_COLUMNS}
                FROM alert_filters
                WHERE org_id = %s AND connection_id = %s
                ORDER BY position ASC, created_at ASC, id ASC
                """,
                (org_id, cid),
            ).fetchall()
        return [_row_to_filter(r) for r in rows]

    def get_filter(self, org_id: str, filter_id: str) -> AlertFilter | None:
        fid = _valid_uuid(filter_id)
        if fid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {_FILTER_COLUMNS} FROM alert_filters WHERE org_id = %s AND id = %s", (org_id, fid),
            ).fetchone()
        return _row_to_filter(row) if row else None

    def count_filter_matches(
        self, org_id: str, connection_id: str, *, since: datetime, until: datetime,
    ) -> dict[str, int]:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return {}
        with self.db.connection() as conn:
            rows = conn.execute(
                """
                SELECT f.id, count(*) AS count
                FROM alert_filter_matches m JOIN alert_filters f ON f.id = m.filter_id
                WHERE m.org_id = %s AND f.org_id = m.org_id
                    AND f.connection_id = %s AND m.matched_at BETWEEN %s AND %s
                GROUP BY f.id
                """,
                (org_id, cid, since, until),
            ).fetchall()
        return {str(row["id"]): row["count"] for row in rows}

    def change_filter(
        self, org_id: str, filter_id: str, *, actor_id: str, audit_store,
        updates: dict[str, Any] | None = None, delete: bool = False,
        apply_revision: datetime | None = None,
    ) -> AlertFilter | None:
        fid = _valid_uuid(filter_id)
        if fid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {_FILTER_COLUMNS} FROM alert_filters WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, fid),
            ).fetchone()
            if row is None:
                return None
            before = _row_to_filter(row)
            changed, operation = _change_filter(before, updates, delete, apply_revision)
            if changed is None:
                conn.execute("DELETE FROM alert_filters WHERE org_id = %s AND id = %s", (org_id, fid))
            else:
                conn.execute(
                    """
                    UPDATE alert_filters
                    SET position = %s, match = %s, auto_investigate = %s, slack_channel_pattern = %s,
                        level = %s, pending_level = %s, name = %s, conditions = %s, updated_at = %s,
                        mode = %s
                    WHERE org_id = %s AND id = %s
                    """,
                    (*_filter_values(changed), org_id, fid),
                )
            audit.insert_in_transaction(conn, [_filter_audit(changed or before, actor_id, operation, before)])
            return changed or before

    def find_alert(self, org_id: str, reference: str) -> AlertRecord | None:
        ref = str(reference or "").strip()
        if not ref:
            return None
        with self.db.connection() as conn:
            ref_uuid = _valid_uuid(ref)
            if ref_uuid is not None:
                row = conn.execute(
                    f"""
                    SELECT {_ALERT_COLUMNS}
                    FROM alerts
                    WHERE org_id = %s AND id = %s
                    """,
                    (org_id, ref_uuid),
                ).fetchone()
                if row is not None:
                    return _row_to_alert(row)
            row = conn.execute(
                f"""
                SELECT {_ALERT_COLUMNS}
                FROM alerts
                WHERE org_id = %s AND fingerprint = %s
                ORDER BY alert_time DESC, created_at DESC
                LIMIT 1
                """,
                (org_id, ref),
            ).fetchone()
        return _row_to_alert(row) if row else None

    def count_recent_alerts(
        self,
        org_id: str,
        connection_id: str,
        *,
        since: datetime,
    ) -> int:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return 0
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM alerts
                WHERE org_id = %s AND connection_id = %s AND created_at >= %s
                """,
                (org_id, cid, _as_utc(since)),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    def record_alert(
        self,
        org_id: str,
        *,
        connection_id: str,
        source_id: str,
        fingerprint: str,
        action: str,
        alert_time: datetime,
        labels: dict[str, Any],
        annotations: dict[str, Any],
        raw: dict[str, Any],
        investigation_id: str | None = None,
        investigable: bool = False,
        alert_id: str | None = None,
        matched_filter_ids: tuple[str, ...] = (),
        dropped: bool = False,
    ) -> tuple[AlertRecord | None, bool]:
        if action not in VALID_ALERT_ACTIONS:
            raise ValueError(f"invalid alert action: {action!r}")
        aid = alert_id or str(uuid.uuid4())
        ts = _as_utc(alert_time)
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                INSERT INTO alerts (
                    id, org_id, connection_id, source_id, fingerprint, action,
                    alert_time, labels, annotations, raw, investigation_id, investigable, dropped, privacy_applied
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true)
                ON CONFLICT (org_id, connection_id, fingerprint, action, alert_time) DO NOTHING
                RETURNING {_ALERT_COLUMNS}
                """,
                (
                    aid,
                    org_id,
                    connection_id,
                    source_id,
                    fingerprint,
                    action,
                    ts,
                    Jsonb(redact_raw_payload(labels)),
                    Jsonb(redact_raw_payload(annotations)),
                    Jsonb(redact_raw_payload(raw)),
                    investigation_id,
                    bool(investigable),
                    dropped,
                ),
            ).fetchone()
            if row is not None:
                if matched_filter_ids:
                    conn.execute(
                        """
                        INSERT INTO alert_filter_matches (org_id, filter_id, alert_id, matched_at)
                        SELECT org_id, id, %s, %s FROM alert_filters
                        WHERE org_id = %s AND connection_id = %s AND id = ANY(%s::uuid[])
                        """,
                        (aid, row["created_at"], org_id, connection_id, list(matched_filter_ids)),
                    )
                return _row_to_alert(row), True
            existing = conn.execute(
                f"""
                SELECT {_ALERT_COLUMNS}
                FROM alerts
                WHERE org_id = %s
                  AND connection_id = %s
                  AND fingerprint = %s
                  AND action = %s
                  AND alert_time = %s
                """,
                (org_id, connection_id, fingerprint, action, ts),
            ).fetchone()
        return (_row_to_alert(existing) if existing else None), False

    def set_investigation_id(
        self,
        org_id: str,
        alert_id: str,
        investigation_id: str,
    ) -> AlertRecord | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                UPDATE alerts
                SET investigation_id = %s
                WHERE org_id = %s AND id = %s
                RETURNING {_ALERT_COLUMNS}
                """,
                (investigation_id, org_id, alert_id),
            ).fetchone()
        return _row_to_alert(row) if row else None

    def find_latest_investigation_id(
        self,
        org_id: str,
        connection_id: str,
        fingerprint: str,
    ) -> str | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """
                SELECT investigation_id
                FROM alerts
                WHERE org_id = %s
                  AND connection_id = %s
                  AND fingerprint = %s
                  AND investigation_id IS NOT NULL
                ORDER BY alert_time DESC, created_at DESC
                LIMIT 1
                """,
                (org_id, connection_id, fingerprint),
            ).fetchone()
        return str(row["investigation_id"]) if row and row.get("investigation_id") is not None else None

    def list_alerts(
        self,
        org_id: str,
        *,
        connection_id: str | None = None,
        limit: int = 100,
    ) -> list[AlertRecord]:
        with self.db.connection() as conn:
            if connection_id is not None:
                cid = _valid_uuid(connection_id)
                if cid is None:
                    return []
                rows = conn.execute(
                    f"""
                    SELECT {_ALERT_COLUMNS}
                    FROM alerts
                    WHERE org_id = %s AND connection_id = %s
                    ORDER BY alert_time DESC, created_at DESC
                    LIMIT %s
                    """,
                    (org_id, cid, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT {_ALERT_COLUMNS}
                    FROM alerts
                    WHERE org_id = %s
                    ORDER BY alert_time DESC, created_at DESC
                    LIMIT %s
                    """,
                    (org_id, limit),
                ).fetchall()
        return [_row_to_alert(r) for r in rows]
