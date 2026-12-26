"""Repository functions for M01-04 background tasks and the judge button's guards."""

from __future__ import annotations

import copy
import uuid
from collections.abc import Iterable
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid

TASK_KINDS: tuple[str, ...] = ("verify", "runbook", "judge_timer", "alert_poll")
TASK_STATES: tuple[str, ...] = ("queued", "running", "standby", "done", "failed")
TERMINAL_STATES: frozenset[str] = frozenset({"done", "failed"})
OPEN_STATES: tuple[str, ...] = ("queued", "running", "standby")
TASK_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"running", "standby", "failed"}),
    "standby": frozenset({"running", "done", "failed"}),
    "running": frozenset({"standby", "done", "failed"}),
    "done": frozenset(),
    "failed": frozenset(),
}

_TASK_NAMESPACE = uuid.UUID("5b0f3c52-6c0e-4b57-9d0c-0f7f7b5d0104")
_COLUMNS = (
    "id, org_id, investigation_id, workflow_id, kind, state, sandbox_volume, agent_session_id, "
    "memory_ref, wake_at, payload, error, created_at, updated_at"
)


def task_id_for(org_id: str, kind: str, key: str) -> str:
    """The same (org, kind, key) always names the same task, so a retried step never makes a second one."""
    return str(uuid.uuid5(_TASK_NAMESPACE, f"{org_id}:{kind}:{key}"))


def _norm_task(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str_uuid(row["investigation_id"]),
        "workflow_id": row["workflow_id"],
        "kind": row["kind"],
        "state": row["state"],
        "sandbox_volume": row["sandbox_volume"],
        "agent_session_id": row["agent_session_id"],
        "memory_ref": row["memory_ref"],
        "wake_at": row["wake_at"],
        "payload": copy.deepcopy(row["payload"]) if row["payload"] else {},
        "error": row["error"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_task(
    store,
    org_id: str,
    *,
    task_id: str,
    kind: str,
    state: str = "queued",
    investigation_id: str | None = None,
    workflow_id: str | None = None,
    sandbox_volume: str | None = None,
    agent_session_id: str | None = None,
    wake_at: datetime | None = None,
    payload: dict | None = None,
) -> dict:
    """Insert the task, or return the one that already has this id."""
    if kind not in TASK_KINDS:
        raise ValueError(f"unknown task kind: {kind!r}")
    if state not in TASK_STATES:
        raise ValueError(f"unknown task state: {state!r}")
    memory_ref = f"ledger_entries:{investigation_id}" if investigation_id else None
    if store.is_memory:
        with store.db.lock:
            row = store.db.tasks.get(task_id)
            if row is None:
                ts = now_utc()
                row = store.db.tasks[task_id] = {
                    "id": task_id, "org_id": org_id, "investigation_id": investigation_id,
                    "workflow_id": workflow_id, "kind": kind, "state": state,
                    "sandbox_volume": sandbox_volume, "agent_session_id": agent_session_id,
                    "memory_ref": memory_ref, "wake_at": wake_at,
                    "payload": copy.deepcopy(payload or {}), "error": None,
                    "created_at": ts, "updated_at": ts,
                }
            return _norm_task(row)
    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO tasks (id, org_id, investigation_id, workflow_id, kind, state,
                               sandbox_volume, agent_session_id, memory_ref, wake_at, payload)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (task_id, org_id, investigation_id, workflow_id, kind, state,
             sandbox_volume, agent_session_id, memory_ref, wake_at, Jsonb(payload or {})),
        )
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE org_id = %s AND id = %s", (org_id, task_id)
        ).fetchone()
    return _norm_task(row)


def get_task(store, org_id: str, task_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.tasks.get(task_id)
            return _norm_task(row) if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE org_id = %s AND id = %s", (org_id, task_id)
        ).fetchone()
    return _norm_task(row) if row else None


def list_tasks(
    store,
    org_id: str,
    *,
    states: Iterable[str] | None = None,
    kind: str | None = None,
    investigation_id: str | None = None,
) -> list[dict]:
    wanted = list(states) if states is not None else None
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_task(r) for r in store.db.tasks.values()
                if r["org_id"] == org_id
                and (wanted is None or r["state"] in wanted)
                and (kind is None or r["kind"] == kind)
                and (investigation_id is None or r["investigation_id"] == investigation_id)
            ]
        return sorted(rows, key=lambda r: r["created_at"])
    clauses, params = ["org_id = %s"], [org_id]
    if wanted is not None:
        clauses.append("state = ANY(%s)")
        params.append(wanted)
    if kind is not None:
        clauses.append("kind = %s")
        params.append(kind)
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM tasks WHERE {' AND '.join(clauses)} ORDER BY created_at", params
        ).fetchall()
    return [_norm_task(r) for r in rows]


