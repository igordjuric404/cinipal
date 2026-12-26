"""Repository functions for M01-02 durable workflow step runs, action dispatches, and investigation leases."""

from __future__ import annotations

import contextlib
import contextvars
import copy
import uuid
from datetime import datetime, timedelta

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid

STEP_STATUSES: tuple[str, ...] = ("running", "done", "failed", "cleared")
DISPATCH_STATUSES: tuple[str, ...] = ("dispatched", "succeeded", "failed", "unknown")

_CURRENT_STEP_RUN_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "cinipal_current_step_run_id", default=None
)


def current_step_run_id() -> str | None:
    """Return the active durable step_run_id for this execution context, if any."""
    return _CURRENT_STEP_RUN_ID.get()


@contextlib.contextmanager
def step_run_context(step_run_id: str | None):
    """Bind `step_run_id` into contextvars so events/ledger/proposals inherit it."""
    token = _CURRENT_STEP_RUN_ID.set(step_run_id)
    try:
        yield step_run_id
    finally:
        _CURRENT_STEP_RUN_ID.reset(token)


class StaleWorkerError(RuntimeError):
    """Raised when a worker whose investigation lease was superseded tries to write or dispatch."""


def _norm_step_run(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "workflow_id": row["workflow_id"],
        "step_name": row["step_name"],
        "attempt": int(row["attempt"]),
        "status": row["status"],
        "worker_id": row["worker_id"],
        "container_name": row.get("container_name"),
        "is_safe": bool(row["is_safe"]),
        "result": copy.deepcopy(row["result"]) if row.get("result") is not None else None,
        "error": row.get("error"),
        "started_at": row["started_at"],
        "finished_at": row.get("finished_at"),
    }


def _norm_dispatch(row: dict) -> dict:
    return {
        "action_id": row["action_id"],
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "workflow_id": row["workflow_id"],
        "step_run_id": str_uuid(row.get("step_run_id")),
        "worker_id": row["worker_id"],
        "lease_epoch": int(row["lease_epoch"]),
        "status": row["status"],
        "http_status": row.get("http_status"),
        "response_hash": row.get("response_hash"),
        "request_not_sent": row.get("request_not_sent", False),
        "outcome_detail": row.get("outcome_detail"),
        "dispatched_at": row["dispatched_at"],
        "recorded_at": row.get("recorded_at"),
    }


def _norm_lease(row: dict) -> dict:
    return {
        "investigation_id": str(row["investigation_id"]),
        "org_id": str(row["org_id"]),
        "worker_id": row["worker_id"],
        "workflow_id": row["workflow_id"],
        "lease_epoch": int(row["lease_epoch"]),
        "leased_at": row["leased_at"],
        "expires_at": row["expires_at"],
    }


# ---------- investigation leases (concurrency + stale-worker fencing) ----------


