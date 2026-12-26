"""Connector-side reads of ingested alerts and alert-filter channel patterns (M05-03).

The control plane owns writes to these tables. The connector reads the shared Postgres
schema directly so the Slack flow also works when the control HTTP API is not configured.
"""

from __future__ import annotations

import uuid
from typing import Any

from ..alert_privacy import redact_raw_payload
from .db import str_uuid

_ALERT_COLS = (
    "id, org_id, connection_id, source_id, fingerprint, action, alert_time, labels, "
    "annotations, raw, investigation_id, investigable, created_at"
)


def _valid_uuid(value: str) -> str | None:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _norm_alert(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "connection_id": str(row["connection_id"]),
        "source_id": row["source_id"],
        "fingerprint": row["fingerprint"],
        "action": row["action"],
        "alert_time": row["alert_time"],
        "labels": redact_raw_payload(row.get("labels") or {}),
        "annotations": redact_raw_payload(row.get("annotations") or {}),
        "raw": redact_raw_payload(row.get("raw") or {}),
        "investigation_id": str_uuid(row.get("investigation_id")),
        "investigable": bool(row.get("investigable", False)),
        "created_at": row.get("created_at"),
    }


def _memory_filters(store, org_id: str) -> list[dict]:
    rows = [
        dict(r)
        for r in getattr(store.db, "alert_filters", {}).values()
        if r.get("org_id") == org_id
    ]
    rows.sort(key=lambda r: (int(r.get("position", 1000)), str(r.get("created_at") or ""), str(r.get("id") or "")))
    return rows


def list_filters(store, org_id: str) -> list[dict]:
    """Alert-filter rows in evaluation order, with legacy boolean rows normalized."""
    if store.is_memory:
        rows = _memory_filters(store, org_id)
    else:
        with store.connection() as conn:
            rows = conn.execute(
                """
                SELECT id, org_id, connection_id, position, match, auto_investigate,
                       slack_channel_pattern, level, pending_level, name, conditions, created_at, mode
                FROM alert_filters
                WHERE org_id = %s
                ORDER BY position ASC, created_at ASC, id ASC
                """,
                (org_id,),
            ).fetchall()
    out = []
    for row in rows:
        clean = dict(row)
        clean["id"] = str(clean.get("id") or "")
        clean["level"] = str(clean.get("level") or ("investigate" if clean.get("auto_investigate", True) else "off"))
        if clean["level"] == "handle_pages":
            clean["mode"] = "always_deep"
        elif clean.get("mode") not in ("triage", "adaptive", "always_deep"):
            clean["mode"] = "adaptive"
        out.append(clean)
    return out


def list_channel_patterns(store, org_id: str, *, default_pattern: str) -> list[str]:
    """Slack channel patterns in rule order, retaining the prefix for condition-based routing."""
    if store.is_memory:
        rows = _memory_filters(store, org_id)
    else:
        with store.connection() as conn:
            rows = conn.execute(
                """
                SELECT slack_channel_pattern, conditions
                FROM alert_filters
                WHERE org_id = %s
                ORDER BY position ASC, created_at ASC, id ASC
                """,
                (org_id,),
            ).fetchall()
    patterns = [str(r["slack_channel_pattern"]) for r in rows if str(r.get("slack_channel_pattern") or "").strip()]
    if not patterns or (default_pattern not in patterns and any(r.get("conditions") is not None for r in rows)):
        patterns.append(default_pattern)
    return patterns


def put_memory_alert(store, row: dict[str, Any]) -> dict[str, Any]:
    """Test helper: insert or replace one alert row in the connector MemoryStore."""
    if not store.is_memory:
        raise TypeError("put_memory_alert requires a memory store")
    clean = dict(row)
    clean.setdefault("id", str(uuid.uuid4()))
    clean.setdefault("investigable", False)
    clean.setdefault("investigation_id", None)
    with store.db.lock:
        store.db.alerts[str(clean["id"])] = clean
    return dict(clean)


def put_memory_filter(store, row: dict[str, Any]) -> dict[str, Any]:
    """Test helper: insert or replace one alert-filter row in the connector MemoryStore."""
    if not store.is_memory:
        raise TypeError("put_memory_filter requires a memory store")
    clean = dict(row)
    clean.setdefault("id", str(uuid.uuid4()))
    clean.setdefault("position", 1000)
    clean.setdefault("match", {})
    clean.setdefault("auto_investigate", True)
    clean.setdefault("slack_channel_pattern", "inc-*")
    if clean.get("level") == "handle_pages":
        clean["mode"] = "always_deep"
    else:
        clean.setdefault("mode", "adaptive")
    with store.db.lock:
        store.db.alert_filters[str(clean["id"])] = clean
    return dict(clean)


