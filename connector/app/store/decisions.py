"""Investigation conclusions, paging decisions, and versioned escalation criteria."""

import uuid

from psycopg.types.json import Jsonb

from ..audit_redact import redact_text
from .db import now_utc

DECISIONS = ("closed", "escalated", "would_close", "would_escalate", "none")
MAX_CRITERIA = 40_000


def _criteria(row):
    if row is None:
        return None
    return {**row, "id": str(row["id"]), "org_id": str(row["org_id"]),
            "restored_from_id": str(row["restored_from_id"]) if row["restored_from_id"] else None}


def list_criteria(store, org_id, *, at=None):
    if store.is_memory:
        with store.db.lock:
            rows = [row for row in store.db.criteria_revisions
                    if row["org_id"] == org_id and (at is None or row["created_at"] <= at)]
        return [_criteria(row) for row in reversed(rows)]
    where = "org_id = %s" if at is None else "org_id = %s AND created_at <= %s"
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM criteria_revisions WHERE {where} ORDER BY created_at DESC, id DESC",
            (org_id,) if at is None else (org_id, at),
        ).fetchall()
    return [_criteria(row) for row in rows]


def criteria_at(store, org_id, fired_at):
    rows = list_criteria(store, org_id, at=fired_at)
    return rows[0] if rows else None


def save_criteria(store, org_id, author_id, *, text=None, restore_id=None, clock=now_utc):
    if restore_id is not None:
        previous = next((row for row in list_criteria(store, org_id) if row["id"] == restore_id), None)
        if previous is None:
            raise KeyError("Criteria revision not found.")
        text = previous["text"]
    if not isinstance(text, str) or len(text) > MAX_CRITERIA:
        raise ValueError(f"Criteria text must be at most {MAX_CRITERIA} characters.")
    row = {"org_id": org_id, "id": str(uuid.uuid4()), "text": text, "author_id": author_id,
           "restored_from_id": restore_id, "created_at": clock()}
    if store.is_memory:
        with store.db.lock:
            store.db.criteria_revisions.append(row)
    else:
        with store.connection() as conn:
            conn.execute(
                """INSERT INTO criteria_revisions (id, org_id, text, author_id, created_at, restored_from_id)
                   VALUES (%(id)s, %(org_id)s, %(text)s, %(author_id)s, %(created_at)s, %(restored_from_id)s)""", row,
            )
            conn.execute(
                """INSERT INTO criteria_current (org_id, revision_id) VALUES (%s, %s)
                   ON CONFLICT (org_id) DO UPDATE SET revision_id = EXCLUDED.revision_id""",
                (org_id, row["id"]),
            )
    return _criteria(row)


def record_conclusion(store, org_id, investigation_id, *, reason, evidence_refs, fired_at=None,
                      decided_by="cinipal", clock=now_utc):
    decided_at = clock()
    row = {"org_id": org_id, "investigation_id": investigation_id, "reason": redact_text(reason),
           "evidence_refs": list(dict.fromkeys(evidence_refs)), "decided_at": decided_at, "fired_at": fired_at,
           "seconds_to_decision": max(0, int((decided_at - fired_at).total_seconds())) if fired_at else None,
           "decided_by": decided_by}
    if store.is_memory:
        with store.db.lock:
            return dict(store.db.escalation_decisions.setdefault((org_id, investigation_id), row))
    with store.connection() as conn:
        conn.execute(
            """INSERT INTO escalation_decisions
               (org_id, investigation_id, reason, evidence_refs, decided_at, fired_at, seconds_to_decision, decided_by)
               VALUES (%(org_id)s, %(investigation_id)s, %(reason)s, %(evidence_refs)s, %(decided_at)s,
                       %(fired_at)s, %(seconds_to_decision)s, %(decided_by)s)
               ON CONFLICT (org_id, investigation_id) DO NOTHING""",
            {**row, "evidence_refs": Jsonb(row["evidence_refs"])},
        )
    return get_conclusion(store, org_id, investigation_id)


def get_conclusion(store, org_id, investigation_id):
    if store.is_memory:
        with store.db.lock:
            row = store.db.escalation_decisions.get((org_id, investigation_id))
            return dict(row) if row else None
    with store.connection() as conn:
        return conn.execute(
            "SELECT * FROM escalation_decisions WHERE org_id = %s AND investigation_id = %s",
            (org_id, investigation_id),
        ).fetchone()