def acquire_investigation_lease(
    store,
    org_id: str,
    investigation_id: str,
    *,
    worker_id: str,
    workflow_id: str,
    ttl_seconds: float = 60.0,
    now: datetime | None = None,
) -> dict | None:
    """Acquire or renew the exclusive lease for `investigation_id`.

    Returns the lease dict (with `lease_epoch`) if acquired, or None if held by another live worker.
    """
    ts = now or now_utc()
    expires = ts + timedelta(seconds=ttl_seconds)

    if store.is_memory:
        with store.db.lock:
            existing = store.db.investigation_leases.get(investigation_id)
            if existing is not None:
                if existing["org_id"] != org_id:
                    return None
                if existing["worker_id"] == worker_id and existing["expires_at"] > ts:
                    existing["workflow_id"] = workflow_id
                    existing["leased_at"] = ts
                    existing["expires_at"] = expires
                    return _norm_lease(existing)
                if existing["expires_at"] > ts:
                    return None
                next_epoch = int(existing["lease_epoch"]) + 1
            else:
                next_epoch = 1
            row = {
                "investigation_id": investigation_id,
                "org_id": org_id,
                "worker_id": worker_id,
                "workflow_id": workflow_id,
                "lease_epoch": next_epoch,
                "leased_at": ts,
                "expires_at": expires,
            }
            store.db.investigation_leases[investigation_id] = row
            return _norm_lease(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigation_leases (
                investigation_id, org_id, worker_id, workflow_id, lease_epoch, leased_at, expires_at
            )
            VALUES (%s, %s, %s, %s, 1, %s, %s)
            ON CONFLICT (investigation_id) DO UPDATE
            SET worker_id = EXCLUDED.worker_id,
                workflow_id = EXCLUDED.workflow_id,
                lease_epoch = CASE
                    WHEN investigation_leases.worker_id = EXCLUDED.worker_id
                         AND investigation_leases.expires_at > %s
                    THEN investigation_leases.lease_epoch
                    ELSE investigation_leases.lease_epoch + 1
                END,
                leased_at = EXCLUDED.leased_at,
                expires_at = EXCLUDED.expires_at
            WHERE investigation_leases.org_id = EXCLUDED.org_id
              AND (
                  investigation_leases.worker_id = EXCLUDED.worker_id
                  OR investigation_leases.expires_at <= %s
              )
            RETURNING investigation_id, org_id, worker_id, workflow_id, lease_epoch, leased_at, expires_at
            """,
            (investigation_id, org_id, worker_id, workflow_id, ts, expires, ts, ts),
        ).fetchone()
    return _norm_lease(row) if row else None


def release_investigation_lease(
    store,
    org_id: str,
    investigation_id: str,
    *,
    worker_id: str,
    lease_epoch: int,
) -> bool:
    if store.is_memory:
        with store.db.lock:
            existing = store.db.investigation_leases.get(investigation_id)
            if (
                existing is None
                or existing["org_id"] != org_id
                or existing["worker_id"] != worker_id
                or int(existing["lease_epoch"]) != int(lease_epoch)
            ):
                return False
            existing["expires_at"] = now_utc()
            return True

    with store.connection() as conn:
        cur = conn.execute(
            """
            UPDATE investigation_leases SET expires_at = LEAST(expires_at, now())
            WHERE org_id = %s AND investigation_id = %s AND worker_id = %s AND lease_epoch = %s
            """,
            (org_id, investigation_id, worker_id, lease_epoch),
        )
    return cur.rowcount > 0


def get_investigation_lease(store, org_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigation_leases.get(investigation_id)
            if row is None or row["org_id"] != org_id:
                return None
            return _norm_lease(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT investigation_id, org_id, worker_id, workflow_id, lease_epoch, leased_at, expires_at
            FROM investigation_leases
            WHERE org_id = %s AND investigation_id = %s
            """,
            (org_id, investigation_id),
        ).fetchone()
    return _norm_lease(row) if row else None


def _check_lease_in_memory(
    db,
    org_id: str,
    investigation_id: str,
    worker_id: str | None,
    lease_epoch: int | None,
    ts: datetime,
) -> None:
    if lease_epoch is None:
        return
    lease = db.investigation_leases.get(investigation_id)
    if (
        lease is None
        or lease["org_id"] != org_id
        or (worker_id is not None and lease["worker_id"] != worker_id)
        or int(lease["lease_epoch"]) != int(lease_epoch)
        or lease["expires_at"] <= ts
    ):
        raise StaleWorkerError(
            f"worker {worker_id!r} (epoch {lease_epoch}) does not hold active lease for {investigation_id}"
        )


