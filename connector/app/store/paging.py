"""Org-scoped paging connections, held pages, and digest settings (M08-08)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from .db import now_utc, str_uuid

PROVIDERS = ("pagerduty", "opsgenie", "incidentio")
STATUSES = ("unverified", "healthy", "unhealthy")
MAX_DIGEST_CHANNELS = 10
DEFAULT_DIGEST_HOUR = 9
DEFAULT_DIGEST_TIMEZONE = "America/Los_Angeles"

_CONN_COLS = (
    "id, org_id, provider, write_enabled, live_enabled, token_ref, status, last_test_at, "
    "base_url, service_id, alert_connection_id, digest_hour, digest_timezone, digest_channels, "
    "on_call_channel, last_digest_at, created_at, updated_at"
)


class DigestChannelLimitError(ValueError):
    """Raised when more than 10 extra digest channels are configured."""


def _norm_connection(row: dict[str, Any]) -> dict[str, Any]:
    channels = row.get("digest_channels") or []
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "provider": row["provider"],
        "write_enabled": bool(row.get("write_enabled", False)),
        "live_enabled": bool(row.get("live_enabled", False)),
        "token_ref": str_uuid(row.get("token_ref")),
        "status": row.get("status") or "unverified",
        "last_test_at": row.get("last_test_at"),
        "base_url": row.get("base_url") or "",
        "service_id": row.get("service_id"),
        "alert_connection_id": str_uuid(row.get("alert_connection_id")),
        "digest_hour": int(row.get("digest_hour") if row.get("digest_hour") is not None else DEFAULT_DIGEST_HOUR),
        "digest_timezone": row.get("digest_timezone") or DEFAULT_DIGEST_TIMEZONE,
        "digest_channels": list(channels),
        "on_call_channel": row.get("on_call_channel"),
        "last_digest_at": row.get("last_digest_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _norm_hold(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "org_id": str(row["org_id"]),
        "page_id": row["page_id"],
        "connection_id": str(row["connection_id"]),
        "held_at": row.get("held_at"),
        "timeout_at": row.get("timeout_at"),
        "decision": row.get("decision"),
        "decided_at": row.get("decided_at"),
    }


def _clean_channels(channels: list[str] | tuple[str, ...] | None) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in channels or []:
        channel = str(raw or "").strip()
        if not channel or channel in seen:
            continue
        seen.add(channel)
        cleaned.append(channel)
    if len(cleaned) > MAX_DIGEST_CHANNELS:
        raise DigestChannelLimitError(f"digest can post to at most {MAX_DIGEST_CHANNELS} extra channels")
    return cleaned


def get_connection(store, org_id: str) -> dict[str, Any] | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_connections.get(org_id)
            return _norm_connection(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            f"SELECT {_CONN_COLS} FROM paging_connections WHERE org_id = %s",
            (org_id,),
        ).fetchone()
    return _norm_connection(row) if row else None


def upsert_connection(
    store,
    org_id: str,
    *,
    provider: str,
    token_ref: str | None = None,
    base_url: str = "",
    service_id: str | None = None,
    alert_connection_id: str | None = None,
    on_call_channel: str | None = None,
    connection_id: str | None = None,
) -> dict[str, Any]:
    if provider not in PROVIDERS:
        raise ValueError(f"unsupported paging provider: {provider!r}")
    now = now_utc()
    if store.is_memory:
        with store.db.lock:
            existing = store.db.paging_connections.get(org_id)
            row = {
                "id": (existing or {}).get("id") or connection_id or str(uuid.uuid4()),
                "org_id": org_id,
                "provider": provider,
                "write_enabled": bool((existing or {}).get("write_enabled", False)),
                "live_enabled": bool((existing or {}).get("live_enabled", False)),
                "token_ref": token_ref if token_ref is not None else (existing or {}).get("token_ref"),
                "status": (existing or {}).get("status") or "unverified",
                "last_test_at": (existing or {}).get("last_test_at"),
                "base_url": base_url or (existing or {}).get("base_url") or "",
                "service_id": service_id if service_id is not None else (existing or {}).get("service_id"),
                "alert_connection_id": (
                    alert_connection_id
                    if alert_connection_id is not None
                    else (existing or {}).get("alert_connection_id")
                ),
                "digest_hour": (existing or {}).get("digest_hour", DEFAULT_DIGEST_HOUR),
                "digest_timezone": (existing or {}).get("digest_timezone") or DEFAULT_DIGEST_TIMEZONE,
                "digest_channels": list((existing or {}).get("digest_channels") or []),
                "on_call_channel": (
                    on_call_channel if on_call_channel is not None else (existing or {}).get("on_call_channel")
                ),
                "last_digest_at": (existing or {}).get("last_digest_at"),
                "created_at": (existing or {}).get("created_at") or now,
                "updated_at": now,
            }
            store.db.paging_connections[org_id] = row
            return _norm_connection(row)
    cid = connection_id or str(uuid.uuid4())
    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO paging_connections (
                id, org_id, provider, token_ref, base_url, service_id, alert_connection_id, on_call_channel
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id) DO UPDATE SET
                provider = EXCLUDED.provider,
                token_ref = COALESCE(EXCLUDED.token_ref, paging_connections.token_ref),
                base_url = COALESCE(NULLIF(EXCLUDED.base_url, ''), paging_connections.base_url),
                service_id = COALESCE(EXCLUDED.service_id, paging_connections.service_id),
                alert_connection_id = COALESCE(EXCLUDED.alert_connection_id, paging_connections.alert_connection_id),
                on_call_channel = COALESCE(EXCLUDED.on_call_channel, paging_connections.on_call_channel),
                updated_at = now()
            RETURNING {_CONN_COLS}
            """,
            (cid, org_id, provider, token_ref, base_url, service_id, alert_connection_id, on_call_channel),
        ).fetchone()
    return _norm_connection(row)