def record_page_decision(store, org_id, investigation_id, *, alert_id, page_id, decision, reason,
                         evidence_ids, fired_at, criteria_revision_id=None, approval_request_id=None, clock=now_utc):
    if decision not in DECISIONS:
        raise ValueError("Unknown paging decision.")
    decided_at = clock()
    row = {"org_id": org_id, "id": str(uuid.uuid4()), "investigation_id": investigation_id,
           "alert_id": alert_id, "page_id": page_id, "decision": decision, "reason": redact_text(reason),
           "evidence_ids": list(dict.fromkeys(evidence_ids)), "criteria_revision_id": criteria_revision_id,
           "approval_request_id": approval_request_id,
           "fired_at": fired_at, "decided_at": decided_at,
           "time_to_decision_s": max(0, int((decided_at - fired_at).total_seconds()))}
    if store.is_memory:
        with store.db.lock:
            key = (org_id, alert_id)
            if key in store.db.page_decisions:
                return None
            store.db.page_decisions[key] = row
            return dict(row)
    with store.connection() as conn:
        return conn.execute(
            """INSERT INTO decisions (org_id, id, investigation_id, alert_id, page_id, decision, reason,
                       evidence_ids, criteria_revision_id, approval_request_id, fired_at, decided_at, time_to_decision_s)
               VALUES (%(org_id)s, %(id)s, %(investigation_id)s, %(alert_id)s, %(page_id)s, %(decision)s, %(reason)s,
                       %(evidence_ids)s, %(criteria_revision_id)s, %(approval_request_id)s, %(fired_at)s, %(decided_at)s, %(time_to_decision_s)s)
               ON CONFLICT (org_id, alert_id) DO NOTHING RETURNING *""",
            {**row, "evidence_ids": Jsonb(row["evidence_ids"])},
        ).fetchone()


def list_page_decisions(store, org_id, investigation_id):
    if store.is_memory:
        with store.db.lock:
            rows = [dict(row) for row in store.db.page_decisions.values()
                    if row["org_id"] == org_id and row["investigation_id"] == investigation_id]
        return sorted(rows, key=lambda row: row["decided_at"], reverse=True)
    with store.connection() as conn:
        return conn.execute(
            "SELECT * FROM decisions WHERE org_id = %s AND investigation_id = %s ORDER BY decided_at DESC, id DESC",
            (org_id, investigation_id),
        ).fetchall()

def unobserved_shadow_decisions(store, org_id):
    if store.is_memory:
        with store.db.lock:
            return [dict(row) for row in store.db.page_decisions.values()
                    if row["org_id"] == org_id and row["decision"].startswith("would_")
                    and not row.get("observed_at")][:50]
    with store.connection() as conn:
        return conn.execute(
            """SELECT id, page_id FROM decisions WHERE org_id = %s AND decision IN ('would_close', 'would_escalate')
               AND observed_at IS NULL ORDER BY decided_at DESC LIMIT 50""", (org_id,),
        ).fetchall()


def record_shadow_observation(store, org_id, decision_id, status):
    at = now_utc()
    if store.is_memory:
        with store.db.lock:
            for row in store.db.page_decisions.values():
                if row["org_id"] == org_id and row["id"] == decision_id and not row.get("observed_at"):
                    row.update(observed_state=status, observed_at=at)
                    break
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE decisions SET observed_state = %s, observed_at = %s WHERE org_id = %s AND id = %s AND observed_at IS NULL",
            (status, at, org_id, decision_id),
        )

def claim_close(store, org_id, proposal_id, page_id, at):
    """Claim the terminal dispatch once, including failed or ambiguous provider replies."""
    if store.is_memory:
        with store.db.lock:
            for row in store.db.page_decisions.values():
                if (row["org_id"], row["approval_request_id"], row["page_id"]) == (org_id, proposal_id, page_id):
                    if row.get("dispatch_claimed_at") is not None or row["decision"] != "none":
                        return None
                    row["dispatch_claimed_at"] = at
                    return dict(row)
        return None
    with store.connection() as conn:
        return conn.execute(
            """UPDATE decisions SET dispatch_claimed_at = %s WHERE org_id = %s AND approval_request_id = %s
               AND page_id = %s AND decision = 'none' AND dispatch_claimed_at IS NULL RETURNING *""",
            (at, org_id, proposal_id, page_id),
        ).fetchone()


def finish_close(store, org_id, proposal_id, closed, reason, at):
    values = {"decision": "closed" if closed else "escalated", "reason": redact_text(reason), "decided_at": at}
    if store.is_memory:
        with store.db.lock:
            for row in store.db.page_decisions.values():
                if (row["org_id"], row["approval_request_id"]) == (org_id, proposal_id):
                    if row["decision"] == "none":
                        row.update(values, time_to_decision_s=max(0, int((at - row["fired_at"]).total_seconds())))
                    return dict(row)
        return None
    with store.connection() as conn:
        updated = conn.execute(
            """UPDATE decisions SET decision = %(decision)s, reason = %(reason)s, decided_at = %(decided_at)s,
               time_to_decision_s = GREATEST(0, floor(extract(epoch FROM (%(decided_at)s::timestamptz - fired_at))))
               WHERE org_id = %(org_id)s AND approval_request_id = %(proposal_id)s
                 AND decision = 'none' RETURNING *""",
            {**values, "org_id": org_id, "proposal_id": proposal_id},
        ).fetchone()
        return updated or conn.execute(
            "SELECT * FROM decisions WHERE org_id = %s AND approval_request_id = %s",
            (org_id, proposal_id),
        ).fetchone()
