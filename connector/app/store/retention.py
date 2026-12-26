"""Retention settings, the summary/raw split of event payloads, and the purge of raw evidence (M04-09)."""

import copy
import uuid

from psycopg.types.json import Jsonb

from common.crypto import CryptoConfigError

from .. import messages
from ..alert_privacy import redact_raw_payload
from .db import now_utc
from .events import PURPOSE_EVENT_DATA
from .ledger import (
    PURPOSE_EVIDENCE_RESULT,
    PURPOSE_EVIDENCE_RESULT_REDACTED,
    PURPOSE_LEDGER_PAYLOAD,
)

DEFAULT_SESSION_STATE_RETENTION_DAYS = 7
DEFAULT_LEARNED_KNOWLEDGE_RETENTION = "keep"
PURPOSE_INVESTIGATION_EVENT_DATA = "investigation_events.data"
RETENTION_BATCH = 100

# Keys that hold telemetry or tool output wherever they appear.
_RAW_KEYS = frozenset({"excerpt", "output", "stdout", "stderr", "tool_output"})
# Keys that hold telemetry beside the query that returned it.
_RAW_QUERY_KEYS = frozenset({"value", "before", "after", "result"})
_CITATION_KEYS = ("id", "kind", "query", "ts")


def strip_raw(value):
    """The redacted summary of a payload: citations and query metadata, without telemetry."""
    if isinstance(value, dict):
        dropped = _RAW_KEYS | (_RAW_QUERY_KEYS if "query" in value or "query_text" in value else frozenset())
        return {k: strip_raw(v) for k, v in value.items() if k not in dropped}
    if isinstance(value, list):
        return [strip_raw(v) for v in value]
    if isinstance(value, str):
        return messages.redact(value)
    return value


def split_payload(data: dict) -> tuple[dict, dict | None]:
    """(summary, raw). `raw` is None when the summary already holds everything."""
    summary = strip_raw(data)
    return summary, (None if summary == data else data)


def _evidence_summary(result):
    """An agent result keeps its root cause; any other evidence result is tool output."""
    if not isinstance(result, dict):
        return {}
    if "root_cause" in result:
        return strip_raw(result)
    return {k: strip_raw(result[k]) for k in _CITATION_KEYS if k in result}


def get_retention_settings(store, org_id: str) -> dict:
    if store.is_memory:
        with store.db.lock:
            row = dict(store.db.org_settings.get(org_id) or {})
    else:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT session_state_retention_days, learned_knowledge_retention "
                "FROM org_settings WHERE org_id = %s",
                (org_id,),
            ).fetchone() or {}
    return {
        "session_state_retention_days": row.get("session_state_retention_days")
        or DEFAULT_SESSION_STATE_RETENTION_DAYS,
        "learned_knowledge_retention": row.get("learned_knowledge_retention")
        or DEFAULT_LEARNED_KNOWLEDGE_RETENTION,
    }


def add_investigation_events(store, org_id: str, investigation_id: str, type_: str, data: dict) -> None:
    """Store an event as a `summary` row and, when it holds telemetry, a `raw` row."""
    summary, raw = split_payload(data or {})
    for kind, payload in (("summary", summary), ("raw", raw)):
        if payload is None:
            continue
        row_id = str(uuid.uuid4())
        ciphertext = None
        stored = copy.deepcopy(payload)
        if store.crypto is not None:
            ciphertext = store.crypto.encrypt_json(org_id, PURPOSE_INVESTIGATION_EVENT_DATA, row_id, stored)
            stored = {}
        if store.is_memory:
            with store.db.lock:
                store.db.investigation_events.append({
                    "id": row_id, "org_id": org_id, "investigation_id": investigation_id, "type": type_,
                    "payload_kind": kind, "data": stored, "data_ciphertext": ciphertext, "created_at": now_utc(),
                })
        else:
            with store.connection() as conn:
                conn.execute(
                    "INSERT INTO investigation_events "
                    "(id, org_id, investigation_id, type, payload_kind, data, data_ciphertext) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (row_id, org_id, investigation_id, type_, kind, Jsonb(stored), ciphertext),
                )


