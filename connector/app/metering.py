"""Per-turn usage ledger, live token capture, billable-action mapping, and investigation unit counting (M12-03, M12-04)."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from .store import investigations as store_investigations
from .store import limits as store_limits
from .store.db import now_utc, str_uuid, to_iso

TRIGGER_CLASSES: tuple[str, ...] = store_investigations.TRIGGER_CLASSES
TRIGGER_SOURCES: tuple[str, ...] = store_investigations.TRIGGER_SOURCES
HUMAN_TRIGGER_SOURCES: frozenset[str] = frozenset({
    "slack_mention",
    "slack_dm",
    "web",
    "api_user",
    "judge",
})
AUTO_TRIGGER_SOURCES: frozenset[str] = frozenset({"alert", "schedule"})
WORKER_TRIGGER_SOURCES: frozenset[str] = frozenset({"worker"})


class DuplicateInvestigationUnitError(ValueError):
    """Raised when a second usage unit is recorded for the same investigation (REQ-VIS-092)."""

BILLABLE_ACTIONS: tuple[str, ...] = (
    "chat",
    "task",
    "investigation",
    "incident",
    "triage",
)

USAGE_STATUSES: tuple[str, ...] = (
    "running",
    "ok",
    "failed",
    "timeout",
)

COST_BASES: tuple[str, ...] = (
    "reported",
    "subscription",
)

# Maps every agent turn name (and direct action name) to one of the five billable actions.
TURN_TO_BILLABLE_ACTION: dict[str, str] = {
    "investigate": "investigation",
    "test": "investigation",
    "verifier": "investigation",
    "verify-findings": "investigation",
    "communicator": "task",
    "ask": "chat",
    "verify": "incident",
    "runbook": "task",
    "postmortem": "task",
    "postmortem_edit": "task",
    "review": "task",
    "schedule": "task",
    "triage": "triage",
    "chat": "chat",
    "task": "task",
    "investigation": "investigation",
    "incident": "incident",
}

_UNSET = object()


def billable_action_for_turn(turn: str) -> str:
    """Return the billable action for an agent turn name, or raise ValueError."""
    action = TURN_TO_BILLABLE_ACTION.get(turn)
    if action is None:
        raise ValueError(f"unknown turn for metering: {turn!r}")
    return action


def _non_neg_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, (int, float)):
        ival = int(value)
        return ival if ival >= 0 else default
    return default


def _opt_non_neg_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        ival = int(value)
        return ival if ival >= 0 else None
    return None


def _parse_usage_dict(usage: Any) -> dict[str, int]:
    if not isinstance(usage, dict):
        return {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_read_tokens": 0,
            "cache_write_tokens": 0,
        }
    return {
        "input_tokens": _non_neg_int(usage.get("input_tokens")),
        "output_tokens": _non_neg_int(usage.get("output_tokens")),
        "cache_read_tokens": _non_neg_int(
            usage.get("cache_read_input_tokens", usage.get("cache_read_tokens"))
        ),
        "cache_write_tokens": _non_neg_int(
            usage.get("cache_creation_input_tokens", usage.get("cache_write_tokens"))
        ),
    }


def _extract_model(obj: dict[str, Any]) -> str | None:
    model = obj.get("model")
    if isinstance(model, str) and model.strip():
        return model.strip()
    model_usage = obj.get("modelUsage")
    if isinstance(model_usage, dict):
        for key in model_usage:
            if isinstance(key, str) and key.strip():
                return key.strip()
    return None


def _parse_cost(obj: dict[str, Any]) -> tuple[float | None, str]:
    """Return (cost_usd, cost_basis).

    Missing cost (or 0.0 on subscription auth) is recorded as cost_usd=None with
    cost_basis='subscription' so subscription runs never display $0.00.
    """
    raw = obj.get("total_cost_usd")
    if raw is None and "cost_usd" in obj:
        raw = obj.get("cost_usd")
    if isinstance(raw, bool) or raw is None or not isinstance(raw, (int, float, Decimal)):
        return None, "subscription"
    val = float(raw)
    if val < 0:
        return None, "subscription"
    if val == 0.0 and obj.get("auth") == "subscription":
        return None, "subscription"
    return round(val, 6), "reported"


def classify_turn_status(res: dict[str, Any] | None) -> str:
    """Classify a finished turn's result dict into 'ok', 'timeout', or 'failed'."""
    if not isinstance(res, dict):
        return "failed"
    if res.get("type") == "result":
        if res.get("subtype") == "success" and not res.get("is_error"):
            return "ok"
        err = " ".join(str(x) for x in (res.get("errors") or [])) + " " + str(res.get("result") or "")
        if "timed out" in err.lower() or "timeout" in str(res.get("subtype") or "").lower():
            return "timeout"
        return "failed"
    if res.get("ok") is True:
        return "ok"
    if res.get("timed_out") is True:
        return "timeout"
    err = str(res.get("error") or "").lower()
    if "timed out" in err or "took longer than" in err:
        return "timeout"
    return "failed"