def transition_task(
    store,
    org_id: str,
    task_id: str,
    to_state: str,
    *,
    workflow_id: str | None = None,
    payload: dict | None = None,
    error: str | None = None,
) -> dict | None:
    """Move the task to `to_state` when its current state allows it, atomically.

    None when it does not (another worker or click was first). `payload` is merged."""
    sources = [s for s, targets in TASK_TRANSITIONS.items() if to_state in targets]
    if not sources:
        raise ValueError(f"no transition leads to {to_state!r}")
    if store.is_memory:
        with store.db.lock:
            row = store.db.tasks.get(task_id)
            if not row or row["org_id"] != org_id or row["state"] not in sources:
                return None
            row["state"] = to_state
            row["workflow_id"] = workflow_id or row["workflow_id"]
            row["payload"].update(copy.deepcopy(payload or {}))
            row["error"] = error or row["error"]
            row["updated_at"] = now_utc()
            return _norm_task(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE tasks
            SET state = %s, workflow_id = COALESCE(%s, workflow_id), payload = payload || %s,
                error = COALESCE(%s, error), updated_at = now()
            WHERE org_id = %s AND id = %s AND state = ANY(%s)
            RETURNING {_COLUMNS}
            """,
            (to_state, workflow_id, Jsonb(payload or {}), error, org_id, task_id, sources),
        ).fetchone()
    return _norm_task(row) if row else None


def set_workflow(store, org_id: str, task_id: str, workflow_id: str) -> None:
    """Record the workflow that holds an open task now."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.tasks.get(task_id)
            if row and row["org_id"] == org_id and row["state"] in OPEN_STATES:
                row["workflow_id"], row["updated_at"] = workflow_id, now_utc()
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE tasks SET workflow_id = %s, updated_at = now() "
            "WHERE org_id = %s AND id = %s AND state = ANY(%s)",
            (workflow_id, org_id, task_id, list(OPEN_STATES)),
        )


def set_agent_session(store, org_id: str, investigation_id: str, agent_session_id: str) -> None:
    """Point the open tasks of an investigation at its current agent session."""
    if store.is_memory:
        with store.db.lock:
            for row in store.db.tasks.values():
                if (row["org_id"], row["investigation_id"]) == (org_id, investigation_id) \
                        and row["state"] in OPEN_STATES:
                    row["agent_session_id"], row["updated_at"] = agent_session_id, now_utc()
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE tasks SET agent_session_id = %s, updated_at = now() "
            "WHERE org_id = %s AND investigation_id = %s AND state = ANY(%s)",
            (agent_session_id, org_id, investigation_id, list(OPEN_STATES)),
        )


def alert_poll_task_id(org_id: str, connection_id: str) -> str:
    """Deterministic task id for one pull alert connection's recurring poll job."""
    return task_id_for(org_id, "alert_poll", str(connection_id))