def _check_lease_in_tx(
    conn,
    org_id: str,
    investigation_id: str,
    worker_id: str | None,
    lease_epoch: int | None,
    ts: datetime,
    *,
    exclusive: bool = False,
) -> None:
    if lease_epoch is None:
        return
    row = conn.execute(
        """
        SELECT worker_id, lease_epoch, expires_at
        FROM investigation_leases
        WHERE org_id = %s AND investigation_id = %s
        """ + ("FOR UPDATE" if exclusive else "FOR SHARE"),
        (org_id, investigation_id),
    ).fetchone()
    if (
        row is None
        or (worker_id is not None and row["worker_id"] != worker_id)
        or int(row["lease_epoch"]) != int(lease_epoch)
        or row["expires_at"] <= ts
    ):
        raise StaleWorkerError(
            f"worker {worker_id!r} (epoch {lease_epoch}) does not hold active lease for {investigation_id}"
        )


def assert_lease_held(
    store,
    org_id: str,
    investigation_id: str,
    *,
    worker_id: str,
    lease_epoch: int,
    now: datetime | None = None,
) -> None:
    ts = now or now_utc()
    if store.is_memory:
        with store.db.lock:
            _check_lease_in_memory(store.db, org_id, investigation_id, worker_id, lease_epoch, ts)
            return
    with store.connection() as conn:
        _check_lease_in_tx(conn, org_id, investigation_id, worker_id, lease_epoch, ts)


# ---------- step_runs & clear-before-retry (REQ-ENG-130) ----------


def _clear_rows_in_memory(db, org_id: str, step_run_ids: set[str]) -> dict[str, int]:
    """Delete rows from events, ledger_entries, proposals, and evidence for `step_run_ids`.
    Never deletes from action_dispatches or audit_events."""
    if not step_run_ids:
        return {"events": 0, "ledger_entries": 0, "proposals": 0, "evidence": 0}
    ev_before = len(db.events)
    db.events = [
        r for r in db.events
        if not (r["org_id"] == org_id and r.get("step_run_id") in step_run_ids)
    ]
    ev_deleted = ev_before - len(db.events)

    led_before = len(db.ledger_entries)
    db.ledger_entries = [
        r for r in db.ledger_entries
        if not (r["org_id"] == org_id and r.get("step_run_id") in step_run_ids)
    ]
    led_deleted = led_before - len(db.ledger_entries)

    prop_ids = [
        pid for pid, r in db.proposals.items()
        if r["org_id"] == org_id and r.get("step_run_id") in step_run_ids
    ]
    for pid in prop_ids:
        del db.proposals[pid]

    evid_ids = [
        eid for eid, r in db.evidence.items()
        if r["org_id"] == org_id and r.get("step_run_id") in step_run_ids
    ]
    for eid in evid_ids:
        del db.evidence[eid]
        db.evidence_replay_payloads.pop(eid, None)

    return {
        "events": ev_deleted,
        "ledger_entries": led_deleted,
        "proposals": len(prop_ids),
        "evidence": len(evid_ids),
    }


def _clear_rows_in_tx(conn, org_id: str, step_run_ids: list[str]) -> dict[str, int]:
    """Delete rows from events, ledger_entries, proposals, and evidence for `step_run_ids`.
    Never deletes from action_dispatches or audit_events."""
    if not step_run_ids:
        return {"events": 0, "ledger_entries": 0, "proposals": 0, "evidence": 0}
    ev_del = conn.execute(
        "DELETE FROM events WHERE org_id = %s AND step_run_id = ANY(%s::uuid[])",
        (org_id, step_run_ids),
    ).rowcount
    led_del = conn.execute(
        "DELETE FROM ledger_entries WHERE org_id = %s AND step_run_id = ANY(%s::uuid[])",
        (org_id, step_run_ids),
    ).rowcount
    prop_del = conn.execute(
        "DELETE FROM approval_requests WHERE org_id = %s AND step_run_id = ANY(%s::uuid[])",
        (org_id, step_run_ids),
    ).rowcount
    evid_del = conn.execute(
        "DELETE FROM evidence WHERE org_id = %s AND step_run_id = ANY(%s::uuid[])",
        (org_id, step_run_ids),
    ).rowcount
    return {
        "events": int(ev_del),
        "ledger_entries": int(led_del),
        "proposals": int(prop_del),
        "evidence": int(evid_del),
    }