def find_alert(store, org_id: str, reference: str) -> dict[str, Any] | None:
    """Find the newest alert by UUID id or by fingerprint."""
    ref = str(reference or "").strip()
    if not ref:
        return None
    if store.is_memory:
        with store.db.lock:
            direct = store.db.alerts.get(ref)
            if direct is not None and direct.get("org_id") == org_id:
                return _norm_alert(direct)
            matches = [
                dict(r)
                for r in store.db.alerts.values()
                if r.get("org_id") == org_id and r.get("fingerprint") == ref
            ]
        if not matches:
            return None
        matches.sort(key=lambda r: str(r.get("alert_time") or ""), reverse=True)
        return _norm_alert(matches[0])

    with store.connection() as conn:
        ref_uuid = _valid_uuid(ref)
        if ref_uuid is not None:
            row = conn.execute(
                f"""
                SELECT {_ALERT_COLS}
                FROM alerts
                WHERE org_id = %s AND id = %s
                """,
                (org_id, ref_uuid),
            ).fetchone()
            if row is not None:
                return _norm_alert(row)
        row = conn.execute(
            f"""
            SELECT {_ALERT_COLS}
            FROM alerts
            WHERE org_id = %s AND fingerprint = %s
            ORDER BY alert_time DESC, created_at DESC
            LIMIT 1
            """,
            (org_id, ref),
        ).fetchone()
    return _norm_alert(row) if row else None


def was_resolved(store, org_id: str, alert_id: str) -> bool:
    alert = find_alert(store, org_id, alert_id)
    if not alert:
        return False
    if store.is_memory:
        with store.db.lock:
            return any(
                row["org_id"] == org_id and str(row["connection_id"]) == alert["connection_id"]
                and row["fingerprint"] == alert["fingerprint"] and row["alert_time"] >= alert["alert_time"]
                and row["action"] == "resolve" and row.get("investigation_id") == alert["investigation_id"]
                for row in store.db.alerts.values()
            )
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT 1 FROM alerts
            WHERE org_id = %s AND connection_id = %s AND fingerprint = %s AND action = 'resolve'
              AND alert_time >= %s AND investigation_id IS NOT DISTINCT FROM %s
            LIMIT 1
            """,
            (org_id, alert["connection_id"], alert["fingerprint"], alert["alert_time"], alert["investigation_id"]),
        ).fetchone()
    return row is not None


def set_investigation_id(store, org_id: str, alert_id: str, investigation_id: str) -> dict[str, Any] | None:
    """Link an alert row to the investigation started for it."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.alerts.get(alert_id)
            if row is None or row.get("org_id") != org_id:
                return None
            row["investigation_id"] = investigation_id
            return _norm_alert(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE alerts
            SET investigation_id = %s
            WHERE org_id = %s AND id = %s
            RETURNING {_ALERT_COLS}
            """,
            (investigation_id, org_id, alert_id),
        ).fetchone()
    return _norm_alert(row) if row else None


def link_answer(store, org_id, alert_id, answer_id, kind):
    """Record one answer for a duplicate alert without retargeting earlier links."""
    if kind not in ("duplicate", "shared_root_cause"):
        raise ValueError("Unknown alert link type.")
    row = {"org_id": org_id, "duplicate_alert_id": alert_id, "answer_id": answer_id, "link_kind": kind}
    if store.is_memory:
        with store.db.lock:
            return dict(store.db.alert_links.setdefault((org_id, alert_id), row))
    with store.connection() as conn:
        conn.execute(
            """INSERT INTO alert_links (org_id, duplicate_alert_id, answer_id, link_kind)
               VALUES (%(org_id)s, %(duplicate_alert_id)s, %(answer_id)s, %(link_kind)s)
               ON CONFLICT (org_id, duplicate_alert_id) DO NOTHING""", row,
        )
        return conn.execute(
            "SELECT * FROM alert_links WHERE org_id = %s AND duplicate_alert_id = %s",
            (org_id, alert_id),
        ).fetchone()


def duplicate_answer(store, org_id, alert, *, minutes=30):
    """Find an existing answer on the same connection using fingerprint or recent monitor labels."""
    from datetime import timedelta

    cutoff = alert.alert_time - timedelta(minutes=minutes)
    if store.is_memory:
        with store.db.lock:
            candidates = [dict(row) for row in store.db.alerts.values()
                          if row["org_id"] == org_id and str(row["connection_id"]) == alert.connection_id
                          and row["action"] == "fire" and row.get("investigation_id")
                          and row["id"] != alert.id and row["alert_time"] <= alert.alert_time]
    else:
        with store.connection() as conn:
            candidates = conn.execute(
                """SELECT * FROM alerts WHERE org_id = %s AND connection_id = %s AND action = 'fire'
                   AND investigation_id IS NOT NULL AND id <> %s AND alert_time <= %s
                   AND (fingerprint = %s OR alert_time >= %s) ORDER BY alert_time, id""",
                (org_id, alert.connection_id, alert.id, alert.alert_time, alert.fingerprint, cutoff),
            ).fetchall()
    for row in sorted(candidates, key=lambda row: (row["alert_time"], str(row["id"]))):
        labels = row.get("labels") or {}
        monitor = alert.labels.get("alertname") or alert.labels.get("monitor")
        if (row["fingerprint"] == alert.fingerprint
                or (row["alert_time"] >= cutoff and monitor and labels == alert.labels)):
            return str(row["investigation_id"])
    return None
