"""Repository functions for M07-02 parallel hypothesis test child runs."""

from __future__ import annotations

import copy
import uuid
from datetime import datetime

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid
from .workflows import current_step_run_id

TEST_RUN_STATUSES: tuple[str, ...] = ("running", "done", "failed", "cancelled")


def _validate_status(status: str) -> str:
    if not isinstance(status, str) or status not in TEST_RUN_STATUSES:
        raise ValueError(f"invalid hypothesis_test_run status: {status!r}")
    return status


def _norm_test_run(row: dict) -> dict:
    return {
        "child_run_id": str(row["child_run_id"]),
        "org_id": str(row["org_id"]),
        "parent_investigation_id": str(row["parent_investigation_id"]),
        "hypothesis_id": str(row["hypothesis_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "workflow_id": str(row["workflow_id"]),
        "role": str(row.get("role") or "investigator"),
        "round": int(row.get("round") or 1),
        "status": str(row["status"]),
        "data_scope": copy.deepcopy(row["data_scope"]) if row.get("data_scope") is not None else [],
        "data_sources": copy.deepcopy(row["data_sources"]) if row.get("data_sources") is not None else {},
        "result": copy.deepcopy(row["result"]) if row.get("result") is not None else None,
        "error": row.get("error"),
        "started_at": row["started_at"],
        "finished_at": row.get("finished_at"),
    }


def create_test_run(
    store,
    org_id: str,
    *,
    parent_investigation_id: str,
    hypothesis_id: str,
    workflow_id: str,
    role: str = "investigator",
    round_num: int = 1,
    data_scope: list[str] | tuple[str, ...] | None = None,
    data_sources: dict | None = None,
    step_run_id: str | None = None,
    child_run_id: str | None = None,
    started_at: datetime | None = None,
) -> dict:
    """Insert a running child hypothesis test row and return it."""
    if round_num < 1:
        raise ValueError("round_num must be >= 1")
    cid = str(child_run_id or uuid.uuid4())
    effective_step_run_id = step_run_id if step_run_id is not None else current_step_run_id()
    scope_val = list(data_scope) if data_scope is not None else []
    sources_val = copy.deepcopy(data_sources) if data_sources is not None else {}
    ts = started_at or now_utc()

    if store.is_memory:
        with store.db.lock:
            row = {
                "child_run_id": cid,
                "org_id": org_id,
                "parent_investigation_id": parent_investigation_id,
                "hypothesis_id": hypothesis_id,
                "step_run_id": effective_step_run_id,
                "workflow_id": workflow_id,
                "role": role,
                "round": int(round_num),
                "status": "running",
                "data_scope": scope_val,
                "data_sources": sources_val,
                "result": None,
                "error": None,
                "started_at": ts,
                "finished_at": None,
            }
            store.db.hypothesis_test_runs[cid] = row
            return _norm_test_run(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO hypothesis_test_runs (
                child_run_id, org_id, parent_investigation_id, hypothesis_id,
                step_run_id, workflow_id, role, round, status,
                data_scope, data_sources, started_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'running', %s, %s, %s)
            RETURNING child_run_id, org_id, parent_investigation_id, hypothesis_id,
                      step_run_id, workflow_id, role, round, status,
                      data_scope, data_sources, result, error, started_at, finished_at
            """,
            (
                cid,
                org_id,
                parent_investigation_id,
                hypothesis_id,
                effective_step_run_id,
                workflow_id,
                role,
                int(round_num),
                Jsonb(scope_val),
                Jsonb(sources_val),
                ts,
            ),
        ).fetchone()
    return _norm_test_run(row)


def finish_test_run(
    store,
    org_id: str,
    child_run_id: str,
    *,
    status: str,
    result: dict | None = None,
    data_sources: dict | None = None,
    error: str | None = None,
    finished_at: datetime | None = None,
) -> dict | None:
    """Mark a child hypothesis test run as done or failed."""
    status_val = _validate_status(status)
    ts = finished_at or now_utc()
    res_val = copy.deepcopy(result) if result is not None else None
    sources_val = copy.deepcopy(data_sources) if data_sources is not None else None

    if store.is_memory:
        with store.db.lock:
            row = store.db.hypothesis_test_runs.get(child_run_id)
            if not row or row["org_id"] != org_id:
                return None
            row["status"] = status_val
            row["result"] = res_val
            if sources_val is not None:
                row["data_sources"] = sources_val
            row["error"] = error
            row["finished_at"] = ts
            return _norm_test_run(row)

    with store.connection() as conn:
        if sources_val is not None:
            row = conn.execute(
                """
                UPDATE hypothesis_test_runs
                SET status = %s,
                    result = %s,
                    data_sources = %s,
                    error = %s,
                    finished_at = %s
                WHERE org_id = %s AND child_run_id = %s
                RETURNING child_run_id, org_id, parent_investigation_id, hypothesis_id,
                          step_run_id, workflow_id, role, round, status,
                          data_scope, data_sources, result, error, started_at, finished_at
                """,
                (
                    status_val,
                    Jsonb(res_val) if res_val is not None else None,
                    Jsonb(sources_val),
                    error,
                    ts,
                    org_id,
                    child_run_id,
                ),
            ).fetchone()
        else:
            row = conn.execute(
                """
                UPDATE hypothesis_test_runs
                SET status = %s,
                    result = %s,
                    error = %s,
                    finished_at = %s
                WHERE org_id = %s AND child_run_id = %s
                RETURNING child_run_id, org_id, parent_investigation_id, hypothesis_id,
                          step_run_id, workflow_id, role, round, status,
                          data_scope, data_sources, result, error, started_at, finished_at
                """,
                (
                    status_val,
                    Jsonb(res_val) if res_val is not None else None,
                    error,
                    ts,
                    org_id,
                    child_run_id,
                ),
            ).fetchone()
    return _norm_test_run(row) if row else None


def get_test_run(store, org_id: str, child_run_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.hypothesis_test_runs.get(child_run_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_test_run(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT child_run_id, org_id, parent_investigation_id, hypothesis_id,
                   step_run_id, workflow_id, role, round, status,
                   data_scope, data_sources, result, error, started_at, finished_at
            FROM hypothesis_test_runs
            WHERE org_id = %s AND child_run_id = %s
            """,
            (org_id, child_run_id),
        ).fetchone()
    return _norm_test_run(row) if row else None


def list_test_runs(
    store,
    org_id: str,
    *,
    parent_investigation_id: str | None = None,
    hypothesis_id: str | None = None,
    round_num: int | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                r for r in store.db.hypothesis_test_runs.values()
                if r["org_id"] == org_id
                and (parent_investigation_id is None or r["parent_investigation_id"] == parent_investigation_id)
                and (hypothesis_id is None or r["hypothesis_id"] == hypothesis_id)
                and (round_num is None or int(r["round"]) == int(round_num))
            ]
            rows.sort(key=lambda r: (r["round"], r["started_at"], r["child_run_id"]))
            return [_norm_test_run(r) for r in rows]

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if parent_investigation_id is not None:
        clauses.append("parent_investigation_id = %s")
        params.append(parent_investigation_id)
    if hypothesis_id is not None:
        clauses.append("hypothesis_id = %s")
        params.append(hypothesis_id)
    if round_num is not None:
        clauses.append("round = %s")
        params.append(int(round_num))
    where = " AND ".join(clauses)
    with store.connection() as conn:
        rows = conn.execute(
            f"""
            SELECT child_run_id, org_id, parent_investigation_id, hypothesis_id,
                   step_run_id, workflow_id, role, round, status,
                   data_scope, data_sources, result, error, started_at, finished_at
            FROM hypothesis_test_runs
            WHERE {where}
            ORDER BY round ASC, started_at ASC, child_run_id ASC
            """,
            tuple(params),
        ).fetchall()
    return [_norm_test_run(r) for r in rows]
