"""Persist investigation start requests until the workflow queue accepts them."""

from contextlib import nullcontext

from psycopg.types.json import Jsonb

from . import sessions
from ..audit_redact import redact_text

PURPOSE_START_INTENT = "investigation_start_requests.intent"


def intake_transaction(store):
    return store.transaction() if store is not None and not store.is_memory else nullcontext()


def enqueue(store, org_id, investigation_id, *, question="", alert_route=None, session_id=None):
    if store.is_memory:
        return
    question = redact_text(question)
    route = alert_route or {}
    crypto = getattr(store, "crypto", None)
    ciphertext = None
    if crypto is not None:
        ciphertext = crypto.encrypt_json(org_id, PURPOSE_START_INTENT, investigation_id, {"question": question, "alert_route": route})
        question, route = "", {}
    with store.connection() as conn:
        conn.execute(
            """INSERT INTO investigation_start_requests
                   (org_id, investigation_id, question, alert_route, intent_ciphertext, session_id)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (org_id, investigation_id) DO NOTHING""",
            (org_id, investigation_id, question, Jsonb(route), ciphertext, session_id),
        )


def pending(store, org_id):
    with store.connection() as conn:
        rows = conn.execute(
            """SELECT investigation_id FROM investigation_start_requests
               WHERE org_id = %s AND dispatched_at IS NULL AND retry_after <= now()
               ORDER BY created_at, investigation_id LIMIT 25""",
            (org_id,),
        ).fetchall()
    return [str(row["investigation_id"]) for row in rows]


def is_pending(store, org_id, investigation_id):
    if store.is_memory:
        return False
    with store.connection() as conn:
        return conn.execute(
            """SELECT 1 FROM investigation_start_requests
               WHERE org_id = %s AND investigation_id = %s AND dispatched_at IS NULL""",
            (org_id, investigation_id),
        ).fetchone() is not None


def prepare(store, org_id, investigation):
    inv_id = investigation["id"]
    with store.transaction() as conn:
        row = conn.execute(
            """SELECT question, alert_route, session_id, intent_ciphertext, attempts FROM investigation_start_requests
               WHERE org_id = %s AND investigation_id = %s AND dispatched_at IS NULL FOR UPDATE""",
            (org_id, inv_id),
        ).fetchone()
        if row is None:
            return None
        state = conn.execute(
            "SELECT status, stop_requested FROM investigations WHERE org_id = %s AND id = %s FOR UPDATE",
            (org_id, inv_id),
        ).fetchone()
        if state is None or state["stop_requested"] or state["status"] != "open":
            mark_dispatched(store, org_id, inv_id)
            return None
        if row["session_id"] is None:
            session = sessions.create_session(
                store, org_id, inv_id, status="running", owner_user_id=investigation["owner_id"],
                started_by="human" if investigation["trigger_class"] == "human" else "alert",
            )
            row["session_id"] = session["id"]
            conn.execute(
                """UPDATE investigation_start_requests SET session_id = %s
                   WHERE org_id = %s AND investigation_id = %s""",
                (session["id"], org_id, inv_id),
            )
        ciphertext = row.pop("intent_ciphertext")
        if ciphertext is not None:
            row.update(store.crypto.decrypt_json(org_id, PURPOSE_START_INTENT, inv_id, bytes(ciphertext)))
        return {**row, "session_id": str(row["session_id"])}


def mark_dispatched(store, org_id, investigation_id):
    with store.connection() as conn:
        conn.execute(
            """UPDATE investigation_start_requests SET dispatched_at = now(), question = '', alert_route = '{}', intent_ciphertext = NULL
               WHERE org_id = %s AND investigation_id = %s AND dispatched_at IS NULL""",
            (org_id, investigation_id),
        )


def retry_start(store, org_id, investigation_id, *, capacity=False):
    with store.connection() as conn:
        conn.execute("""UPDATE investigation_start_requests SET attempts = attempts + %s,
                           retry_after = now() + LEAST(60, power(2, least(attempts + 1, 6))) * interval '1 second'
                        WHERE org_id = %s AND investigation_id = %s AND dispatched_at IS NULL""",
                     (int(not capacity), org_id, investigation_id))