def parse_result_usage(
    obj: dict[str, Any],
    *,
    turn: str,
    org_id: str,
    investigation_id: str | None = None,
    incident_id: str = "",
    status: str | None = None,
) -> dict[str, Any]:
    """Parse a Claude result line or cinipal_result dict into a usage_events payload."""
    action = billable_action_for_turn(turn)
    tokens = _parse_usage_dict(obj.get("usage"))
    cost_usd, cost_basis = _parse_cost(obj)
    resolved_status = status if status is not None else classify_turn_status(obj)
    if resolved_status not in USAGE_STATUSES:
        raise ValueError(f"invalid usage status: {resolved_status!r}")
    return {
        "org_id": org_id,
        "investigation_id": investigation_id,
        "incident_id": incident_id,
        "turn": turn,
        "billable_action": action,
        "status": resolved_status,
        "input_tokens": tokens["input_tokens"],
        "output_tokens": tokens["output_tokens"],
        "cache_read_tokens": tokens["cache_read_tokens"],
        "cache_write_tokens": tokens["cache_write_tokens"],
        "num_turns": _non_neg_int(obj.get("num_turns")),
        "duration_ms": _opt_non_neg_int(obj.get("duration_ms")),
        "model": _extract_model(obj),
        "cost_usd": cost_usd,
        "cost_basis": cost_basis,
    }