def list_investigation_events(store, org_id: str, investigation_id: str, payload_kind: str | None = None) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                dict(r) for r in store.db.investigation_events
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
    else:
        with store.connection() as conn:
            rows = conn.execute(
                "SELECT id, type, payload_kind, data, data_ciphertext, created_at FROM investigation_events "
                "WHERE org_id = %s AND investigation_id = %s ORDER BY created_at, id",
                (org_id, investigation_id),
            ).fetchall()
    out = []
    for row in rows:
        if payload_kind and row["payload_kind"] != payload_kind:
            continue
        data = row["data"]
        if row["data_ciphertext"] is not None:
            data = _crypto(store).decrypt_json(
                org_id, PURPOSE_INVESTIGATION_EVENT_DATA, str(row["id"]), bytes(row["data_ciphertext"])
            )
        out.append({"type": row["type"], "payload_kind": row["payload_kind"], "data": copy.deepcopy(data)})
    return out


def _crypto(store):
    if store.crypto is None:
        raise CryptoConfigError("encrypted rows require an EnvelopeCrypto instance")
    return store.crypto


def _scrub_column(store, org_id: str, row: dict, column: str, purpose: str, transform, aad_column="id") -> dict:
    """The new values of a JSON column (plain or encrypted) of `row`, or {} when nothing changes."""
    cipher_column = f"{column}_ciphertext"
    ciphertext = row.get(cipher_column)
    if ciphertext is None:
        old = row.get(column)
        if old is None:
            return {}
        new = transform(old)
        return {} if new == old else {column: new}
    record_id = str(row[aad_column])
    old = _crypto(store).decrypt_json(org_id, purpose, record_id, bytes(ciphertext))
    new = transform(old)
    return {} if new == old else {cipher_column: _crypto(store).encrypt_json(org_id, purpose, record_id, new)}


def _changes(store, org_id: str, table: str, row: dict) -> dict:
    if table == "events":
        return _scrub_column(store, org_id, row, "data", PURPOSE_EVENT_DATA, strip_raw)
    if table == "ledger_entries":
        return _scrub_column(store, org_id, row, "payload", PURPOSE_LEDGER_PAYLOAD, strip_raw, "payload_aad_id")
    if table == "evidence":
        transform = strip_raw if row.get("source") == "investigate" else _evidence_summary
        changes = _scrub_column(store, org_id, row, "result", PURPOSE_EVIDENCE_RESULT, transform)
        ciphertext = row.get("result_redacted_ciphertext")
        if ciphertext is None:
            if row.get("result_redacted"):
                changes["result_redacted"] = ""
        elif _crypto(store).decrypt_text(org_id, PURPOSE_EVIDENCE_RESULT_REDACTED, str(row["id"]), bytes(ciphertext)):
            changes["result_redacted_ciphertext"] = _crypto(store).encrypt_text(
                org_id, PURPOSE_EVIDENCE_RESULT_REDACTED, str(row["id"]), ""
            )
        return changes
    # step_runs and hypothesis_test_runs
    return _scrub_column(store, org_id, row, "result", "", strip_raw)


# table -> (primary key, column that names the investigation)
_TABLES = {
    "events": ("id", "investigation_id"),
    "ledger_entries": ("id", "investigation_id"),
    "evidence": ("id", "investigation_id"),
    "step_runs": ("id", "investigation_id"),
    "hypothesis_test_runs": ("child_run_id", "parent_investigation_id"),
}


