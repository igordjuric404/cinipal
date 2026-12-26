"""Repository functions for M01-06 redacted legacy state import and cut-over tracking."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Callable

from psycopg.types.json import Jsonb

from . import audit as store_audit
from .db import now_utc, str_uuid, to_iso


class LegacyImportVerificationError(RuntimeError):
    """Raised when persisted row counts do not match the expected imported count."""


def _norm_cutover(row: dict) -> dict:
    return {
        "org_id": str_uuid(row["org_id"]),
        "source": row["source"],
        "expected_count": int(row["expected_count"]),
        "imported_count": int(row["imported_count"]),
        "skipped_count": int(row["skipped_count"]),
        "duplicate_count": int(row["duplicate_count"]),
        "completed_at": to_iso(row["completed_at"], timespec="milliseconds"),
    }


def get_cutover_record(store, org_id: str, source: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.legacy_state_imports.get((org_id, source))
            return _norm_cutover(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, source, expected_count, imported_count, skipped_count, duplicate_count, completed_at
            FROM legacy_state_imports
            WHERE org_id = %s AND source = %s
            """,
            (org_id, source),
        ).fetchone()
    return _norm_cutover(row) if row else None


def is_cutover_complete(store, org_id: str, source: str) -> bool:
    return get_cutover_record(store, org_id, source) is not None