def _norm_usage_row(row: dict[str, Any]) -> dict[str, Any]:
    cost_raw = row.get("cost_usd")
    cost_val = float(cost_raw) if cost_raw is not None else None
    return {
        "usage_id": str(row["usage_id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str_uuid(row.get("investigation_id")),
        "incident_id": row.get("incident_id") or "",
        "turn": row["turn"],
        "billable_action": row["billable_action"],
        "status": row["status"],
        "input_tokens": int(row["input_tokens"]),
        "output_tokens": int(row["output_tokens"]),
        "cache_read_tokens": int(row["cache_read_tokens"]),
        "cache_write_tokens": int(row["cache_write_tokens"]),
        "num_turns": int(row["num_turns"]),
        "duration_ms": int(row["duration_ms"]) if row.get("duration_ms") is not None else None,
        "model": row.get("model"),
        "cost_usd": cost_val,
        "cost_basis": row["cost_basis"],
        "created_at": to_iso(row["created_at"], timespec="milliseconds"),
        "updated_at": to_iso(row["updated_at"], timespec="milliseconds"),
    }


def create_usage_event(
    store,
    org_id: str,
    *,
    turn: str,
    investigation_id: str | None = None,
    incident_id: str = "",
    status: str = "running",
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    num_turns: int = 0,
    duration_ms: int | None = None,
    model: str | None = None,
    cost_usd: float | None = None,
    cost_basis: str = "subscription",
    usage_id: str | None = None,
) -> dict[str, Any]:
    action = billable_action_for_turn(turn)
    if status not in USAGE_STATUSES:
        raise ValueError(f"invalid usage status: {status!r}")
    if cost_basis not in COST_BASES:
        raise ValueError(f"invalid cost_basis: {cost_basis!r}")
    uid = usage_id or str(uuid.uuid4())
    now = now_utc()
    if store.is_memory:
        with store.db.lock:
            row = {
                "usage_id": uid,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "incident_id": incident_id,
                "turn": turn,
                "billable_action": action,
                "status": status,
                "input_tokens": int(input_tokens),
                "output_tokens": int(output_tokens),
                "cache_read_tokens": int(cache_read_tokens),
                "cache_write_tokens": int(cache_write_tokens),
                "num_turns": int(num_turns),
                "duration_ms": int(duration_ms) if duration_ms is not None else None,
                "model": model,
                "cost_usd": float(cost_usd) if cost_usd is not None else None,
                "cost_basis": cost_basis,
                "created_at": now,
                "updated_at": now,
            }
            store.db.usage_events[uid] = row
            return _norm_usage_row(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO usage_events (
                usage_id, org_id, investigation_id, incident_id, turn, billable_action,
                status, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                num_turns, duration_ms, model, cost_usd, cost_basis, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING usage_id, org_id, investigation_id, incident_id, turn, billable_action,
                      status, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                      num_turns, duration_ms, model, cost_usd, cost_basis, created_at, updated_at
            """,
            (
                uid, org_id, investigation_id, incident_id, turn, action,
                status, int(input_tokens), int(output_tokens), int(cache_read_tokens),
                int(cache_write_tokens), int(num_turns), duration_ms, model,
                cost_usd, cost_basis, now, now,
            ),
        ).fetchone()
    return _norm_usage_row(row)


def update_usage_event(
    store,
    org_id: str,
    usage_id: str,
    *,
    status: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cache_read_tokens: int | None = None,
    cache_write_tokens: int | None = None,
    num_turns: int | None = None,
    duration_ms: Any = _UNSET,
    model: Any = _UNSET,
    cost_usd: Any = _UNSET,
    cost_basis: str | None = None,
) -> dict[str, Any] | None:
    if status is not None and status not in USAGE_STATUSES:
        raise ValueError(f"invalid usage status: {status!r}")
    if cost_basis is not None and cost_basis not in COST_BASES:
        raise ValueError(f"invalid cost_basis: {cost_basis!r}")
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            row = store.db.usage_events.get(usage_id)
            if not row or row["org_id"] != org_id:
                return None
            if status is not None:
                row["status"] = status
            if input_tokens is not None:
                row["input_tokens"] = int(input_tokens)
            if output_tokens is not None:
                row["output_tokens"] = int(output_tokens)
            if cache_read_tokens is not None:
                row["cache_read_tokens"] = int(cache_read_tokens)
            if cache_write_tokens is not None:
                row["cache_write_tokens"] = int(cache_write_tokens)
            if num_turns is not None:
                row["num_turns"] = int(num_turns)
            if duration_ms is not _UNSET:
                row["duration_ms"] = int(duration_ms) if duration_ms is not None else None
            if model is not _UNSET:
                row["model"] = model
            if cost_usd is not _UNSET:
                row["cost_usd"] = float(cost_usd) if cost_usd is not None else None
            if cost_basis is not None:
                row["cost_basis"] = cost_basis
            row["updated_at"] = now
            return _norm_usage_row(row)

    sets: list[str] = ["updated_at = %s"]
    params: list[Any] = [now]
    if status is not None:
        sets.append("status = %s")
        params.append(status)
    if input_tokens is not None:
        sets.append("input_tokens = %s")
        params.append(int(input_tokens))
    if output_tokens is not None:
        sets.append("output_tokens = %s")
        params.append(int(output_tokens))
    if cache_read_tokens is not None:
        sets.append("cache_read_tokens = %s")
        params.append(int(cache_read_tokens))
    if cache_write_tokens is not None:
        sets.append("cache_write_tokens = %s")
        params.append(int(cache_write_tokens))
    if num_turns is not None:
        sets.append("num_turns = %s")
        params.append(int(num_turns))
    if duration_ms is not _UNSET:
        sets.append("duration_ms = %s")
        params.append(int(duration_ms) if duration_ms is not None else None)
    if model is not _UNSET:
        sets.append("model = %s")
        params.append(model)
    if cost_usd is not _UNSET:
        sets.append("cost_usd = %s")
        params.append(float(cost_usd) if cost_usd is not None else None)
    if cost_basis is not None:
        sets.append("cost_basis = %s")
        params.append(cost_basis)

    params.extend([org_id, usage_id])
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE usage_events
            SET {', '.join(sets)}
            WHERE org_id = %s AND usage_id = %s
            RETURNING usage_id, org_id, investigation_id, incident_id, turn, billable_action,
                      status, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                      num_turns, duration_ms, model, cost_usd, cost_basis, created_at, updated_at
            """,
            params,
        ).fetchone()
    return _norm_usage_row(row) if row else None


def get_usage_event(store, org_id: str, usage_id: str) -> dict[str, Any] | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.usage_events.get(usage_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_usage_row(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT usage_id, org_id, investigation_id, incident_id, turn, billable_action,
                   status, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                   num_turns, duration_ms, model, cost_usd, cost_basis, created_at, updated_at
            FROM usage_events
            WHERE org_id = %s AND usage_id = %s
            """,
            (org_id, usage_id),
        ).fetchone()
    return _norm_usage_row(row) if row else None


def list_usage_events(
    store,
    org_id: str,
    *,
    investigation_id: str | None = None,
    incident_id: str | None = None,
    billable_action: str | None = None,
) -> list[dict[str, Any]]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                r for r in store.db.usage_events.values()
                if r["org_id"] == org_id
                and (investigation_id is None or r["investigation_id"] == investigation_id)
                and (incident_id is None or r["incident_id"] == incident_id)
                and (billable_action is None or r["billable_action"] == billable_action)
            ]
            rows.sort(key=lambda r: r["created_at"])
            return [_norm_usage_row(r) for r in rows]

    clauses = ["org_id = %s"]
    params: list[Any] = [org_id]
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    if incident_id is not None:
        clauses.append("incident_id = %s")
        params.append(incident_id)
    if billable_action is not None:
        clauses.append("billable_action = %s")
        params.append(billable_action)
    with store.connection() as conn:
        rows = conn.execute(
            f"""
            SELECT usage_id, org_id, investigation_id, incident_id, turn, billable_action,
                   status, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens,
                   num_turns, duration_ms, model, cost_usd, cost_basis, created_at, updated_at
            FROM usage_events
            WHERE {' AND '.join(clauses)}
            ORDER BY created_at ASC
            """,
            params,
        ).fetchall()
    return [_norm_usage_row(r) for r in rows]


def record_result_usage(
    store,
    org_id: str,
    obj: dict[str, Any],
    *,
    turn: str,
    investigation_id: str | None = None,
    incident_id: str = "",
    status: str | None = None,
) -> dict[str, Any]:
    """Parse a Claude result line or cinipal_result dict and store a usage_events row."""
    parsed = parse_result_usage(
        obj,
        turn=turn,
        org_id=org_id,
        investigation_id=investigation_id,
        incident_id=incident_id,
        status=status,
    )
    return create_usage_event(
        store,
        org_id,
        turn=parsed["turn"],
        investigation_id=parsed["investigation_id"],
        incident_id=parsed["incident_id"],
        status=parsed["status"],
        input_tokens=parsed["input_tokens"],
        output_tokens=parsed["output_tokens"],
        cache_read_tokens=parsed["cache_read_tokens"],
        cache_write_tokens=parsed["cache_write_tokens"],
        num_turns=parsed["num_turns"],
        duration_ms=parsed["duration_ms"],
        model=parsed["model"],
        cost_usd=parsed["cost_usd"],
        cost_basis=parsed["cost_basis"],
    )


def summarize_usage(
    events: list[dict[str, Any]],
    *,
    org_id: str,
    investigation_id: str | None = None,
    incident_id: str = "",
) -> dict[str, Any]:
    """Aggregate usage_events rows into a run-level usage summary."""
    input_tokens = sum(e["input_tokens"] for e in events)
    output_tokens = sum(e["output_tokens"] for e in events)
    cache_read_tokens = sum(e["cache_read_tokens"] for e in events)
    cache_write_tokens = sum(e["cache_write_tokens"] for e in events)
    total_tokens = input_tokens + output_tokens + cache_read_tokens + cache_write_tokens
    num_turns = sum(e["num_turns"] for e in events)
    durations = [e["duration_ms"] for e in events if e["duration_ms"] is not None]
    duration_ms = sum(durations) if durations else None

    if any(e["status"] == "running" for e in events):
        status = "running"
    elif events:
        status = events[-1]["status"]
    else:
        status = "empty"

    model = None
    for e in events:
        if e.get("model"):
            model = e["model"]

    all_reported = bool(events) and all(
        e["cost_basis"] == "reported" and e["cost_usd"] is not None for e in events
    )
    if all_reported:
        cost_usd: float | None = round(sum(float(e["cost_usd"]) for e in events), 6)
        cost_basis = "reported"
        cost_available = True
        cost_display = f"${cost_usd:.4f}"
    else:
        cost_usd = None
        cost_basis = "subscription"
        cost_available = False
        cost_display = "unavailable"

    actions: dict[str, int] = {}
    for e in events:
        act = e["billable_action"]
        actions[act] = actions.get(act, 0) + 1

    resolved_inv = investigation_id
    if resolved_inv is None:
        for e in events:
            if e.get("investigation_id"):
                resolved_inv = e["investigation_id"]
                break

    resolved_inc = incident_id
    if not resolved_inc:
        for e in events:
            if e.get("incident_id"):
                resolved_inc = e["incident_id"]
                break

    return {
        "org_id": org_id,
        "investigation_id": resolved_inv,
        "incident_id": resolved_inc,
        "status": status,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_write_tokens": cache_write_tokens,
        "total_tokens": total_tokens,
        "num_turns": num_turns,
        "duration_ms": duration_ms,
        "model": model,
        "cost_usd": cost_usd,
        "cost_basis": cost_basis,
        "cost_available": cost_available,
        "cost_display": cost_display,
        "billable_actions": actions,
        "events": events,
    }


def get_run_usage(
    store,
    org_id: str,
    *,
    investigation_id: str | None = None,
    incident_id: str | None = None,
) -> dict[str, Any]:
    """Read and aggregate all usage_events for an investigation or incident."""
    events = list_usage_events(
        store,
        org_id,
        investigation_id=investigation_id,
        incident_id=incident_id,
    )
    return summarize_usage(
        events,
        org_id=org_id,
        investigation_id=investigation_id,
        incident_id=incident_id or "",
    )


class TurnMeter:
    """Tracks one agent turn from start through streaming lines to finalization."""

    def __init__(
        self,
        store,
        org_id: str,
        turn: str,
        *,
        investigation_id: str | None = None,
        incident_id: str = "",
    ) -> None:
        self.store = store
        self.org_id = org_id
        self.turn = turn
        self.billable_action = billable_action_for_turn(turn)
        self.investigation_id = investigation_id
        self.incident_id = incident_id
        self.usage_id: str | None = None
        self._t0: float = time.monotonic()
        self._finished: bool = False
        self._final_row: dict[str, Any] | None = None

        self._msg_usage: dict[str, dict[str, int]] = {}
        self._anon_seq: int = 0
        self._input_tokens: int = 0
        self._output_tokens: int = 0
        self._cache_read_tokens: int = 0
        self._cache_write_tokens: int = 0
        self._num_turns: int = 0
        self._duration_ms: int | None = None
        self._model: str | None = None
        self._cost_usd: float | None = None
        self._cost_basis: str = "subscription"
        self._has_authoritative_totals: bool = False

    def start(self) -> dict[str, Any]:
        """Insert the initial running usage_events row."""
        self._t0 = time.monotonic()
        row = create_usage_event(
            self.store,
            self.org_id,
            turn=self.turn,
            investigation_id=self.investigation_id,
            incident_id=self.incident_id,
            status="running",
            cost_usd=None,
            cost_basis="subscription",
        )
        self.usage_id = row["usage_id"]
        return row

    def _recompute_stream_totals(self) -> None:
        self._input_tokens = sum(u["input_tokens"] for u in self._msg_usage.values())
        self._output_tokens = sum(u["output_tokens"] for u in self._msg_usage.values())
        self._cache_read_tokens = sum(u["cache_read_tokens"] for u in self._msg_usage.values())
        self._cache_write_tokens = sum(u["cache_write_tokens"] for u in self._msg_usage.values())
        self._num_turns = len(self._msg_usage)

    def _apply_authoritative(self, obj: dict[str, Any]) -> bool:
        changed = False
        if isinstance(obj.get("usage"), dict):
            tokens = _parse_usage_dict(obj["usage"])
            self._input_tokens = tokens["input_tokens"]
            self._output_tokens = tokens["output_tokens"]
            self._cache_read_tokens = tokens["cache_read_tokens"]
            self._cache_write_tokens = tokens["cache_write_tokens"]
            self._has_authoritative_totals = True
            changed = True
        turns = _opt_non_neg_int(obj.get("num_turns"))
        if turns is not None:
            self._num_turns = turns
            changed = True
        dur = _opt_non_neg_int(obj.get("duration_ms"))
        if dur is not None:
            self._duration_ms = dur
            changed = True
        model = _extract_model(obj)
        if model:
            self._model = model
            changed = True
        if "total_cost_usd" in obj or "cost_usd" in obj:
            cost_usd, cost_basis = _parse_cost(obj)
            if cost_usd != self._cost_usd or cost_basis != self._cost_basis:
                self._cost_usd = cost_usd
                self._cost_basis = cost_basis
                changed = True
        return changed

    def _flush(self, *, status: str | None = None) -> dict[str, Any] | None:
        if self.usage_id is None:
            self.start()
        assert self.usage_id is not None
        return update_usage_event(
            self.store,
            self.org_id,
            self.usage_id,
            status=status,
            input_tokens=self._input_tokens,
            output_tokens=self._output_tokens,
            cache_read_tokens=self._cache_read_tokens,
            cache_write_tokens=self._cache_write_tokens,
            num_turns=self._num_turns,
            duration_ms=self._duration_ms,
            model=self._model,
            cost_usd=self._cost_usd,
            cost_basis=self._cost_basis,
        )

    def on_line(self, obj: dict[str, Any]) -> None:
        """Process one stream-json line and update the running usage row."""
        if self._finished or not isinstance(obj, dict):
            return
        changed = False
        kind = obj.get("type")

        if kind == "system" and obj.get("subtype") == "init":
            model = _extract_model(obj)
            if model and model != self._model:
                self._model = model
                changed = True
        elif kind == "assistant":
            msg = obj.get("message")
            if isinstance(msg, dict):
                model = _extract_model(msg)
                if model and model != self._model:
                    self._model = model
                    changed = True
                if isinstance(msg.get("usage"), dict) and not self._has_authoritative_totals:
                    msg_id = msg.get("id")
                    if not isinstance(msg_id, str) or not msg_id:
                        self._anon_seq += 1
                        msg_id = f"anon-{self._anon_seq}"
                    self._msg_usage[msg_id] = _parse_usage_dict(msg["usage"])
                    self._recompute_stream_totals()
                    changed = True
        elif kind in ("result", "cinipal_result"):
            changed = self._apply_authoritative(obj) or changed

        if changed:
            self._flush()

    def finish(self, res: dict[str, Any] | None) -> dict[str, Any]:
        """Finalize the usage row when the turn ends (ok, failed, or timeout)."""
        if self._finished and self._final_row is not None:
            return self._final_row
        if isinstance(res, dict):
            self._apply_authoritative(res)
        if self._duration_ms is None:
            self._duration_ms = max(0, int((time.monotonic() - self._t0) * 1000))
        final_status = classify_turn_status(res)
        row = self._flush(status=final_status)
        if row is None:
            row = create_usage_event(
                self.store,
                self.org_id,
                turn=self.turn,
                investigation_id=self.investigation_id,
                incident_id=self.incident_id,
                status=final_status,
                input_tokens=self._input_tokens,
                output_tokens=self._output_tokens,
                cache_read_tokens=self._cache_read_tokens,
                cache_write_tokens=self._cache_write_tokens,
                num_turns=self._num_turns,
                duration_ms=self._duration_ms,
                model=self._model,
                cost_usd=self._cost_usd,
                cost_basis=self._cost_basis,
            )
            self.usage_id = row["usage_id"]
        self._finished = True
        self._final_row = row
        return row


# ---------- Investigation trigger classification & unit counting (M12-04) ----------


def _principal_kind(principal: Any) -> str | None:
    if principal is None:
        return None
    if isinstance(principal, str):
        return principal.strip().lower() or None
    if isinstance(principal, dict):
        if principal.get("is_bot") is True:
            return "bot"
        raw = principal.get("principal_kind") or principal.get("kind")
        return str(raw).strip().lower() if raw else None
    if getattr(principal, "is_bot", False):
        return "bot"
    raw = getattr(principal, "principal_kind", None) or getattr(principal, "kind", None)
    return str(raw).strip().lower() if raw else None


def classify_trigger(source: str, principal: Any = None) -> str:
    """Single source of truth mapping (source, principal) to 'human', 'auto', or 'worker'.

    Service-account classes are excluded as Enterprise features (EPIC.md owner decision 2026-12-15).
    """
    src = (source or "").strip().lower()
    kind = _principal_kind(principal)

    if src == "api_service" or kind == "service_account":
        raise ValueError("service-account triggers are excluded (Enterprise feature)")

    if src in HUMAN_TRIGGER_SOURCES:
        if kind is not None and kind != "person":
            raise ValueError(f"human trigger source {src!r} requires a person principal, got {kind!r}")
        return "human"

    if src in AUTO_TRIGGER_SOURCES:
        if kind not in (None, "system", "alert", "schedule", "person"):
            raise ValueError(f"invalid principal kind {kind!r} for auto trigger source {src!r}")
        return "auto"

    if src in WORKER_TRIGGER_SOURCES:
        if kind not in (None, "worker"):
            raise ValueError(f"worker trigger source requires a worker principal, got {kind!r}")
        return "worker"

    raise ValueError(f"unknown trigger source: {source!r}")


def resolve_starter_id(
    trigger_class: str,
    principal: Any = None,
    *,
    fallback_starter_id: str | None = None,
) -> str | None:
    """Return the person id behind a human-triggered investigation, or None for auto/worker (REQ-WF-181)."""
    if trigger_class != "human":
        return None
    uid: Any = None
    if isinstance(principal, dict):
        uid = principal.get("user_id") or principal.get("id")
    elif principal is not None and not isinstance(principal, str):
        uid = getattr(principal, "user_id", None)
        if not uid:
            user = getattr(principal, "user", None)
            if user is not None:
                uid = getattr(user, "id", None)
    if uid:
        return str(uid)
    if fallback_starter_id:
        return str(fallback_starter_id)
    return None


def _norm_unit_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "unit_id": str(row["unit_id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "trigger_class": row["trigger_class"],
        "trigger_source": row["trigger_source"],
        "starter_id": row.get("starter_id"),
        "created_at": to_iso(row["created_at"], timespec="milliseconds"),
    }


def record_investigation_unit(
    store,
    org_id: str,
    investigation_id: str,
    *,
    trigger_class: str,
    trigger_source: str,
    starter_id: str | None = None,
    worker_id: str | None = None,
    parent_investigation_id: str | None = None,
    unit_id: str | None = None,
    at: datetime | None = None,
    cap_notifier: Any = None,
) -> dict[str, Any] | None:
    """Record exactly one usage unit for a new investigation and increment usage_counters atomically.

    Follow-ups (parent_investigation_id is not None) write no unit and return None.
    A second unit for the same investigation raises DuplicateInvestigationUnitError.
    When `cap_notifier` is provided, threshold notifications are evaluated after the unit insert commits.
    """
    if parent_investigation_id is not None:
        return None
    if trigger_class not in TRIGGER_CLASSES:
        raise ValueError(f"invalid trigger_class: {trigger_class!r}")
    if trigger_source not in TRIGGER_SOURCES:
        raise ValueError(f"invalid trigger_source: {trigger_source!r}")
    if trigger_class != "human" and starter_id is not None:
        raise ValueError("starter_id is only allowed for human-triggered investigations")

    uid = unit_id or str(uuid.uuid4())
    now = at.astimezone(timezone.utc) if at is not None and at.tzinfo is not None else (
        at.replace(tzinfo=timezone.utc) if at is not None else now_utc()
    )
    scopes = store_limits.scopes_for_unit(
        org_id,
        trigger_class,
        starter_id=starter_id,
        worker_id=worker_id,
    )
    if store.is_memory:
        with store.db.lock:
            if investigation_id in store.db.investigation_units:
                raise DuplicateInvestigationUnitError(
                    f"usage unit already recorded for investigation {investigation_id}"
                )
            row = {
                "unit_id": uid,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "trigger_class": trigger_class,
                "trigger_source": trigger_source,
                "starter_id": starter_id,
                "created_at": now,
            }
            store.db.investigation_units[investigation_id] = row
            inv = store.db.investigations.get(investigation_id)
            if inv and inv["org_id"] == org_id:
                inv["metered"] = True
                inv["updated_at"] = now
            store_limits.increment_usage_counters_in_memory(
                store.db,
                org_id,
                scopes,
                trigger_class,
                now,
            )
            result = _norm_unit_row(row)
        if cap_notifier is not None:
            cap_notifier.check_and_notify(org_id, trigger_class=trigger_class, scopes=scopes, at=now)
        return result

    try:
        with store.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO investigation_units (
                    unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
                """,
                (uid, org_id, investigation_id, trigger_class, trigger_source, starter_id, now),
            ).fetchone()
            conn.execute(
                """
                UPDATE investigations
                SET metered = true, updated_at = now()
                WHERE org_id = %s AND id = %s
                """,
                (org_id, investigation_id),
            )
            store_limits.increment_usage_counters_on_conn(
                conn,
                org_id,
                scopes,
                trigger_class,
                now,
            )
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "23505":
            raise DuplicateInvestigationUnitError(
                f"usage unit already recorded for investigation {investigation_id}"
            ) from exc
        raise
    result = _norm_unit_row(row)
    if cap_notifier is not None:
        cap_notifier.check_and_notify(org_id, trigger_class=trigger_class, scopes=scopes, at=now)
    return result


def get_investigation_unit(store, org_id: str, investigation_id: str) -> dict[str, Any] | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigation_units.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_unit_row(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
            FROM investigation_units
            WHERE org_id = %s AND investigation_id = %s
            """,
            (org_id, investigation_id),
        ).fetchone()
    return _norm_unit_row(row) if row else None


def list_investigation_units(
    store,
    org_id: str,
    *,
    trigger_class: str | None = None,
    starter_id: str | None = None,
) -> list[dict[str, Any]]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                r for r in store.db.investigation_units.values()
                if r["org_id"] == org_id
                and (trigger_class is None or r["trigger_class"] == trigger_class)
                and (starter_id is None or r["starter_id"] == starter_id)
            ]
            rows.sort(key=lambda r: r["created_at"])
            return [_norm_unit_row(r) for r in rows]

    clauses = ["org_id = %s"]
    params: list[Any] = [org_id]
    if trigger_class is not None:
        clauses.append("trigger_class = %s")
        params.append(trigger_class)
    if starter_id is not None:
        clauses.append("starter_id = %s")
        params.append(starter_id)
    with store.connection() as conn:
        rows = conn.execute(
            f"""
            SELECT unit_id, org_id, investigation_id, trigger_class, trigger_source, starter_id, created_at
            FROM investigation_units
            WHERE {' AND '.join(clauses)}
            ORDER BY created_at ASC
            """,
            params,
        ).fetchall()
    return [_norm_unit_row(r) for r in rows]


def count_member_investigations(store, org_id: str, starter_id: str) -> int:
    """Count metered investigations started by `starter_id` (REQ-WF-181).

    Reads `starter_id` only, so alert (auto) and Worker investigations never increment any member counter.
    """
    if not starter_id:
        return 0
    if store.is_memory:
        with store.db.lock:
            return sum(
                1
                for r in store.db.investigation_units.values()
                if r["org_id"] == org_id and r.get("starter_id") == starter_id
            )
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT count(*) AS cnt
            FROM investigation_units
            WHERE org_id = %s AND starter_id = %s
            """,
            (org_id, starter_id),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def count_units_by_class(store, org_id: str) -> dict[str, int]:
    """Count metered investigation units grouped by trigger_class for an org."""
    counts = {cls: 0 for cls in TRIGGER_CLASSES}
    if store.is_memory:
        with store.db.lock:
            for r in store.db.investigation_units.values():
                if r["org_id"] == org_id and r["trigger_class"] in counts:
                    counts[r["trigger_class"]] += 1
            return counts
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT trigger_class, count(*) AS cnt
            FROM investigation_units
            WHERE org_id = %s
            GROUP BY trigger_class
            """,
            (org_id,),
        ).fetchall()
    for r in rows:
        if r["trigger_class"] in counts:
            counts[r["trigger_class"]] = int(r["cnt"])
    return counts