def begin_step_run(
    store,
    org_id: str,
    investigation_id: str,
    *,
    workflow_id: str,
    step_name: str,
    worker_id: str = "",
    container_name: str | None = None,
    is_safe: bool = True,
    lease_epoch: int | None = None,
    clear_prior_failed: bool = True,
    now: datetime | None = None,
) -> dict:
    """Start a new `step_runs` attempt.

    When `is_safe` and `clear_prior_failed` are True, any prior non-done attempts for
    `(org_id, workflow_id, step_name)` have their written rows in `events`, `ledger_entries`,
    `proposals`, and `evidence` deleted in the SAME transaction as inserting the new `step_runs` row
    (REQ-ENG-130). Action dispatch rows are never deleted.
    """
    ts = now or now_utc()
    step_run_id = str(uuid.uuid4())

    if store.is_memory:
        with store.db.lock:
            _check_lease_in_memory(store.db, org_id, investigation_id, worker_id, lease_epoch, ts)
            prior = [
                r for r in store.db.step_runs.values()
                if r["org_id"] == org_id
                and r["workflow_id"] == workflow_id
                and r["step_name"] == step_name
            ]
            next_attempt = max((int(r["attempt"]) for r in prior), default=0) + 1
            to_clear = [
                r for r in prior
                if r["status"] in ("failed", "running") and r["is_safe"]
            ] if (is_safe and clear_prior_failed) else []
            clear_ids = {r["id"] for r in to_clear}
            cleared_counts = _clear_rows_in_memory(store.db, org_id, clear_ids)
            for r in to_clear:
                r["status"] = "cleared"
                if r.get("finished_at") is None:
                    r["finished_at"] = ts
            row = {
                "id": step_run_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "workflow_id": workflow_id,
                "step_name": step_name,
                "attempt": next_attempt,
                "status": "running",
                "worker_id": worker_id,
                "container_name": container_name,
                "is_safe": bool(is_safe),
                "result": None,
                "error": None,
                "started_at": ts,
                "finished_at": None,
            }
            store.db.step_runs[step_run_id] = row
            out = _norm_step_run(row)
            out["cleared_step_run_ids"] = sorted(clear_ids)
            out["cleared_counts"] = cleared_counts
            return out

    with store.connection() as conn:
        with conn.transaction():
            _check_lease_in_tx(conn, org_id, investigation_id, worker_id, lease_epoch, ts)
            prior_rows = conn.execute(
                """
                SELECT id, attempt, status, is_safe
                FROM step_runs
                WHERE org_id = %s AND workflow_id = %s AND step_name = %s
                FOR UPDATE
                """,
                (org_id, workflow_id, step_name),
            ).fetchall()
            next_attempt = max((int(r["attempt"]) for r in prior_rows), default=0) + 1
            clear_ids = (
                [str(r["id"]) for r in prior_rows if r["status"] in ("failed", "running") and r["is_safe"]]
                if (is_safe and clear_prior_failed)
                else []
            )
            cleared_counts = _clear_rows_in_tx(conn, org_id, clear_ids)
            if clear_ids:
                conn.execute(
                    """
                    UPDATE step_runs
                    SET status = 'cleared',
                        finished_at = COALESCE(finished_at, %s)
                    WHERE org_id = %s AND id = ANY(%s::uuid[])
                    """,
                    (ts, org_id, clear_ids),
                )
            row = conn.execute(
                """
                INSERT INTO step_runs (
                    id, org_id, investigation_id, workflow_id, step_name, attempt,
                    status, worker_id, container_name, is_safe, started_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, 'running', %s, %s, %s, %s)
                RETURNING id, org_id, investigation_id, workflow_id, step_name, attempt,
                          status, worker_id, container_name, is_safe, result, error,
                          started_at, finished_at
                """,
                (
                    step_run_id,
                    org_id,
                    investigation_id,
                    workflow_id,
                    step_name,
                    next_attempt,
                    worker_id,
                    container_name,
                    bool(is_safe),
                    ts,
                ),
            ).fetchone()
    out = _norm_step_run(row)
    out["cleared_step_run_ids"] = sorted(clear_ids)
    out["cleared_counts"] = cleared_counts
    return out


