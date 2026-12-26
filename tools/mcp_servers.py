"""mcp_servers rows for M11-11. Credentials stay in the M02 secret store as credential_ref."""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Mapping

import psycopg
from psycopg.rows import dict_row

AUTH_TYPES = frozenset({"token", "oauth", "oidc", "custom", "none"})
HEALTH = frozenset({"healthy", "unhealthy"})


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class McpServerRecord:
    org_id: str
    id: str
    url: str
    auth_type: str
    tool_call_timeout_ms: int
    health: str
    last_tools_list_at: datetime | None = None
    last_error: str | None = None
    credential_ref: str | None = None

    def public_dict(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "id": self.id,
            "url": self.url,
            "auth_type": self.auth_type,
            "tool_call_timeout_ms": self.tool_call_timeout_ms,
            "health": self.health,
            "last_tools_list_at": self.last_tools_list_at.isoformat() if self.last_tools_list_at else None,
            "last_error": self.last_error,
            "credential_ref": self.credential_ref,
        }


class MemoryMcpServerStore:
    """In-memory mcp_servers table for unit tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.rows: dict[tuple[str, str], McpServerRecord] = {}

    def upsert(self, record: McpServerRecord) -> McpServerRecord:
        with self._lock:
            self.rows[(record.org_id, record.id)] = record
            return record

    def get(self, org_id: str, server_id: str) -> McpServerRecord | None:
        with self._lock:
            return self.rows.get((org_id, server_id))

    def record_health(
        self, org_id: str, server_id: str, *, health: str, last_error: str | None, listed_at: datetime | None = None,
    ) -> McpServerRecord | None:
        with self._lock:
            current = self.rows.get((org_id, server_id))
            if current is None:
                return None
            updated = replace(
                current, health=health, last_error=last_error,
                last_tools_list_at=listed_at or utc_now(),
            )
            self.rows[(org_id, server_id)] = updated
            return updated


class PostgresMcpServerStore:
    def __init__(self, dsn: str):
        self._dsn = dsn

    def _connect(self):
        return psycopg.connect(self._dsn, row_factory=dict_row)

    @staticmethod
    def _row(row: Mapping[str, Any]) -> McpServerRecord:
        return McpServerRecord(
            org_id=str(row["org_id"]),
            id=str(row["id"]),
            url=row["url"],
            auth_type=row["auth_type"],
            tool_call_timeout_ms=int(row["tool_call_timeout_ms"]),
            health=row["health"],
            last_tools_list_at=row["last_tools_list_at"],
            last_error=row["last_error"],
            credential_ref=row["credential_ref"],
        )

    def upsert(self, record: McpServerRecord) -> McpServerRecord:
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                INSERT INTO mcp_servers (
                    org_id, id, url, auth_type, tool_call_timeout_ms, health,
                    last_tools_list_at, last_error, credential_ref
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    url = EXCLUDED.url,
                    auth_type = EXCLUDED.auth_type,
                    tool_call_timeout_ms = EXCLUDED.tool_call_timeout_ms,
                    health = EXCLUDED.health,
                    last_tools_list_at = EXCLUDED.last_tools_list_at,
                    last_error = EXCLUDED.last_error,
                    credential_ref = EXCLUDED.credential_ref
                RETURNING *
                """,
                (
                    record.org_id, record.id, record.url, record.auth_type, record.tool_call_timeout_ms,
                    record.health, record.last_tools_list_at, record.last_error, record.credential_ref,
                ),
            ).fetchone()
        return self._row(row)

    def get(self, org_id: str, server_id: str) -> McpServerRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM mcp_servers WHERE org_id = %s AND id = %s", (org_id, server_id),
            ).fetchone()
        return None if row is None else self._row(row)

    def record_health(
        self, org_id: str, server_id: str, *, health: str, last_error: str | None, listed_at: datetime | None = None,
    ) -> McpServerRecord | None:
        with self._connect() as conn, conn.transaction():
            row = conn.execute(
                """
                UPDATE mcp_servers
                SET health = %s, last_error = %s, last_tools_list_at = %s
                WHERE org_id = %s AND id = %s
                RETURNING *
                """,
                (health, last_error, listed_at or utc_now(), org_id, server_id),
            ).fetchone()
        return None if row is None else self._row(row)


def record_from_connection(connection, *, credential_ref: str | None = None, health: str | None = None,
                           last_error: str | None = None) -> McpServerRecord:
    config = connection.config or {}
    status = health or ("healthy" if connection.status == "healthy" else "unhealthy")
    return McpServerRecord(
        org_id=connection.org_id,
        id=connection.id,
        url=str(config.get("url") or ""),
        auth_type=str(config.get("auth_type") or "token"),
        tool_call_timeout_ms=int(config.get("tool_call_timeout_ms") or config.get("timeout_ms") or 30000),
        health=status if status in HEALTH else "unhealthy",
        last_tools_list_at=connection.last_health_at,
        last_error=last_error,
        credential_ref=credential_ref,
    )
