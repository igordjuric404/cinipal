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
    created_at: datetime | None = None


class AlertStore(Protocol):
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
    ) -> AlertConnection: ...

    def get_connection(self, org_id: str, connection_id: str) -> AlertConnection | None: ...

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
        alert_id: str | None = None,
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
        labels=dict(row.get("labels") or {}),
        annotations=dict(row.get("annotations") or {}),
        raw=dict(row.get("raw") or {}),
        investigation_id=str(row["investigation_id"]) if row.get("investigation_id") is not None else None,
        created_at=row.get("created_at"),
    )


class MemoryAlertStore:
    """In-memory alert connection and alert store for unit tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connections: dict[str, AlertConnection] = {}
        self._alerts: dict[str, AlertRecord] = {}
        self._dedupe: dict[tuple[str, str, str, str, datetime], str] = {}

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
    ) -> AlertConnection:
        if kind not in VALID_CONNECTION_KINDS:
            raise ValueError(f"invalid alert connection kind: {kind!r}")
        if min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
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
        )
        with self._lock:
            for existing in self._connections.values():
                if existing.org_id == org_id and existing.name == name:
                    raise ValueError(f"duplicate alert connection name {name!r} for org {org_id}")
            self._connections[cid] = conn
        return conn

    def get_connection(self, org_id: str, connection_id: str) -> AlertConnection | None:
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
    ) -> AlertConnection | None:
        if min_severity is not None and min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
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
            )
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
        alert_id: str | None = None,
    ) -> tuple[AlertRecord | None, bool]:
        if action not in VALID_ALERT_ACTIONS:
            raise ValueError(f"invalid alert action: {action!r}")
        ts = _as_utc(alert_time)
        dedupe_key = (org_id, connection_id, fingerprint, action, ts)
        with self._lock:
            if dedupe_key in self._dedupe:
                return self._alerts[self._dedupe[dedupe_key]], False
            aid = alert_id or str(uuid.uuid4())
            rec = AlertRecord(
                id=aid,
                org_id=org_id,
                connection_id=connection_id,
                source_id=source_id,
                fingerprint=fingerprint,
                action=action,
                alert_time=ts,
                labels=dict(labels),
                annotations=dict(annotations),
                raw=dict(raw),
                investigation_id=investigation_id,
                created_at=_utc_now(),
            )
            self._alerts[aid] = rec
            self._dedupe[dedupe_key] = aid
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
    "last_health_status, last_health_at, last_health_errors"
)


class PostgresAlertStore:
    """Postgres-backed store for alert_connections and alerts (migrations 0501, 0502)."""

    def __init__(self, db) -> None:
        self.db = db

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
    ) -> AlertConnection:
        if kind not in VALID_CONNECTION_KINDS:
            raise ValueError(f"invalid alert connection kind: {kind!r}")
        if min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
        cid = connection_id or str(uuid.uuid4())
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                INSERT INTO alert_connections (
                    id, org_id, name, kind, template, token_hash, token_ref,
                    token_prefix, source, auto_investigate, min_severity
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
                ),
            ).fetchone()
        return _row_to_connection(row)

    def get_connection(self, org_id: str, connection_id: str) -> AlertConnection | None:
        cid = _valid_uuid(connection_id)
        if cid is None:
            return None
        with self.db.connection() as conn:
            row = conn.execute(
                f"""
                SELECT {_CONNECTION_COLUMNS}
                FROM alert_connections
                WHERE org_id = %s AND id = %s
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
    ) -> AlertConnection | None:
        if min_severity is not None and min_severity not in VALID_MIN_SEVERITIES:
            raise ValueError(f"invalid min_severity: {min_severity!r}")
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
        alert_id: str | None = None,
    ) -> tuple[AlertRecord | None, bool]:
        if action not in VALID_ALERT_ACTIONS:
            raise ValueError(f"invalid alert action: {action!r}")
        aid = alert_id or str(uuid.uuid4())
        ts = _as_utc(alert_time)
        with self.db.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO alerts (
                    id, org_id, connection_id, source_id, fingerprint, action,
                    alert_time, labels, annotations, raw, investigation_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (org_id, connection_id, fingerprint, action, alert_time) DO NOTHING
                RETURNING id, org_id, connection_id, source_id, fingerprint, action,
                          alert_time, labels, annotations, raw, investigation_id, created_at
                """,
                (
                    aid,
                    org_id,
                    connection_id,
                    source_id,
                    fingerprint,
                    action,
                    ts,
                    Jsonb(dict(labels)),
                    Jsonb(dict(annotations)),
                    Jsonb(dict(raw)),
                    investigation_id,
                ),
            ).fetchone()
            if row is not None:
                return _row_to_alert(row), True
            existing = conn.execute(
                """
                SELECT id, org_id, connection_id, source_id, fingerprint, action,
                       alert_time, labels, annotations, raw, investigation_id, created_at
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
                """
                UPDATE alerts
                SET investigation_id = %s
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, connection_id, source_id, fingerprint, action,
                          alert_time, labels, annotations, raw, investigation_id, created_at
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
                    """
                    SELECT id, org_id, connection_id, source_id, fingerprint, action,
                           alert_time, labels, annotations, raw, investigation_id, created_at
                    FROM alerts
                    WHERE org_id = %s AND connection_id = %s
                    ORDER BY alert_time DESC, created_at DESC
                    LIMIT %s
                    """,
                    (org_id, cid, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, org_id, connection_id, source_id, fingerprint, action,
                           alert_time, labels, annotations, raw, investigation_id, created_at
                    FROM alerts
                    WHERE org_id = %s
                    ORDER BY alert_time DESC, created_at DESC
                    LIMIT %s
                    """,
                    (org_id, limit),
                ).fetchall()
        return [_row_to_alert(r) for r in rows]