def upsert_alert_poll_task(
    store,
    org_id: str,
    connection_id: str,
    *,
    wake_at: datetime,
    payload: dict | None = None,
) -> dict:
    """Create or refresh the recurring standby task for one pull connection."""
    task_id = alert_poll_task_id(org_id, connection_id)
    body = {"connection_id": str(connection_id), **copy.deepcopy(payload or {})}
    if store.is_memory:
        with store.db.lock:
            ts = now_utc()
            row = store.db.tasks.get(task_id)
            if row is None:
                row = store.db.tasks[task_id] = {
                    "id": task_id, "org_id": org_id, "investigation_id": None,
                    "workflow_id": None, "kind": "alert_poll", "state": "standby",
                    "sandbox_volume": None, "agent_session_id": None, "memory_ref": None,
                    "wake_at": wake_at, "payload": body, "error": None,
                    "created_at": ts, "updated_at": ts,
                }
            else:
                if row["state"] != "running":
                    row["state"] = "standby"
                    row["wake_at"] = wake_at
                row["payload"].update(body)
                row["error"] = None
                row["updated_at"] = ts
            return _norm_task(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO tasks (id, org_id, kind, state, wake_at, payload)
            VALUES (%s, %s, 'alert_poll', 'standby', %s, %s)
            ON CONFLICT (id) DO UPDATE SET
                state = CASE WHEN tasks.state = 'running' THEN tasks.state ELSE 'standby' END,
                wake_at = CASE WHEN tasks.state = 'running' THEN tasks.wake_at ELSE EXCLUDED.wake_at END,
                payload = tasks.payload || EXCLUDED.payload,
                error = NULL,
                updated_at = now()
            RETURNING {_COLUMNS}
            """,
            (task_id, org_id, wake_at, Jsonb(body)),
        ).fetchone()
    return _norm_task(row)


def reschedule_open_task(
    store,
    org_id: str,
    task_id: str,
    *,
    wake_at: datetime,
    payload: dict | None = None,
) -> dict | None:
    """Return a running/queued recurring task to standby at its next wake time."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.tasks.get(task_id)
            if not row or row["org_id"] != org_id or row["state"] not in OPEN_STATES:
                return None
            row["state"] = "standby"
            row["workflow_id"] = None
            row["wake_at"] = wake_at
            row["payload"].update(copy.deepcopy(payload or {}))
            row["error"] = None
            row["updated_at"] = now_utc()
            return _norm_task(row)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE tasks
            SET state = 'standby', workflow_id = NULL, wake_at = %s, payload = payload || %s,
                error = NULL, updated_at = now()
            WHERE org_id = %s AND id = %s AND state = ANY(%s)
            RETURNING {_COLUMNS}
            """,
            (wake_at, Jsonb(payload or {}), org_id, task_id, list(OPEN_STATES)),
        ).fetchone()
    return _norm_task(row) if row else None


# ---------- the judge button: guards, and the running incident as a judge_timer task ----------


def judge_task_id(org_id: str, run_id: str) -> str:
    return task_id_for(org_id, "judge_timer", run_id)


def load_judge_state(store, org_id: str) -> dict | None:
    """The guards with the running incident in `running`. None when nothing was ever saved."""
    if store.is_memory:
        with store.db.lock:
            guards = copy.deepcopy(store.db.judge_guards.get(org_id))
    else:
        with store.connection() as conn:
            row = conn.execute("SELECT guards FROM judge_guards WHERE org_id = %s", (org_id,)).fetchone()
        guards = row["guards"] if row else None
    if guards is None:
        return None
    if isinstance(guards, dict):
        open_runs = list_tasks(store, org_id, states=OPEN_STATES, kind="judge_timer")
        guards["running"] = open_runs[-1]["payload"].get("run") if open_runs else None
    return guards


def save_judge_state(store, org_id: str, state: dict, *, hang_s: float) -> list[str]:
    """Save the guards and the running incident's timer together. Returns the ids of timers that ended."""
    guards = {k: v for k, v in state.items() if k != "running"}
    run = state.get("running")
    run_task = judge_task_id(org_id, run["id"]) if run else None
    wake_at = datetime.fromtimestamp(float(run["started_at"]) + hang_s, timezone.utc) if run else None
    if store.is_memory:
        with store.db.lock:
            ts = now_utc()
            store.db.judge_guards[org_id] = copy.deepcopy(guards)
            ended = [
                r for r in store.db.tasks.values()
                if r["org_id"] == org_id and r["kind"] == "judge_timer"
                and r["state"] in OPEN_STATES and r["id"] != run_task
            ]
            for r in ended:
                r["state"], r["updated_at"] = "done", ts
            if run_task:
                row = store.db.tasks.setdefault(run_task, {
                    "id": run_task, "org_id": org_id, "investigation_id": None, "workflow_id": None,
                    "kind": "judge_timer", "state": "standby", "sandbox_volume": None,
                    "agent_session_id": None, "memory_ref": None, "wake_at": wake_at,
                    "payload": {}, "error": None, "created_at": ts, "updated_at": ts,
                })
                row["payload"], row["updated_at"] = {"run": copy.deepcopy(run)}, ts
            return [r["id"] for r in ended]
    with store.connection() as conn:  # one transaction: the guards never disagree with the timer
        conn.execute(
            """
            INSERT INTO judge_guards (org_id, guards) VALUES (%s, %s)
            ON CONFLICT (org_id) DO UPDATE SET guards = EXCLUDED.guards, updated_at = now()
            """,
            (org_id, Jsonb(guards)),
        )
        ended_rows = conn.execute(
            """
            UPDATE tasks SET state = 'done', updated_at = now()
            WHERE org_id = %s AND kind = 'judge_timer' AND state = ANY(%s) AND id IS DISTINCT FROM %s::uuid
            RETURNING id
            """,
            (org_id, list(OPEN_STATES), run_task),
        ).fetchall()
        if run_task:
            conn.execute(
                """
                INSERT INTO tasks (id, org_id, kind, state, wake_at, payload)
                VALUES (%s, %s, 'judge_timer', 'standby', %s, %s)
                ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, updated_at = now()
                """,
                (run_task, org_id, wake_at, Jsonb({"run": run})),
            )
    return [str(r["id"]) for r in ended_rows]


def reset_judge_state(store, org_id: str) -> None:
    """Forget the guards and end every open judge timer (test and demo setup)."""
    if store.is_memory:
        with store.db.lock:
            store.db.judge_guards.pop(org_id, None)
            for r in store.db.tasks.values():
                if r["org_id"] == org_id and r["kind"] == "judge_timer" and r["state"] in OPEN_STATES:
                    r["state"], r["updated_at"] = "done", now_utc()
        return
    with store.connection() as conn:
        conn.execute("DELETE FROM judge_guards WHERE org_id = %s", (org_id,))
        conn.execute(
            "UPDATE tasks SET state = 'done', updated_at = now() "
            "WHERE org_id = %s AND kind = 'judge_timer' AND state = ANY(%s)",
            (org_id, list(OPEN_STATES)),
        )
