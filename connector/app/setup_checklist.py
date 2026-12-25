"""Setup-checklist state and per-integration connection health.

The connection rows themselves belong to M02 (`connectors.store`). This module maps their
connector-health states onto the product-level setup states, owns the small
`setup_checklist` table, and decides whether work may start.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from connectors.store import PostgresConnectionStore

from .messages import redact

DEFAULT_REQUIRED_INTEGRATIONS = ("slack", "orders-sync")
CHECKLIST_STATES = frozenset({"open", "closed"})
SETUP_STATUSES = frozenset({"connected", "needs_attention", "not_connected", "indexing"})

_STATUS_MAP = {
    "healthy": "connected",
    "connected": "connected",
    "unhealthy": "needs_attention",
    "credentials_revoked": "needs_attention",
    "needs_attention": "needs_attention",
    "indexing": "indexing",
    "unverified": "not_connected",
    "not_connected": "not_connected",
}

_STATUS_LABELS = {
    "connected": "Connected",
    "needs_attention": "Needs attention",
    "not_connected": "Not connected",
    "indexing": "Indexing",
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def required_integrations(value: Iterable[str] | str | None = None) -> tuple[str, ...]:
    """Required integration ids, comma-separated in SETUP_REQUIRED_INTEGRATIONS when omitted."""
    if value is None:
        value = os.environ.get("SETUP_REQUIRED_INTEGRATIONS", "")
    if isinstance(value, str):
        parts = value.split(",") if value.strip() else DEFAULT_REQUIRED_INTEGRATIONS
    else:
        parts = value
    out: list[str] = []
    for item in parts:
        clean = str(item or "").strip().lower().replace(" ", "-")
        if clean and clean not in out:
            out.append(clean)
    return tuple(out)


def canonical_status(status: object) -> str:
    """Map an M02 connector status (or an already-product-level status) to the checklist states."""
    return _STATUS_MAP.get(str(status or "").strip().lower(), "not_connected")


def status_label(status: object) -> str:
    return _STATUS_LABELS.get(canonical_status(status), "Not connected")


def _get(row: object, key: str, default=None):
    if isinstance(row, Mapping):
        return row.get(key, default)
    return getattr(row, key, default)


def integration_of(row: object) -> str:
    """The integration key for one connection row.

    M02 calls the integration a `plugin`; future connection models may carry `integration`.
    The row name is only a fallback so a hand-written test row remains usable.
    """
    value = _get(row, "integration") or _get(row, "plugin") or _get(row, "name") or "unknown"
    return str(value).strip().lower().replace(" ", "-") or "unknown"


def public_connection(row: object, latest_health: object | None = None) -> dict[str, Any]:
    """A redacted, product-level view of one connection row."""
    detail = _get(latest_health, "detail_redacted", "") if latest_health is not None else ""
    if detail in (None, "") and latest_health is not None:
        detail = _get(latest_health, "detail", "")
    if detail in (None, ""):
        detail = _get(row, "detail", "")
    checked = (
        _get(row, "last_health_at")
        or _get(row, "last_checked_at")
        or (_get(latest_health, "checked_at") if latest_health is not None else None)
    )
    return {
        "id": str(_get(row, "id", "")),
        "name": str(_get(row, "name", "")),
        "integration": integration_of(row),
        "status": canonical_status(_get(row, "status")),
        "last_checked_at": (
            checked.isoformat() if hasattr(checked, "isoformat") else (str(checked) if checked else None)
        ),
        "detail": redact(str(detail or ""))[:500],
    }


def _connection_store_for(store, connection_store=None):
    if connection_store is not None:
        return connection_store
    database_url = getattr(store, "database_url", "")
    if database_url:
        return PostgresConnectionStore(database_url)
    return None


def load_connections(store, org_id: str, connection_store=None) -> list[object]:
    conn_store = _connection_store_for(store, connection_store)
    if conn_store is None or not hasattr(conn_store, "list_connections"):
        return []
    try:
        return list(conn_store.list_connections(org_id))
    except Exception:
        return []


def latest_health_for(connection_store, org_id: str, connection_id: str):
    if connection_store is None or not hasattr(connection_store, "latest_health"):
        return None
    try:
        return connection_store.latest_health(org_id, connection_id)
    except Exception:
        return None


def integration_statuses(
    rows: Iterable[object], required: Iterable[str] | str | None = None
) -> dict[str, dict[str, Any]]:
    """Aggregate connection rows by integration and derive one setup status per integration."""
    required_keys = required_integrations(required)
    grouped: dict[str, list[object]] = {key: [] for key in required_keys}
    for row in rows:
        grouped.setdefault(integration_of(row), []).append(row)
    out: dict[str, dict[str, Any]] = {}
    for key in sorted(grouped):
        items = grouped[key]
        statuses = [canonical_status(_get(row, "status")) for row in items]
        if not items:
            status = "not_connected"
        elif any(item == "indexing" for item in statuses):
            status = "indexing"
        elif any(item == "needs_attention" for item in statuses):
            status = "needs_attention"
        elif any(item == "connected" for item in statuses):
            status = "connected"
        else:
            status = "not_connected"
        out[key] = {
            "integration": key,
            "status": status,
            "label": status_label(status),
            "required": key in required_keys,
            "connections": len(items),
        }
    return out


def knowledge_index_complete(store, org_id: str) -> bool:
    """Whether the M10-02 search index has been built.

    M10-02 implements indexing as a Postgres GIN index created by migration `1002`; document
    writes are indexed synchronously. There is no asynchronous indexing job to wait for in this
    architecture, and an empty knowledge set is fully indexed. MemoryStore is the unit-test
    equivalent of an already migrated store.
    """
    if getattr(store, "is_memory", False):
        return True
    try:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM schema_migrations WHERE version = '1002' LIMIT 1",
            ).fetchone()
        return row is not None
    except Exception:
        return False


def get_state(store, org_id: str) -> dict | None:
    if getattr(store, "is_memory", False):
        with store.db.lock:
            row = store.db.setup_checklist.get(org_id)
            return dict(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            "SELECT org_id, state, closed_at, created_at, updated_at FROM setup_checklist WHERE org_id = %s",
            (org_id,),
        ).fetchone()
    return dict(row) if row else None


def put_state(store, org_id: str, state: str, *, closed_at=None) -> dict:
    if state not in CHECKLIST_STATES:
        raise ValueError(f"setup checklist state must be one of {sorted(CHECKLIST_STATES)}")
    now = utc_now()
    closed = closed_at if closed_at is not None else (now if state == "closed" else None)
    if getattr(store, "is_memory", False):
        with store.db.lock:
            old = store.db.setup_checklist.get(org_id) or {"org_id": org_id, "created_at": now}
            row = {
                **old,
                "state": state,
                "closed_at": closed if state == "closed" else None,
                "updated_at": now,
            }
            store.db.setup_checklist[org_id] = row
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO setup_checklist (org_id, state, closed_at)
            VALUES (%s, %s, %s)
            ON CONFLICT (org_id) DO UPDATE SET
                state = EXCLUDED.state,
                closed_at = EXCLUDED.closed_at,
                updated_at = now()
            RETURNING org_id, state, closed_at, created_at, updated_at
            """,
            (org_id, state, closed if state == "closed" else None),
        ).fetchone()
    return dict(row)