def purge_raw(store, org_id: str, investigation_ids: set[str], channel_ids: set[str]) -> tuple[dict, list[str]]:
    """Remove raw evidence of these investigations from the store.

    `channel_ids` are channels where every investigation is due: their events without an
    investigation go too. Returns (rows changed per table, workflow ids of the changed steps).
    """
    counts = {table: 0 for table in _TABLES}
    counts["investigation_events"] = 0
    workflow_ids: list[str] = []
    if not investigation_ids:
        return counts, workflow_ids
    ids, channels = sorted(investigation_ids), sorted(channel_ids)

    def note(table: str, row: dict) -> None:
        counts[table] += 1
        if table == "step_runs" and row.get("workflow_id"):
            workflow_ids.append(row["workflow_id"])

    if store.is_memory:
        with store.db.lock:
            for table, (_, owner) in _TABLES.items():
                rows = getattr(store.db, table)
                for row in rows.values() if isinstance(rows, dict) else rows:
                    if row["org_id"] != org_id:
                        continue
                    due = row.get(owner) in investigation_ids or (
                        table == "events" and row.get(owner) is None and row.get("incident_id") in channel_ids
                    )
                    changes = _changes(store, org_id, table, row) if due else {}
                    removed = table == "evidence" and due and store.db.evidence_replay_payloads.pop(row["id"], None)
                    if changes:
                        row.update(changes)
                    if changes or removed:
                        note(table, row)
            kept = [
                r for r in store.db.investigation_events
                if not (r["org_id"] == org_id and r["payload_kind"] == "raw"
                        and r["investigation_id"] in investigation_ids)
            ]
            counts["investigation_events"] = len(store.db.investigation_events) - len(kept)
            store.db.investigation_events[:] = kept
        return counts, workflow_ids

    with store.connection() as conn:
        with conn.transaction():
            for table, (key, owner) in _TABLES.items():
                where = f"{owner} = ANY(%s::uuid[])"
                params: list = [org_id, ids]
                if table == "events":
                    where = f"({where} OR ({owner} IS NULL AND incident_id = ANY(%s)))"
                    params.append(channels)
                for rows in _purge_pages(conn, table, key, where, params):
                    replay_ids = set()
                    if table == "evidence":
                        replay_ids = {row["evidence_id"] for row in conn.execute(
                            "DELETE FROM evidence_replay_payloads WHERE org_id = %s AND evidence_id = ANY(%s::uuid[]) "
                            "RETURNING evidence_id", (org_id, [row[key] for row in rows]),
                        )}
                    for row in rows:
                        changes = _changes(store, org_id, table, row)
                        if changes:
                            sets = ", ".join(f"{column} = %s" for column in changes)
                            values = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in changes.values()]
                            conn.execute(
                                f"UPDATE {table} SET {sets} WHERE org_id = %s AND {key} = %s",
                                [*values, org_id, row[key]],
                            )
                        if changes or row[key] in replay_ids:
                            note(table, row)
            counts["investigation_events"] = conn.execute(
                "DELETE FROM investigation_events "
                "WHERE org_id = %s AND payload_kind = 'raw' AND investigation_id = ANY(%s::uuid[])",
                (org_id, ids),
            ).rowcount
    return counts, workflow_ids


def _purge_pages(conn, table, key, where, params):
    after = None
    while True:
        cursor = f" AND {key} > %s" if after is not None else ""
        inputs = [*params, after, RETENTION_BATCH] if after is not None else [*params, RETENTION_BATCH]
        rows = conn.execute(
            f"SELECT * FROM {table} WHERE org_id = %s AND {where}{cursor} ORDER BY {key} LIMIT %s", inputs,
        ).fetchall()
        if not rows:
            return
        yield rows
        if len(rows) < RETENTION_BATCH:
            return
        after = rows[-1][key]