def record_test(store, org_id: str, *, ok: bool, at: datetime | None = None) -> dict[str, Any]:
    tested_at = at or now_utc()
    status = "healthy" if ok else "unhealthy"
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_connections.get(org_id)
            if row is None:
                raise KeyError(org_id)
            row["status"] = status
            row["last_test_at"] = tested_at
            row["updated_at"] = tested_at
            return _norm_connection(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE paging_connections
            SET status = %s, last_test_at = %s, updated_at = %s
            WHERE org_id = %s
            RETURNING {_CONN_COLS}
            """,
            (status, tested_at, tested_at, org_id),
        ).fetchone()
    if row is None:
        raise KeyError(org_id)
    return _norm_connection(row)


def set_write_enabled(store, org_id: str, enabled: bool) -> dict[str, Any]:
    return _update_flags(store, org_id, write_enabled=enabled)


def set_live_enabled(store, org_id: str, enabled: bool, *, actor_id: str | None = None) -> dict[str, Any]:
    return _update_flags(store, org_id, live_enabled=enabled, actor_id=actor_id)


def _update_flags(store, org_id: str, *, actor_id: str | None = None, **flags: bool) -> dict[str, Any]:
    from ..audit import from_legacy
    from .events import append_event

    def audit_change(conn=None, memory_locked=False):
        if actor_id is None:
            return
        data = {"user_id": actor_id, "mode": "live" if flags["live_enabled"] else "shadow", "origin": "web"}
        audit_row = from_legacy(org_id, "", "paging_mode_changed", data).to_row()
        append_event(store, org_id, incident_id="", type_="paging_mode_changed", data=data,
                     audit_row=audit_row, conn=conn, memory_locked=memory_locked)
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_connections.get(org_id)
            if row is None:
                raise KeyError(org_id)
            row.update(flags)
            row["updated_at"] = now_utc()
            audit_change(memory_locked=True)
            return _norm_connection(row)
    assignments = ", ".join(f"{name} = %s" for name in flags)
    values = list(flags.values()) + [org_id]
    with store.connection() as conn:
        row = conn.execute(
            f"UPDATE paging_connections SET {assignments}, updated_at = now() WHERE org_id = %s RETURNING {_CONN_COLS}",
            values,
        ).fetchone()
        if row is not None:
            audit_change(conn=conn)
    if row is None:
        raise KeyError(org_id)
    return _norm_connection(row)


def set_digest_channels(store, org_id: str, channels: list[str] | tuple[str, ...]) -> dict[str, Any]:
    cleaned = _clean_channels(channels)
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_connections.get(org_id)
            if row is None:
                raise KeyError(org_id)
            row["digest_channels"] = cleaned
            row["updated_at"] = now_utc()
            return _norm_connection(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE paging_connections
            SET digest_channels = %s, updated_at = now()
            WHERE org_id = %s
            RETURNING {_CONN_COLS}
            """,
            (cleaned, org_id),
        ).fetchone()
    if row is None:
        raise KeyError(org_id)
    return _norm_connection(row)