def ensure_state(store, org_id: str, default_state: str | None = None) -> dict:
    row = get_state(store, org_id)
    if row is not None:
        return row
    state = (default_state or os.environ.get("SETUP_CHECKLIST_DEFAULT_STATE") or "open").strip().lower()
    return put_state(store, org_id, state)


def evaluate(rows: Iterable[object], indexing_complete: bool, required=None) -> dict[str, Any]:
    """Pure checklist decision table used by the gate and by unit tests."""
    integrations = integration_statuses(rows, required)
    required_keys = required_integrations(required)
    missing = [
        integrations.get(key, {"integration": key, "status": "not_connected", "label": "Not connected"})
        for key in required_keys
        if integrations.get(key, {}).get("status") != "connected"
    ]
    return {
        "ready": not missing and bool(indexing_complete),
        "missing": missing,
        "integrations": integrations,
        "indexing_complete": bool(indexing_complete),
    }


def refresh_checklist(
    store,
    org_id: str,
    *,
    connection_store=None,
    required=None,
    indexing_complete: bool | None = None,
    create: bool = True,
    default_state: str | None = None,
) -> dict[str, Any]:
    """Read health and indexing, close an open checklist when ready, and return the gate decision.

    A closed checklist is not reopened by later connection degradation: setup is an onboarding
    gate, while ongoing degradation is reported through connection health.
    """
    row = ensure_state(store, org_id, default_state) if create else get_state(store, org_id)
    rows = load_connections(store, org_id, connection_store)
    required_keys = required_integrations(required)
    # Slack is the connector itself: a process that passed auth.test and is serving events is
    # connected. It is synthetic until Slack becomes a normal M02/M09 connection row.
    if "slack" in required_keys and not any(integration_of(row) == "slack" for row in rows):
        rows.append({
            "id": "slack", "name": "slack", "integration": "slack", "status": "connected",
            "last_health_at": None, "detail": "socket mode authenticated",
        })
    indexed = knowledge_index_complete(store, org_id) if indexing_complete is None else bool(indexing_complete)
    decision = evaluate(rows, indexed, required_keys)
    if row is None:
        decision.update({"state": "closed", "open": False, "closed_at": None, "persisted": False})
        return decision
    if row["state"] == "open" and decision["ready"]:
        row = put_state(store, org_id, "closed", closed_at=utc_now())
    decision.update({
        "state": row["state"],
        "open": row["state"] == "open",
        "closed_at": row.get("closed_at"),
        "persisted": True,
    })
    return decision


def connection_health_view(
    store, org_id: str, *, connection_store=None, extra_rows=()
) -> tuple[dict[str, dict[str, int]], list[dict[str, Any]]]:
    """(counts per integration, redacted per-connection details) for `/healthz?detail=connections`."""
    conn_store = _connection_store_for(store, connection_store)
    stored_rows = load_connections(store, org_id, conn_store)
    stored_integrations = {integration_of(row) for row in stored_rows}
    rows = [row for row in extra_rows if integration_of(row) not in stored_integrations] + stored_rows
    counts: dict[str, dict[str, int]] = {}
    details: list[dict[str, Any]] = []
    for row in rows:
        key = integration_of(row)
        bucket = counts.setdefault(key, {"connected": 0, "needs_attention": 0})
        status = canonical_status(_get(row, "status"))
        if status == "connected":
            bucket["connected"] += 1
        elif status == "needs_attention":
            bucket["needs_attention"] += 1
        detail_row = latest_health_for(conn_store, org_id, str(_get(row, "id", "")))
        details.append(public_connection(row, detail_row))
    return counts, details
