"""Connection, destination, and connection-health persistence."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

CONNECTION_STATUSES = frozenset({"unverified", "healthy", "unhealthy", "credentials_revoked"})
DESTINATION_SCHEMES = frozenset({"http", "https"})


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ConnectionStoreError(Exception):
    """Base connection persistence failure."""


class ConnectionConflictError(ConnectionStoreError):
    """A connection name is already in use in the org."""


class ConnectionNotFoundError(ConnectionStoreError, KeyError):
    """The connection does not exist in this org."""


class DestinationNotApprovedError(PermissionError):
    """An outbound host/scheme/port tuple has no admin-approved destination row."""

    def __init__(self, url: str):
        super().__init__(f"destination is not approved for this connection: {url}")
        self.url = url


@dataclass(frozen=True)
class ConnectionRecord:
    id: str
    org_id: str
    name: str
    plugin: str
    environments: tuple[str, ...] = ()
    config: Mapping[str, Any] = field(default_factory=dict)
    status: str = "unverified"
    write_enabled: bool = False
    scope_text: str = ""
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    last_health_at: datetime | None = None
    access_level: str | None = None
    created_by: str | None = None

    def __post_init__(self) -> None:
        level = resolve_access_level(self.access_level, self.write_enabled)
        object.__setattr__(self, "access_level", level)
        object.__setattr__(self, "write_enabled", level == "read_write")

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "org_id": self.org_id,
            "name": self.name,
            "plugin": self.plugin,
            "environments": list(self.environments),
            "config": dict(self.config),
            "status": self.status,
            "write_enabled": self.write_enabled,
            "access_level": self.access_level,
            "scope_text": self.scope_text,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "created_by": self.created_by,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "last_health_at": self.last_health_at.isoformat() if self.last_health_at else None,
        }


@dataclass(frozen=True)
class DestinationRecord:
    id: str
    org_id: str
    connection_id: str
    host: str
    port: int
    scheme: str
    approved_by: str
    approved_at: datetime = field(default_factory=utc_now)

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "org_id": self.org_id,
            "connection_id": self.connection_id,
            "host": self.host,
            "port": self.port,
            "scheme": self.scheme,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at.isoformat() if self.approved_at else None,
        }


@dataclass(frozen=True)
class McpHostRecord:
    """One host of a provider-hosted MCP server that the org trusts."""

    org_id: str
    host: str
    added_by: str
    added_at: datetime = field(default_factory=utc_now)

    def public_dict(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "host": self.host,
            "added_by": self.added_by,
            "added_at": self.added_at.isoformat() if self.added_at else None,
        }


@dataclass(frozen=True)
class ConnectionHealthRecord:
    id: str
    org_id: str
    connection_id: str
    checked_at: datetime
    ok: bool
    detail_redacted: str
    latency_ms: int

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "org_id": self.org_id,
            "connection_id": self.connection_id,
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
            "ok": self.ok,
            "detail": self.detail_redacted,
            "latency_ms": self.latency_ms,
        }


def resolve_access_level(access_level: str | None, write_enabled: bool | None) -> str | None:
    if access_level is None:
        return None if write_enabled is None else ("read_write" if write_enabled else "read_only")
    if access_level not in ("read_only", "read_write"):
        raise ValueError("access_level must be read_only or read_write")
    return access_level


def connection_exposes_write_capability(
    access_level: str | None, *, has_write_credential: bool, mcp_can_change_systems: bool = False,
) -> bool:
    return mcp_can_change_systems or (access_level == "read_write" and has_write_credential)


def _validate_status(status: str) -> str:
    value = str(status or "").strip()
    if value not in CONNECTION_STATUSES:
        raise ValueError(f"connection status must be one of {sorted(CONNECTION_STATUSES)}")
    return value


def normalize_environments(environments: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    """Blank/missing means every environment; non-empty values are stored exactly as trimmed."""
    if environments is None:
        return ()
    if not isinstance(environments, (list, tuple)):
        raise ValueError("environments must be an array of strings")
    normalized: list[str] = []
    for item in environments:
        if not isinstance(item, str):
            raise ValueError("environments must be an array of strings")
        value = item.strip()
        if not value:
            raise ValueError("environment names must not be blank")
        normalized.append(value)
    return tuple(normalized)


def normalize_host(host: str) -> str:
    value = str(host or "").strip().lower().rstrip(".")
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    if not value or "/" in value or "@" in value or any(char.isspace() for char in value):
        raise ValueError("destination host must be a plain host name or IP address")
    return value


def normalize_scheme(scheme: str) -> str:
    value = str(scheme or "").strip().lower()
    if value not in DESTINATION_SCHEMES:
        raise ValueError("destination scheme must be http or https")
    return value


def normalize_port(port: int | str | None, scheme: str) -> int:
    if port in (None, ""):
        return 443 if scheme == "https" else 80
    try:
        value = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError("destination port must be an integer from 1 to 65535") from exc
    if value < 1 or value > 65535:
        raise ValueError("destination port must be an integer from 1 to 65535")
    return value


def parse_destination_url(url: str) -> tuple[str, int, str]:
    parsed = urlsplit(str(url or "").strip())
    if parsed.scheme or parsed.netloc:
        if parsed.username or parsed.password:
            raise ValueError("destination URL must not embed credentials")
        scheme = normalize_scheme(parsed.scheme)
        host = normalize_host(parsed.hostname or "")
        try:
            raw_port = parsed.port
        except ValueError as exc:
            raise ValueError("destination port must be an integer from 1 to 65535") from exc
        return host, normalize_port(raw_port, scheme), scheme
    raise ValueError("destination must be an http:// or https:// URL")


def destination_matches(row: DestinationRecord, url: str) -> bool:
    try:
        host, port, scheme = parse_destination_url(url)
    except ValueError:
        return False
    return row.host == host and row.port == port and row.scheme == scheme


def require_destination(destinations: list[DestinationRecord] | tuple[DestinationRecord, ...], url: str) -> DestinationRecord:
    """Return the approved destination row for ``url`` or refuse the outbound call."""
    for row in destinations:
        if destination_matches(row, url):
            return row
    raise DestinationNotApprovedError(url)


class ConnectionStoreBase:
    def create_connection(self, org_id: str, name: str, plugin: str, environments,
                          config: Mapping[str, Any], *, write_enabled: bool = False, access_level: str | None = None,
                          connection_id: str | None = None, scope_text: str = "",
                          created_by: str | None = None) -> ConnectionRecord:
        raise NotImplementedError

    def update_connection(self, connection_id: str, org_id: str, *, name: str, plugin: str,
                          environments, config: Mapping[str, Any], status: str = "unverified",
                          write_enabled: bool | None = None, access_level: str | None = None,
                          scope_text: str | None = None) -> ConnectionRecord:
        raise NotImplementedError

    def get_connection(self, connection_id: str, *, org_id: str | None = None) -> ConnectionRecord | None:
        raise NotImplementedError

    def set_access_level(self, org_id: str, connection_id: str, access_level: str) -> ConnectionRecord:
        raise NotImplementedError

    def get_by_name(self, org_id: str, name: str) -> ConnectionRecord | None:
        raise NotImplementedError

    def list_connections(self, org_id: str) -> list[ConnectionRecord]:
        raise NotImplementedError

    def connections_for_health(self) -> list[ConnectionRecord]:
        raise NotImplementedError

    def record_health(self, org_id: str, connection_id: str, *, ok: bool, detail_redacted: str,
                      latency_ms: int, status: str | None = None,
                      checked_at: datetime | None = None,
                      expected_updated_at: datetime | None = None) -> ConnectionHealthRecord:
        raise NotImplementedError

    def latest_health(self, org_id: str, connection_id: str) -> ConnectionHealthRecord | None:
        raise NotImplementedError

    def mark_credentials_revoked(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        raise NotImplementedError

    def delete_connection(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        raise NotImplementedError

    def add_destination(self, org_id: str, connection_id: str, *, host: str, port: int | None,
                        scheme: str, approved_by: str) -> DestinationRecord:
        raise NotImplementedError

    def list_destinations(self, org_id: str, connection_id: str) -> list[DestinationRecord]:
        raise NotImplementedError

    def add_mcp_host(self, org_id: str, host: str, *, added_by: str) -> McpHostRecord:
        raise NotImplementedError

    def list_mcp_hosts(self, org_id: str) -> list[McpHostRecord]:
        raise NotImplementedError

    def remove_mcp_host(self, org_id: str, host: str) -> bool:
        raise NotImplementedError

    def destination_for(self, org_id: str, connection_id: str, url: str) -> DestinationRecord | None:
        for row in self.list_destinations(org_id, connection_id):
            if destination_matches(row, url):
                return row
        return None

    def require_destination(self, org_id: str, connection_id: str, url: str) -> DestinationRecord:
        row = self.destination_for(org_id, connection_id, url)
        if row is None:
            raise DestinationNotApprovedError(url)
        return row


class InMemoryConnectionStore(ConnectionStoreBase):
    """Thread-safe in-memory implementation used by unit tests."""

    def __init__(self):
        self.lock = threading.RLock()
        self.connections: dict[str, ConnectionRecord] = {}
        self.health_rows: dict[str, ConnectionHealthRecord] = {}
        self.destinations: dict[str, DestinationRecord] = {}
        self.mcp_hosts: dict[tuple[str, str], McpHostRecord] = {}

    @staticmethod
    def _validate_name_plugin(name: str, plugin: str) -> tuple[str, str]:
        clean_name = str(name or "").strip()
        clean_plugin = str(plugin or "").strip()
        if not clean_name:
            raise ValueError("connection name must not be blank")
        if not clean_plugin:
            raise ValueError("connection plugin must not be blank")
        return clean_name, clean_plugin

    def create_connection(self, org_id: str, name: str, plugin: str, environments,
                          config: Mapping[str, Any], *, write_enabled: bool = False, access_level: str | None = None,
                          connection_id: str | None = None, scope_text: str = "",
                          created_by: str | None = None) -> ConnectionRecord:
        org = str(org_id or "").strip()
        clean_name, clean_plugin = self._validate_name_plugin(name, plugin)
        envs = normalize_environments(environments)
        if not org:
            raise ValueError("org_id must not be blank")
        with self.lock:
            if self.get_by_name(org, clean_name) is not None:
                raise ConnectionConflictError(f"connection name already exists in this org: {clean_name}")
            now = utc_now()
            row = ConnectionRecord(
                id=str(connection_id or uuid.uuid4()), org_id=org, name=clean_name, plugin=clean_plugin,
                environments=envs, config=dict(config), status="unverified",
                access_level=resolve_access_level(access_level, write_enabled), scope_text=scope_text,
                created_at=now, updated_at=now,
                created_by=created_by,
            )
            self.connections[row.id] = row
            return row

    def update_connection(self, connection_id: str, org_id: str, *, name: str, plugin: str,
                          environments, config: Mapping[str, Any], status: str = "unverified",
                          write_enabled: bool | None = None, access_level: str | None = None,
                          scope_text: str | None = None) -> ConnectionRecord:
        clean_name, clean_plugin = self._validate_name_plugin(name, plugin)
        envs = normalize_environments(environments)
        status = _validate_status(status)
        with self.lock:
            row = self.get_connection(connection_id, org_id=org_id)
            if row is None:
                raise ConnectionNotFoundError(connection_id)
            other = self.get_by_name(org_id, clean_name)
            if other is not None and other.id != row.id:
                raise ConnectionConflictError(f"connection name already exists in this org: {clean_name}")
            updated = replace(
                row,
                name=clean_name,
                plugin=clean_plugin,
                environments=envs,
                config=dict(config),
                status=status,
                access_level=resolve_access_level(access_level, write_enabled) or row.access_level,
                scope_text=row.scope_text if scope_text is None else scope_text,
                updated_at=utc_now(),
            )
            self.connections[row.id] = updated
            return updated

    def set_access_level(self, org_id: str, connection_id: str, access_level: str) -> ConnectionRecord:
        with self.lock:
            row = self.get_connection(connection_id, org_id=org_id)
            if row is None:
                raise ConnectionNotFoundError(connection_id)
            updated = replace(row, access_level=access_level, updated_at=utc_now())
            self.connections[row.id] = updated
            return updated

    def get_connection(self, connection_id: str, *, org_id: str | None = None) -> ConnectionRecord | None:
        with self.lock:
            row = self.connections.get(str(connection_id))
        if row is None or (org_id is not None and row.org_id != org_id):
            return None
        return row

    def get_by_name(self, org_id: str, name: str) -> ConnectionRecord | None:
        with self.lock:
            for row in self.connections.values():
                if row.org_id == org_id and row.name == str(name or "").strip():
                    return row
            return None

    def list_connections(self, org_id: str) -> list[ConnectionRecord]:
        with self.lock:
            rows = [row for row in self.connections.values() if row.org_id == org_id]
        return sorted(rows, key=lambda row: row.name.lower())

    def connections_for_health(self) -> list[ConnectionRecord]:
        with self.lock:
            return [row for row in self.connections.values() if row.status != "credentials_revoked"]

    def record_health(self, org_id: str, connection_id: str, *, ok: bool, detail_redacted: str,
                      latency_ms: int, status: str | None = None,
                      checked_at: datetime | None = None,
                      expected_updated_at: datetime | None = None) -> ConnectionHealthRecord:
        checked = checked_at or utc_now()
        if status is not None:
            status = _validate_status(status)
        with self.lock:
            connection = self.get_connection(connection_id, org_id=org_id)
            if connection is None:
                raise ConnectionNotFoundError(connection_id)
            if expected_updated_at is not None and connection.updated_at != expected_updated_at:
                raise ConnectionConflictError("Connection changed during health check.")
            row = ConnectionHealthRecord(
                id=str(uuid.uuid4()), org_id=org_id, connection_id=str(connection_id),
                checked_at=checked, ok=bool(ok), detail_redacted=str(detail_redacted or ""),
                latency_ms=max(0, int(latency_ms or 0)),
            )
            self.health_rows[row.id] = row
            self.connections[connection.id] = replace(
                connection,
                status=status or connection.status,
                last_health_at=checked,
                updated_at=utc_now(),
            )
            return row

    def latest_health(self, org_id: str, connection_id: str) -> ConnectionHealthRecord | None:
        with self.lock:
            rows = [
                row for row in self.health_rows.values()
                if row.org_id == org_id and row.connection_id == str(connection_id)
            ]
        return max(rows, key=lambda row: row.checked_at, default=None)

    def mark_credentials_revoked(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        with self.lock:
            row = self.get_connection(connection_id, org_id=org_id)
            if row is None:
                return None
            updated = replace(row, status="credentials_revoked", updated_at=utc_now())
            self.connections[row.id] = updated
            return updated

    def delete_connection(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        with self.lock:
            row = self.get_connection(connection_id, org_id=org_id)
            if row is None:
                return None
            self.connections.pop(row.id, None)
            self.health_rows = {
                hid: health for hid, health in self.health_rows.items()
                if not (health.org_id == org_id and health.connection_id == row.id)
            }
            self.destinations = {
                did: dest for did, dest in self.destinations.items()
                if not (dest.org_id == org_id and dest.connection_id == row.id)
            }
            return row

    def add_destination(self, org_id: str, connection_id: str, *, host: str, port: int | None,
                        scheme: str, approved_by: str) -> DestinationRecord:
        clean_scheme = normalize_scheme(scheme)
        clean_host = normalize_host(host)
        clean_port = normalize_port(port, clean_scheme)
        approver = str(approved_by or "").strip()
        if not approver:
            raise ValueError("destination approval requires an admin user id")
        with self.lock:
            if self.get_connection(connection_id, org_id=org_id) is None:
                raise ConnectionNotFoundError(connection_id)
            for row in self.destinations.values():
                if (row.org_id, row.connection_id, row.host, row.port, row.scheme) == (
                    org_id, str(connection_id), clean_host, clean_port, clean_scheme
                ):
                    return row
            row = DestinationRecord(
                id=str(uuid.uuid4()), org_id=org_id, connection_id=str(connection_id),
                host=clean_host, port=clean_port, scheme=clean_scheme,
                approved_by=approver, approved_at=utc_now(),
            )
            self.destinations[row.id] = row
            return row

    def list_destinations(self, org_id: str, connection_id: str) -> list[DestinationRecord]:
        with self.lock:
            rows = [
                row for row in self.destinations.values()
                if row.org_id == org_id and row.connection_id == str(connection_id)
            ]
        return sorted(rows, key=lambda row: (row.host, row.port, row.scheme))


    def add_mcp_host(self, org_id: str, host: str, *, added_by: str) -> McpHostRecord:
        clean_host = normalize_host(host)
        approver = str(added_by or "").strip()
        if not approver:
            raise ValueError("MCP allowlist entry requires an admin user id")
        with self.lock:
            return self.mcp_hosts.setdefault((org_id, clean_host), McpHostRecord(org_id, clean_host, approver))

    def list_mcp_hosts(self, org_id: str) -> list[McpHostRecord]:
        with self.lock:
            rows = [row for row in self.mcp_hosts.values() if row.org_id == org_id]
        return sorted(rows, key=lambda row: row.host)

    def remove_mcp_host(self, org_id: str, host: str) -> bool:
        with self.lock:
            return self.mcp_hosts.pop((org_id, normalize_host(host)), None) is not None


class PostgresConnectionStore(ConnectionStoreBase):
    """Postgres-backed connection store using the M02-03 tables."""

    def __init__(self, database_url: str):
        self.database_url = database_url

    def _connect(self):
        return psycopg.connect(self.database_url, row_factory=dict_row)

    @staticmethod
    def _connection(row: Mapping[str, Any]) -> ConnectionRecord:
        return ConnectionRecord(
            id=str(row["id"]), org_id=str(row["org_id"]), name=row["name"], plugin=row["plugin"],
            environments=tuple(row["environments"] or ()), config=dict(row["config"] or {}),
            status=row["status"], access_level=row["access_level"], scope_text=row["scope_text"],
            created_by=str(row["created_by"]) if row["created_by"] else None,
            created_at=row["created_at"], updated_at=row["updated_at"], last_health_at=row["last_health_at"],
        )

    @staticmethod
    def _health(row: Mapping[str, Any]) -> ConnectionHealthRecord:
        return ConnectionHealthRecord(
            id=str(row["id"]), org_id=str(row["org_id"]), connection_id=str(row["connection_id"]),
            checked_at=row["checked_at"], ok=bool(row["ok"]),
            detail_redacted=row["detail_redacted"] or "", latency_ms=int(row["latency_ms"] or 0),
        )

    @staticmethod
    def _destination(row: Mapping[str, Any]) -> DestinationRecord:
        return DestinationRecord(
            id=str(row["id"]), org_id=str(row["org_id"]), connection_id=str(row["connection_id"]),
            host=row["host"], port=int(row["port"]), scheme=row["scheme"],
            approved_by=str(row["approved_by"]), approved_at=row["approved_at"],
        )

    @staticmethod
    def _conflict(exc: psycopg.Error, name: str) -> ConnectionStoreError:
        if getattr(exc, "sqlstate", None) == "23505":
            constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
            if constraint == "connections_pkey":
                return ConnectionConflictError("connection id already exists")
            return ConnectionConflictError(f"connection name already exists in this org: {name}")
        return ConnectionStoreError("connection row could not be saved")

    def create_connection(self, org_id: str, name: str, plugin: str, environments,
                          config: Mapping[str, Any], *, write_enabled: bool = False, access_level: str | None = None,
                          connection_id: str | None = None, scope_text: str = "",
                          created_by: str | None = None) -> ConnectionRecord:
        envs = normalize_environments(environments)
        level = resolve_access_level(access_level, write_enabled)
        try:
            with self._connect() as conn, conn.transaction():
                row = conn.execute(
                    """
                    INSERT INTO connections
                        (id, org_id, name, plugin, environments, config, status, write_enabled, access_level,
                         scope_text, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s, 'unverified', %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (str(connection_id or uuid.uuid4()), org_id, str(name).strip(), str(plugin).strip(),
                     list(envs), Jsonb(dict(config)), level == "read_write", level, scope_text, created_by),
                ).fetchone()
        except psycopg.Error as exc:
            raise self._conflict(exc, str(name).strip()) from exc
        return self._connection(row)

    def update_connection(self, connection_id: str, org_id: str, *, name: str, plugin: str,
                          environments, config: Mapping[str, Any], status: str = "unverified",
                          write_enabled: bool | None = None, access_level: str | None = None,
                          scope_text: str | None = None) -> ConnectionRecord:
        envs = normalize_environments(environments)
        status = _validate_status(status)
        level = resolve_access_level(access_level, write_enabled)
        try:
            with self._connect() as conn, conn.transaction():
                row = conn.execute(
                    """
                    UPDATE connections
                    SET name = %s, plugin = %s, environments = %s, config = %s,
                        status = %s, write_enabled = COALESCE(%s, write_enabled),
                        access_level = COALESCE(%s, access_level),
                        scope_text = COALESCE(%s, scope_text), updated_at = now()
                    WHERE id = %s AND org_id = %s
                    RETURNING *
                    """,
                    (str(name).strip(), str(plugin).strip(), list(envs), Jsonb(dict(config)), status,
                     None if level is None else level == "read_write", level, scope_text, connection_id, org_id),
                ).fetchone()
        except psycopg.Error as exc:
            raise self._conflict(exc, str(name).strip()) from exc
        if row is None:
            raise ConnectionNotFoundError(connection_id)
        return self._connection(row)

    def set_access_level(self, org_id: str, connection_id: str, access_level: str) -> ConnectionRecord:
        level = resolve_access_level(access_level, None)
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                UPDATE connections SET access_level = %s, write_enabled = %s, updated_at = now()
                WHERE id = %s AND org_id = %s RETURNING *
                """,
                (level, level == "read_write", connection_id, org_id),
            ).fetchone()
        if row is None:
            raise ConnectionNotFoundError(connection_id)
        return self._connection(row)

    def get_connection(self, connection_id: str, *, org_id: str | None = None) -> ConnectionRecord | None:
        sql = "SELECT * FROM connections WHERE id = %s"
        params: list[Any] = [connection_id]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
        return self._connection(row) if row else None

    def get_by_name(self, org_id: str, name: str) -> ConnectionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM connections WHERE org_id = %s AND name = %s",
                (org_id, str(name or "").strip()),
            ).fetchone()
        return self._connection(row) if row else None

    def list_connections(self, org_id: str) -> list[ConnectionRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM connections WHERE org_id = %s ORDER BY lower(name), id",
                (org_id,),
            ).fetchall()
        return [self._connection(row) for row in rows]

    def connections_for_health(self) -> list[ConnectionRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM connections WHERE status <> 'credentials_revoked'").fetchall()
        return [self._connection(row) for row in rows]

    def record_health(self, org_id: str, connection_id: str, *, ok: bool, detail_redacted: str,
                      latency_ms: int, status: str | None = None,
                      checked_at: datetime | None = None,
                      expected_updated_at: datetime | None = None) -> ConnectionHealthRecord:
        checked = checked_at or utc_now()
        health_id = str(uuid.uuid4())
        if status is not None:
            status = _validate_status(status)
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                INSERT INTO connection_health
                    (id, org_id, connection_id, checked_at, ok, detail_redacted, latency_ms)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (health_id, org_id, connection_id, checked, bool(ok), str(detail_redacted or ""),
                 max(0, int(latency_ms or 0))),
            ).fetchone()
            updated = conn.execute(
                """
                UPDATE connections
                SET last_health_at = %s,
                    status = COALESCE(%s, status),
                    updated_at = now()
                WHERE id = %s AND org_id = %s
                """ + (" AND updated_at = %s" if expected_updated_at is not None else ""),
                (checked, status, connection_id, org_id)
                + ((expected_updated_at,) if expected_updated_at is not None else ()),
            )
            if updated.rowcount == 0:
                if expected_updated_at is not None:
                    raise ConnectionConflictError("Connection changed during health check.")
                raise ConnectionNotFoundError(connection_id)
        return self._health(row)

    def latest_health(self, org_id: str, connection_id: str) -> ConnectionHealthRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM connection_health
                WHERE org_id = %s AND connection_id = %s
                ORDER BY checked_at DESC, id DESC
                LIMIT 1
                """,
                (org_id, connection_id),
            ).fetchone()
        return self._health(row) if row else None

    def mark_credentials_revoked(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                UPDATE connections
                SET status = 'credentials_revoked', updated_at = now()
                WHERE id = %s AND org_id = %s
                RETURNING *
                """,
                (connection_id, org_id),
            ).fetchone()
        return self._connection(row) if row else None

    def delete_connection(self, org_id: str, connection_id: str) -> ConnectionRecord | None:
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                "SELECT * FROM connections WHERE id = %s AND org_id = %s",
                (connection_id, org_id),
            ).fetchone()
            if row is None:
                return None
            conn.execute(
                "DELETE FROM destinations WHERE org_id = %s AND connection_id = %s",
                (org_id, connection_id),
            )
            conn.execute(
                "DELETE FROM connection_health WHERE org_id = %s AND connection_id = %s",
                (org_id, connection_id),
            )
            conn.execute(
                "DELETE FROM secrets WHERE org_id = %s AND connection_id = %s",
                (org_id, connection_id),
            )
            conn.execute(
                "DELETE FROM tools WHERE org_id = %s AND connection_id = %s",
                (org_id, connection_id),
            )
            conn.execute(
                "DELETE FROM connections WHERE id = %s AND org_id = %s",
                (connection_id, org_id),
            )
        return self._connection(row)

    def add_destination(self, org_id: str, connection_id: str, *, host: str, port: int | None,
                        scheme: str, approved_by: str) -> DestinationRecord:
        clean_scheme = normalize_scheme(scheme)
        clean_host = normalize_host(host)
        clean_port = normalize_port(port, clean_scheme)
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                INSERT INTO destinations
                    (org_id, connection_id, host, port, scheme, approved_by)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (connection_id, host, port, scheme) DO UPDATE SET
                    approved_by = EXCLUDED.approved_by,
                    approved_at = now()
                RETURNING *
                """,
                (org_id, connection_id, clean_host, clean_port, clean_scheme, approved_by),
            ).fetchone()
        return self._destination(row)

    def list_destinations(self, org_id: str, connection_id: str) -> list[DestinationRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM destinations
                WHERE org_id = %s AND connection_id = %s
                ORDER BY host, port, scheme
                """,
                (org_id, connection_id),
            ).fetchall()
        return [self._destination(row) for row in rows]

    @staticmethod
    def _mcp_host(row: Mapping[str, Any]) -> McpHostRecord:
        return McpHostRecord(str(row["org_id"]), row["host"], str(row["added_by"]), row["added_at"])

    def add_mcp_host(self, org_id: str, host: str, *, added_by: str) -> McpHostRecord:
        clean_host = normalize_host(host)
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                INSERT INTO mcp_provider_allowlist (org_id, host, added_by)
                VALUES (%s, %s, %s)
                ON CONFLICT (org_id, host) DO UPDATE SET host = EXCLUDED.host
                RETURNING *
                """,
                (org_id, clean_host, added_by),
            ).fetchone()
        return self._mcp_host(row)

    def list_mcp_hosts(self, org_id: str) -> list[McpHostRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mcp_provider_allowlist WHERE org_id = %s ORDER BY host", (org_id,),
            ).fetchall()
        return [self._mcp_host(row) for row in rows]

    def remove_mcp_host(self, org_id: str, host: str) -> bool:
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                "DELETE FROM mcp_provider_allowlist WHERE org_id = %s AND host = %s RETURNING host",
                (org_id, normalize_host(host)),
            ).fetchone()
        return row is not None