def mark_cutover_complete(
    store,
    org_id: str,
    source: str,
    *,
    expected_count: int,
    imported_count: int,
    skipped_count: int = 0,
    duplicate_count: int = 0,
    mark_audit_import: bool = False,
) -> dict:
    """Record a verified cut-over in legacy_state_imports (and optionally audit_imports)."""
    completed_at = now_utc()
    if store.is_memory:
        with store.db.lock:
            existing = store.db.legacy_state_imports.get((org_id, source))
            if existing is not None:
                return _norm_cutover(existing)
            row = {
                "org_id": org_id,
                "source": source,
                "expected_count": int(expected_count),
                "imported_count": int(imported_count),
                "skipped_count": int(skipped_count),
                "duplicate_count": int(duplicate_count),
                "completed_at": completed_at,
            }
            store.db.legacy_state_imports[(org_id, source)] = row
            if mark_audit_import:
                store.db.audit_imports.setdefault((org_id, source), completed_at)
            return _norm_cutover(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO legacy_state_imports
                (org_id, source, expected_count, imported_count, skipped_count, duplicate_count, completed_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, source) DO UPDATE SET source = EXCLUDED.source
            RETURNING org_id, source, expected_count, imported_count, skipped_count, duplicate_count, completed_at
            """,
            (
                org_id,
                source,
                int(expected_count),
                int(imported_count),
                int(skipped_count),
                int(duplicate_count),
                completed_at,
            ),
        ).fetchone()
        if mark_audit_import:
            conn.execute(
                "INSERT INTO audit_imports (org_id, source) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (org_id, source),
            )
    return _norm_cutover(row)


def _resolve_investigation_pg(conn, org_id: str, incident_id: str, started_at) -> str:
    row = conn.execute(
        """
        SELECT id FROM investigations
        WHERE org_id = %s AND slack_channel_id = %s AND thread_ts = ''
        """,
        (org_id, incident_id),
    ).fetchone()
    if row:
        return str(row["id"])
    row = conn.execute(
        """
        SELECT id FROM investigations
        WHERE org_id = %s AND alert_record_id = %s
        """,
        (org_id, incident_id),
    ).fetchone()
    if row:
        return str(row["id"])
    inv_id = str(uuid.uuid4())
    row = conn.execute(
        """
        INSERT INTO investigations
            (id, org_id, status, slack_channel_id, thread_ts,
             trigger_class, trigger_source, origin, started_at)
        VALUES (%s, %s, 'open', %s, '', 'auto', 'alert', 'slack', COALESCE(%s, now()))
        ON CONFLICT (org_id, slack_channel_id, thread_ts)
            WHERE slack_channel_id IS NOT NULL AND thread_ts IS NOT NULL
        DO UPDATE SET updated_at = investigations.updated_at
        RETURNING id
        """,
        (inv_id, org_id, incident_id, started_at),
    ).fetchone()
    return str(row["id"])


def persist_and_verify_events(
    store,
    org_id: str,
    rows: list[dict],
    *,
    expected_count: int | None = None,
    verify_hook: Callable[[int, int, int], None] | None = None,
) -> tuple[int, int]:
    """Persist redacted legacy events + audit rows in one transaction, map to investigation IDs,
    and verify persisted counts before committing.

    Returns `(inserted_events_count, verified_events_count)`.
    Raises `LegacyImportVerificationError` if counts do not match, rolling back all writes.
    """
    expected = len(rows) if expected_count is None else expected_count
    expected_keys = [r["legacy_key"] for r in rows]
    expected_audit_ids = [r["audit_row"]["event_id"] for r in rows]

    earliest_ts_by_incident: dict[str, object] = {}
    for row in rows:
        inc = row["incident_id"]
        if not inc:
            continue
        prev = earliest_ts_by_incident.get(inc)
        if prev is None or row["ts"] < prev:
            earliest_ts_by_incident[inc] = row["ts"]

    if store.is_memory:
        with store.db.lock:
            inv_map: dict[str, str] = {}
            staged_invs: dict[str, dict] = {}
            for inc, started_at in earliest_ts_by_incident.items():
                found_id = None
                for existing in store.db.investigations.values():
                    if existing["org_id"] != org_id:
                        continue
                    if existing["slack_channel_id"] == inc and existing["thread_ts"] == "":
                        found_id = existing["id"]
                        break
                    if existing["alert_record_id"] == inc:
                        found_id = existing["id"]
                        break
                if found_id is None:
                    found_id = str(uuid.uuid4())
                    now = now_utc()
                    staged_invs[found_id] = {
                        "id": found_id,
                        "org_id": org_id,
                        "owner_id": None,
                        "status": "open",
                        "slack_channel_id": inc,
                        "thread_ts": "",
                        "alert_record_id": None,
                        "trigger_class": "auto",
                        "trigger_source": "alert",
                        "starter_id": None,
                        "parent_investigation_id": None,
                        "parent_id": None,
                        "reinvestigation_of": None,
                        "metered": False,
                        "origin": "slack",
                        "name": "",
                        "started_at": started_at or now,
                        "created_at": now,
                        "updated_at": now,
                        "closed_at": None,
                    }
                inv_map[inc] = found_id

            existing_keys = {
                ev.get("legacy_key")
                for ev in store.db.events
                if ev["org_id"] == org_id and ev.get("legacy_key") is not None
            }
            staged_events: list[dict] = []
            staged_audit: list[dict] = []
            seen_staged_keys: set[str] = set()
            for row in rows:
                lkey = row["legacy_key"]
                inv_id = inv_map.get(row["incident_id"]) if row["incident_id"] else None
                if lkey not in existing_keys and lkey not in seen_staged_keys:
                    seen_staged_keys.add(lkey)
                    staged_events.append({
                        "id": row["id"],
                        "org_id": org_id,
                        "investigation_id": inv_id,
                        "incident_id": row["incident_id"],
                        "step_run_id": None,
                        "ts": row["ts"],
                        "type": row["type"],
                        "data": copy.deepcopy(row["data"]),
                        "legacy_key": lkey,
                    })
                staged_audit.append({**row["audit_row"], "investigation_id": inv_id})

            final_keys = existing_keys | seen_staged_keys
            verified_events = sum(1 for k in expected_keys if k in final_keys)
            existing_audit_ids = {
                eid for eid, arow in store.db.audit_events.items() if arow["org_id"] == org_id
            }
            final_audit_ids = existing_audit_ids | {a["event_id"] for a in staged_audit}
            verified_audit = sum(1 for eid in expected_audit_ids if eid in final_audit_ids)

            if verify_hook is not None:
                verify_hook(verified_events, verified_audit, expected)
            if verified_events != expected or verified_audit != expected:
                raise LegacyImportVerificationError(
                    f"legacy event import count mismatch: expected={expected} "
                    f"events={verified_events} audit={verified_audit}"
                )

            store.db.investigations.update(staged_invs)
            for ev in staged_events:
                ev["seq"] = store.db.next_event_seq()
                store.db.events.append(ev)
            store_audit.insert_in_memory(store.db, staged_audit)
            return len(staged_events), verified_events

    with store.connection() as conn:
        inv_map = {
            inc: _resolve_investigation_pg(conn, org_id, inc, started_at)
            for inc, started_at in earliest_ts_by_incident.items()
        }
        inserted = 0
        audit_rows: list[dict] = []
        for row in rows:
            inv_id = inv_map.get(row["incident_id"]) if row["incident_id"] else None
            cur = conn.execute(
                """
                INSERT INTO events
                    (id, org_id, investigation_id, incident_id, step_run_id, ts, type, data, legacy_key)
                VALUES (%s, %s, %s, %s, NULL, %s, %s, %s, %s)
                ON CONFLICT (org_id, legacy_key) WHERE legacy_key IS NOT NULL DO NOTHING
                """,
                (
                    row["id"],
                    org_id,
                    inv_id,
                    row["incident_id"],
                    row["ts"],
                    row["type"],
                    Jsonb(row["data"]),
                    row["legacy_key"],
                ),
            )
            if cur.rowcount:
                inserted += cur.rowcount
            audit_rows.append({**row["audit_row"], "investigation_id": inv_id})

        if audit_rows:
            store_audit.insert_in_transaction(conn, audit_rows)

        if expected_keys:
            ev_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM events
                WHERE org_id = %s AND legacy_key = ANY(%s)
                """,
                (org_id, expected_keys),
            ).fetchone()
            verified_events = int(ev_row["cnt"])
        else:
            verified_events = 0

        if expected_audit_ids:
            au_row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM audit_events
                WHERE org_id = %s AND event_id = ANY(%s::uuid[])
                """,
                (org_id, expected_audit_ids),
            ).fetchone()
            verified_audit = int(au_row["cnt"])
        else:
            verified_audit = 0

        if verify_hook is not None:
            verify_hook(verified_events, verified_audit, expected)
        if verified_events != expected or verified_audit != expected:
            raise LegacyImportVerificationError(
                f"legacy event import count mismatch: expected={expected} "
                f"events={verified_events} audit={verified_audit}"
            )
    return inserted, verified_events