def clear_step_run_rows(store, org_id: str, step_run_id: str) -> dict[str, int]:
    """Explicitly clear rows written by a safe `step_run_id` from events, ledger_entries,
    proposals, and evidence (never action_dispatches)."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.step_runs.get(step_run_id)
            if row is not None and row["org_id"] == org_id and not row["is_safe"]:
                raise ValueError(f"cannot clear rows for non-safe step_run {step_run_id}")
            counts = _clear_rows_in_memory(store.db, org_id, {step_run_id})
            if row is not None and row["org_id"] == org_id:
                row["status"] = "cleared"
                if row.get("finished_at") is None:
                    row["finished_at"] = now_utc()
            return counts

    with store.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                "SELECT is_safe FROM step_runs WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, step_run_id),
            ).fetchone()
            if row is not None and not row["is_safe"]:
                raise ValueError(f"cannot clear rows for non-safe step_run {step_run_id}")
            counts = _clear_rows_in_tx(conn, org_id, [step_run_id])
            conn.execute(
                """
                UPDATE step_runs
                SET status = 'cleared', finished_at = COALESCE(finished_at, %s)
                WHERE org_id = %s AND id = %s
                """,
                (now_utc(), org_id, step_run_id),
            )
    return counts


def complete_step_run(
    store,
    org_id: str,
    step_run_id: str,
    *,
    result: dict | None = None,
    worker_id: str | None = None,
    lease_epoch: int | None = None,
    now: datetime | None = None,
) -> dict:
    ts = now or now_utc()
    res_val = copy.deepcopy(result) if result is not None else {}

    if store.is_memory:
        with store.db.lock:
            row = store.db.step_runs.get(step_run_id)
            if row is None or row["org_id"] != org_id:
                raise KeyError(f"step_run not found: {step_run_id}")
            _check_lease_in_memory(
                store.db, org_id, row["investigation_id"], worker_id or row["worker_id"], lease_epoch, ts
            )
            row["status"] = "done"
            row["result"] = res_val
            row["finished_at"] = ts
            return _norm_step_run(row)

    with store.connection() as conn:
        with conn.transaction():
            existing = conn.execute(
                "SELECT investigation_id, worker_id FROM step_runs WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, step_run_id),
            ).fetchone()
            if existing is None:
                raise KeyError(f"step_run not found: {step_run_id}")
            _check_lease_in_tx(
                conn, org_id, str(existing["investigation_id"]), worker_id or existing["worker_id"], lease_epoch, ts
            )
            row = conn.execute(
                """
                UPDATE step_runs
                SET status = 'done', result = %s, finished_at = %s
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, investigation_id, workflow_id, step_name, attempt,
                          status, worker_id, container_name, is_safe, result, error,
                          started_at, finished_at
                """,
                (Jsonb(res_val), ts, org_id, step_run_id),
            ).fetchone()
    return _norm_step_run(row)


def fail_step_run(
    store,
    org_id: str,
    step_run_id: str,
    *,
    error: str = "",
    worker_id: str | None = None,
    lease_epoch: int | None = None,
    now: datetime | None = None,
) -> dict:
    ts = now or now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.step_runs.get(step_run_id)
            if row is None or row["org_id"] != org_id:
                raise KeyError(f"step_run not found: {step_run_id}")
            _check_lease_in_memory(
                store.db, org_id, row["investigation_id"], worker_id or row["worker_id"], lease_epoch, ts
            )
            row["status"] = "failed"
            row["error"] = error
            row["finished_at"] = ts
            return _norm_step_run(row)

    with store.connection() as conn:
        with conn.transaction():
            existing = conn.execute(
                "SELECT investigation_id, worker_id FROM step_runs WHERE org_id = %s AND id = %s FOR UPDATE",
                (org_id, step_run_id),
            ).fetchone()
            if existing is None:
                raise KeyError(f"step_run not found: {step_run_id}")
            _check_lease_in_tx(
                conn, org_id, str(existing["investigation_id"]), worker_id or existing["worker_id"], lease_epoch, ts
            )
            row = conn.execute(
                """
                UPDATE step_runs
                SET status = 'failed', error = %s, finished_at = %s
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, investigation_id, workflow_id, step_name, attempt,
                          status, worker_id, container_name, is_safe, result, error,
                          started_at, finished_at
                """,
                (error, ts, org_id, step_run_id),
            ).fetchone()
    return _norm_step_run(row)


def get_completed_step_run(
    store,
    org_id: str,
    workflow_id: str,
    step_name: str,
) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            matches = [
                r for r in store.db.step_runs.values()
                if r["org_id"] == org_id
                and r["workflow_id"] == workflow_id
                and r["step_name"] == step_name
                and r["status"] == "done"
            ]
            if not matches:
                return None
            matches.sort(key=lambda r: int(r["attempt"]), reverse=True)
            return _norm_step_run(matches[0])

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, workflow_id, step_name, attempt,
                   status, worker_id, container_name, is_safe, result, error,
                   started_at, finished_at
            FROM step_runs
            WHERE org_id = %s AND workflow_id = %s AND step_name = %s AND status = 'done'
            ORDER BY attempt DESC
            LIMIT 1
            """,
            (org_id, workflow_id, step_name),
        ).fetchone()
    return _norm_step_run(row) if row else None