def due_investigations(conn, org_id, cutoff):
    return conn.execute(
        """SELECT i.id, i.closed_at, COALESCE(i.slack_channel_id, i.id::text) AS channel,
                  COALESCE(b.volume_name, 'cinipal-agent-state-' || i.id) AS volume_name
           FROM investigations i LEFT JOIN sandboxes b ON b.org_id = i.org_id AND b.investigation_id = i.id
           WHERE i.org_id = %s AND i.raw_purged_at IS NULL AND i.closed_at <= %s
           ORDER BY i.closed_at, i.id LIMIT %s FOR UPDATE OF i SKIP LOCKED""",
        (org_id, cutoff, RETENTION_BATCH),
    ).fetchall()


def untracked_closed_sandboxes(conn, org_id, cutoff):
    """Reconcile assigned volumes even if their investigation was purged by an older worker."""
    return conn.execute("""SELECT b.volume_name, max(i.closed_at) AS closed_at FROM sandboxes b
                           JOIN investigations i ON i.org_id = b.org_id AND i.id = b.investigation_id
                           WHERE b.org_id = %s AND b.volume_name LIKE 'cinipal-agent-state-%%'
                             AND NOT EXISTS (SELECT 1 FROM retention_work w WHERE w.org_id = b.org_id
                                             AND w.kind = 'volume' AND w.target = b.volume_name)
                             AND NOT EXISTS (SELECT 1 FROM retention_volume_watermarks w WHERE w.org_id = b.org_id
                                             AND w.target = b.volume_name AND w.last_activity >= i.closed_at)
                           GROUP BY b.volume_name HAVING count(*) = count(i.closed_at) AND max(i.closed_at) <= %s
                           ORDER BY max(i.closed_at), b.volume_name LIMIT %s""", (org_id, cutoff, RETENTION_BATCH)).fetchall()


def closed_channels(conn, org_id, channels, cutoff):
    if not channels:
        return []
    return conn.execute(
        """SELECT COALESCE(slack_channel_id, id::text) AS channel, MAX(closed_at) AS last_activity
           FROM investigations WHERE org_id = %s AND COALESCE(slack_channel_id, id::text) = ANY(%s)
           GROUP BY 1 HAVING COUNT(*) = COUNT(closed_at) AND MAX(closed_at) <= %s""",
        (org_id, list(channels), cutoff),
    ).fetchall()


def expired_session_channels(conn, org_id, cutoff):
    return conn.execute(
        """WITH groups AS (
               SELECT COALESCE(i.slack_channel_id, i.id::text) AS channel,
                      MAX(GREATEST(i.closed_at, s.updated_at)) AS last_activity,
                      COUNT(s.id) AS session_count
               FROM investigations i LEFT JOIN sessions s ON s.org_id = i.org_id AND s.investigation_id = i.id
               WHERE i.org_id = %s GROUP BY 1
           ) SELECT g.channel, g.last_activity FROM groups g
           LEFT JOIN retention_volume_watermarks w ON w.org_id = %s AND w.target = 'cinipal-agent-state-' || g.channel
           LEFT JOIN retention_work work ON work.org_id = %s AND work.kind = 'volume'
               AND work.target = 'cinipal-agent-state-' || g.channel
           WHERE g.session_count > 0 AND g.last_activity < %s
               AND (w.last_activity IS NULL OR w.last_activity < g.last_activity)
               AND (work.last_activity IS NULL OR work.last_activity < g.last_activity)
           ORDER BY g.last_activity, g.channel LIMIT %s""",
        (org_id, org_id, org_id, cutoff, RETENTION_BATCH),
    ).fetchall()


def queue_cleanup(conn, org_id, kind, target, last_activity):
    conn.execute(
        """INSERT INTO retention_work (org_id, kind, target, last_activity) VALUES (%s, %s, %s, %s)
           ON CONFLICT (org_id, kind, target) DO UPDATE SET last_activity = EXCLUDED.last_activity
           WHERE retention_work.last_activity < EXCLUDED.last_activity""", (org_id, kind, target, last_activity),
    )