def mark_digest_sent(store, org_id: str, at: datetime | None = None) -> dict[str, Any]:
    sent_at = at or now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_connections.get(org_id)
            if row is None:
                raise KeyError(org_id)
            row["last_digest_at"] = sent_at
            row["updated_at"] = sent_at
            return _norm_connection(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE paging_connections
            SET last_digest_at = %s, updated_at = %s
            WHERE org_id = %s
            RETURNING {_CONN_COLS}
            """,
            (sent_at, sent_at, org_id),
        ).fetchone()
    if row is None:
        raise KeyError(org_id)
    return _norm_connection(row)


def hold_page(
    store,
    org_id: str,
    page_id: str,
    *,
    connection_id: str,
    timeout_at: datetime | None = None,
    held_at: datetime | None = None,
) -> dict[str, Any]:
    now = held_at or now_utc()
    if store.is_memory:
        with store.db.lock:
            row = {
                "org_id": org_id,
                "page_id": page_id,
                "connection_id": connection_id,
                "held_at": now,
                "timeout_at": timeout_at,
                "decision": None,
                "decided_at": None,
            }
            store.db.paging_holds[(org_id, page_id)] = row
            return _norm_hold(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO paging_holds (org_id, page_id, connection_id, held_at, timeout_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (org_id, page_id) DO UPDATE SET
                connection_id = EXCLUDED.connection_id,
                held_at = EXCLUDED.held_at,
                timeout_at = EXCLUDED.timeout_at,
                decision = NULL,
                decided_at = NULL
            RETURNING org_id, page_id, connection_id, held_at, timeout_at, decision, decided_at
            """,
            (org_id, page_id, connection_id, now, timeout_at),
        ).fetchone()
    return _norm_hold(row)


def get_hold(store, org_id: str, page_id: str) -> dict[str, Any] | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_holds.get((org_id, page_id))
            return _norm_hold(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, page_id, connection_id, held_at, timeout_at, decision, decided_at
            FROM paging_holds WHERE org_id = %s AND page_id = %s
            """,
            (org_id, page_id),
        ).fetchone()
    return _norm_hold(row) if row else None


def record_hold_decision(
    store, org_id: str, page_id: str, decision: str, *, at: datetime | None = None,
) -> dict[str, Any] | None:
    decided_at = at or now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.paging_holds.get((org_id, page_id))
            if row is None:
                return None
            row["decision"] = decision
            row["decided_at"] = decided_at
            return _norm_hold(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE paging_holds
            SET decision = %s, decided_at = %s
            WHERE org_id = %s AND page_id = %s
            RETURNING org_id, page_id, connection_id, held_at, timeout_at, decision, decided_at
            """,
            (decision, decided_at, org_id, page_id),
        ).fetchone()
    return _norm_hold(row) if row else None