def list_step_runs(
    store,
    org_id: str,
    *,
    investigation_id: str | None = None,
    workflow_id: str | None = None,
    step_name: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_step_run(r)
                for r in store.db.step_runs.values()
                if r["org_id"] == org_id
                and (investigation_id is None or r["investigation_id"] == investigation_id)
                and (workflow_id is None or r["workflow_id"] == workflow_id)
                and (step_name is None or r["step_name"] == step_name)
            ]
            rows.sort(key=lambda r: (r["started_at"], r["attempt"]))
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    if workflow_id is not None:
        clauses.append("workflow_id = %s")
        params.append(workflow_id)
    if step_name is not None:
        clauses.append("step_name = %s")
        params.append(step_name)
    sql = (
        "SELECT id, org_id, investigation_id, workflow_id, step_name, attempt, "
        "status, worker_id, container_name, is_safe, result, error, started_at, finished_at "
        f"FROM step_runs WHERE {' AND '.join(clauses)} ORDER BY started_at ASC, attempt ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_step_run(r) for r in rows]


def next_step_attempt(
    store,
    org_id: str,
    workflow_id: str,
    step_name: str,
) -> int:
    if store.is_memory:
        with store.db.lock:
            attempts = [
                int(r["attempt"])
                for r in store.db.step_runs.values()
                if r["org_id"] == org_id
                and r["workflow_id"] == workflow_id
                and r["step_name"] == step_name
            ]
            return max(attempts, default=0) + 1

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT COALESCE(MAX(attempt), 0) AS max_attempt
            FROM step_runs
            WHERE org_id = %s AND workflow_id = %s AND step_name = %s
            """,
            (org_id, workflow_id, step_name),
        ).fetchone()
    return int(row["max_attempt"]) + 1


# ---------- action_dispatches (D18 never-redispatch-an-unknown-write) ----------


def claim_action_dispatch(
    store,
    org_id: str,
    *,
    action_id: str,
    investigation_id: str,
    workflow_id: str,
    worker_id: str,
    step_run_id: str | None = None,
    lease_epoch: int | None = None,
    now: datetime | None = None,
) -> tuple[str, dict]:
    """Durably claim dispatch for an external write `action_id` before sending it (D18).

    Returns `(outcome, dispatch_row)` where `outcome` is one of:
      - `"claimed"`: first dispatch; caller may now send the external write.
      - `"unknown"`: a prior worker claimed dispatch and died without recording an outcome
        (or outcome was already unknown). Caller MUST NOT redispatch; hand off to reconciliation.
      - `"already_succeeded"`: prior write succeeded; caller MUST NOT redispatch.
      - `"already_failed"`: prior write definitively failed before leaving client; do not auto-retry.
    """
    ts = now or now_utc()

    if store.is_memory:
        with store.db.lock:
            _check_lease_in_memory(store.db, org_id, investigation_id, worker_id, lease_epoch, ts)
            existing = store.db.action_dispatches.get(action_id)
            if existing is not None:
                if existing["org_id"] != org_id:
                    raise KeyError(f"action_id {action_id!r} belongs to another org")
                st = existing["status"]
                if st == "dispatched":
                    if lease_epoch is not None and existing["lease_epoch"] == lease_epoch:
                        raise StaleWorkerError(f"action dispatch {action_id!r} is already in flight")
                    existing["status"] = "unknown"
                    existing["outcome_detail"] = "reconcile_required: prior dispatch has no recorded outcome"
                    existing["recorded_at"] = ts
                    return "unknown", _norm_dispatch(existing)
                if st == "unknown":
                    return "unknown", _norm_dispatch(existing)
                if st == "succeeded":
                    return "already_succeeded", _norm_dispatch(existing)
                return "already_failed", _norm_dispatch(existing)
            row = {
                "action_id": action_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "workflow_id": workflow_id,
                "step_run_id": step_run_id,
                "worker_id": worker_id,
                "lease_epoch": int(lease_epoch) if lease_epoch is not None else 1,
                "status": "dispatched",
                "http_status": None,
                "outcome_detail": None,
                "dispatched_at": ts,
                "recorded_at": None,
            }
            store.db.action_dispatches[action_id] = row
            return "claimed", _norm_dispatch(row)

    with store.connection() as conn:
        with conn.transaction():
            _check_lease_in_tx(conn, org_id, investigation_id, worker_id, lease_epoch, ts, exclusive=True)
            existing = conn.execute(
                """
                SELECT action_id, org_id, investigation_id, workflow_id, step_run_id,
                       worker_id, lease_epoch, status, http_status, outcome_detail, response_hash, request_not_sent,
                       dispatched_at, recorded_at
                FROM action_dispatches
                WHERE action_id = %s
                FOR UPDATE
                """,
                (action_id,),
            ).fetchone()
            if existing is not None:
                if str(existing["org_id"]) != org_id:
                    raise KeyError(f"action_id {action_id!r} belongs to another org")
                st = existing["status"]
                if st == "dispatched":
                    if lease_epoch is not None and existing["lease_epoch"] == lease_epoch:
                        raise StaleWorkerError(f"action dispatch {action_id!r} is already in flight")
                    updated = conn.execute(
                        """
                        UPDATE action_dispatches
                        SET status = 'unknown',
                            outcome_detail = 'reconcile_required: prior dispatch has no recorded outcome',
                            recorded_at = %s
                        WHERE action_id = %s AND org_id = %s
                        RETURNING action_id, org_id, investigation_id, workflow_id, step_run_id,
                                  worker_id, lease_epoch, status, http_status, outcome_detail, response_hash, request_not_sent,
                                  dispatched_at, recorded_at
                        """,
                        (ts, action_id, org_id),
                    ).fetchone()
                    return "unknown", _norm_dispatch(updated)
                if st == "unknown":
                    return "unknown", _norm_dispatch(existing)
                if st == "succeeded":
                    return "already_succeeded", _norm_dispatch(existing)
                return "already_failed", _norm_dispatch(existing)

            inserted = conn.execute(
                """
                INSERT INTO action_dispatches (
                    action_id, org_id, investigation_id, workflow_id, step_run_id,
                    worker_id, lease_epoch, status, dispatched_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'dispatched', %s)
                RETURNING action_id, org_id, investigation_id, workflow_id, step_run_id,
                          worker_id, lease_epoch, status, http_status, outcome_detail,
                          dispatched_at, recorded_at
                """,
                (
                    action_id,
                    org_id,
                    investigation_id,
                    workflow_id,
                    step_run_id,
                    worker_id,
                    int(lease_epoch) if lease_epoch is not None else 1,
                    ts,
                ),
            ).fetchone()
            return "claimed", _norm_dispatch(inserted)


def record_action_dispatch_outcome(
    store,
    org_id: str,
    action_id: str,
    *,
    status: str,
    http_status: int | None = None,
    response_hash: str | None = None,
    request_not_sent: bool = False,
    outcome_detail: str | None = None,
    worker_id: str | None = None,
    lease_epoch: int | None = None,
    now: datetime | None = None,
) -> dict:
    if status not in ("succeeded", "failed", "unknown"):
        raise ValueError(f"invalid action dispatch outcome status: {status!r}")
    ts = now or now_utc()

    if store.is_memory:
        with store.db.lock:
            row = store.db.action_dispatches.get(action_id)
            if row is None or row["org_id"] != org_id:
                raise KeyError(f"action_dispatch not found: {action_id}")
            _check_lease_in_memory(
                store.db, org_id, row["investigation_id"], worker_id or row["worker_id"], lease_epoch, ts
            )
            if row["status"] != "dispatched":
                return _norm_dispatch(row)
            row["status"] = status
            row["http_status"] = http_status
            row["response_hash"] = response_hash
            row["request_not_sent"] = request_not_sent
            row["outcome_detail"] = outcome_detail
            row["recorded_at"] = ts
            return _norm_dispatch(row)

    with store.connection() as conn:
        with conn.transaction():
            existing = conn.execute(
                "SELECT * FROM action_dispatches WHERE org_id = %s AND action_id = %s",
                (org_id, action_id),
            ).fetchone()
            if existing is None:
                raise KeyError(f"action_dispatch not found: {action_id}")
            _check_lease_in_tx(
                conn, org_id, str(existing["investigation_id"]), worker_id or existing["worker_id"], lease_epoch, ts
            )
            existing = conn.execute(
                "SELECT * FROM action_dispatches WHERE org_id = %s AND action_id = %s FOR UPDATE",
                (org_id, action_id),
            ).fetchone()
            if existing["status"] != "dispatched":
                return _norm_dispatch(existing)
            row = conn.execute(
                """
                UPDATE action_dispatches
                SET status = %s,
                    http_status = %s,
                    response_hash = %s,
                    request_not_sent = %s,
                    outcome_detail = %s,
                    recorded_at = %s
                WHERE org_id = %s AND action_id = %s
                RETURNING action_id, org_id, investigation_id, workflow_id, step_run_id,
                          worker_id, lease_epoch, status, http_status, outcome_detail, response_hash, request_not_sent,
                          dispatched_at, recorded_at
                """,
                (status, http_status, response_hash, request_not_sent, outcome_detail, ts, org_id, action_id),
            ).fetchone()
    return _norm_dispatch(row)


def get_action_dispatch(store, org_id: str, action_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.action_dispatches.get(action_id)
            if row is None or row["org_id"] != org_id:
                return None
            return _norm_dispatch(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT action_id, org_id, investigation_id, workflow_id, step_run_id,
                   worker_id, lease_epoch, status, http_status, outcome_detail, response_hash, request_not_sent,
                   dispatched_at, recorded_at
            FROM action_dispatches
            WHERE org_id = %s AND action_id = %s
            """,
            (org_id, action_id),
        ).fetchone()
    return _norm_dispatch(row) if row else None