def locked_volume_cleanup_activity(conn, org_id, target, *, raw_cutoff, idle_cutoff, active_cutoff):
    """Lock the affected investigations and sessions while rechecking a queued volume."""
    key = target.removeprefix("cinipal-agent-state-")
    if key == target:
        return None
    investigations = conn.execute("""SELECT i.id, i.status, i.created_at, i.closed_at FROM investigations i
                                     WHERE i.org_id = %s AND (i.id::text = %s OR i.slack_channel_id = %s OR EXISTS (
                                         SELECT 1 FROM sandboxes b WHERE b.org_id = i.org_id AND b.investigation_id = i.id
                                         AND b.volume_name = %s)) ORDER BY i.id FOR UPDATE""",
                                  (org_id, key, key, target)).fetchall()
    if not investigations or any(row["status"] == "stopping" for row in investigations):
        return None
    sessions = conn.execute("""SELECT status, updated_at FROM sessions WHERE org_id = %s AND investigation_id = ANY(%s)
                               ORDER BY id FOR UPDATE""", (org_id, [row["id"] for row in investigations])).fetchall()
    if any(row["status"] in ("running", "follow_up_running") and row["updated_at"] > active_cutoff for row in sessions):
        return None
    latest = max([row["closed_at"] or row["created_at"] for row in investigations]
                 + [row["updated_at"] for row in sessions])
    all_closed = all(row["closed_at"] is not None and row["closed_at"] <= raw_cutoff for row in investigations)
    if (all_closed and latest <= raw_cutoff) or (sessions and latest < idle_cutoff):
        return latest
    return None


def expire_followup_transcripts(conn, org_id, cutoff, now):
    rows = conn.execute("""UPDATE investigation_followups SET question = '', answer = NULL,
                           question_ciphertext = NULL, answer_ciphertext = NULL, transcript_expired_at = %s
                           WHERE id IN (SELECT id FROM investigation_followups WHERE org_id = %s
                               AND transcript_expired_at IS NULL AND state IS DISTINCT FROM 'queued' AND created_at <= %s
                               ORDER BY created_at, id LIMIT %s FOR UPDATE SKIP LOCKED) RETURNING id""",
                        (now, org_id, cutoff, RETENTION_BATCH)).fetchall()
    for row in rows:
        queue_cleanup(conn, org_id, "workflow", f"followup-{row['id']}", now)
    return len(rows)


def session_volume_expired(store, org_id, channel):
    with store.connection() as conn:
        return conn.execute("""SELECT 1 FROM retention_volume_watermarks w
                               WHERE w.org_id = %s AND w.target = 'cinipal-agent-state-' || %s
                               AND NOT EXISTS (SELECT 1 FROM sessions s JOIN investigations i
                                   ON i.org_id = s.org_id AND i.id = s.investigation_id
                                   WHERE i.org_id = w.org_id AND COALESCE(i.slack_channel_id, i.id::text) = %s
                                   AND s.updated_at > w.last_activity)""", (org_id, channel, channel)).fetchone() is not None


def redact_alert_batch(conn, org_id, raw_cutoff):
    rows = conn.execute(
        """SELECT id, labels, annotations, raw FROM alerts WHERE org_id = %s AND NOT privacy_applied
           ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED""", (org_id, RETENTION_BATCH),
    ).fetchall()
    for row in rows:
        conn.execute(
            "UPDATE alerts SET labels = %s, annotations = %s, raw = %s, privacy_applied = true WHERE id = %s",
            (*[Jsonb(redact_raw_payload(row[name])) for name in ("labels", "annotations", "raw")], row["id"]),
        )
    expired = conn.execute(
        """UPDATE alerts SET raw = '{}', annotations = '{}', raw_expired = true WHERE id IN (
               SELECT id FROM alerts WHERE org_id = %s AND NOT raw_expired AND created_at <= %s
               ORDER BY created_at, id LIMIT %s FOR UPDATE SKIP LOCKED
           )""", (org_id, raw_cutoff, RETENTION_BATCH),
    ).rowcount
    return len(rows), expired
