"""Investigation budgets and limits (M02-11, REQ-INT-291).

Counts investigations in two separate classes (`triage` and `deep`) across `hour`
and `day` UTC windows, backed by `org_settings.usage_limits` (JSONB) and
`investigation_budget_counters` (Postgres / MemoryStore).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg.types.json import Jsonb

from .store.db import now_utc, to_iso

BUDGET_CLASSES = ("triage", "deep")
BUDGET_WINDOWS = ("hour", "day")

DEFAULT_USAGE_LIMITS: dict[str, dict[str, int]] = {
    "triage": {"hour": 250, "day": 750},
    "deep": {"hour": 30, "day": 100},
}

TURN_BUDGET_CLASS: dict[str, str] = {
    "triage": "triage",
    "investigate": "deep",
    "verify": "deep",
    "ask": "deep",
    "runbook": "deep",
    "postmortem": "deep",
    "postmortem_edit": "deep",
}


@dataclass(frozen=True)
class BudgetCheckResult:
    """Result of `check_and_take`: allowed or refused(window, limit)."""

    allowed: bool
    budget_class: str
    window: str | None = None
    limit: int | None = None
    count: int | None = None
    resets_at: datetime | None = None

    @property
    def refused(self) -> bool:
        return not self.allowed

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "budget_class": self.budget_class,
            "window": self.window,
            "limit": self.limit,
            "count": self.count,
            "resets_at": to_iso(self.resets_at),
        }


def default_usage_limits() -> dict[str, dict[str, int]]:
    return {cls: dict(windows) for cls, windows in DEFAULT_USAGE_LIMITS.items()}


def _ensure_utc(at: datetime | None) -> datetime:
    if at is None:
        return now_utc()
    if at.tzinfo is None:
        return at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc)


def _check_class(budget_class: str) -> str:
    if budget_class not in BUDGET_CLASSES:
        raise ValueError(f"invalid budget class: {budget_class!r}")
    return budget_class


def class_for_turn(turn: str) -> str:
    """Return the budget class (`triage` or `deep`) for an agent turn name."""
    if turn not in TURN_BUDGET_CLASS:
        raise ValueError(f"unknown turn type for budget classification: {turn!r}")
    return TURN_BUDGET_CLASS[turn]


def window_bounds(at: datetime | None, window: str) -> tuple[datetime, datetime]:
    """Return `(window_start, resets_at)` in UTC for `hour` or `day`."""
    utc = _ensure_utc(at)
    if window == "hour":
        start = datetime(utc.year, utc.month, utc.day, utc.hour, 0, 0, tzinfo=timezone.utc)
        return start, start + timedelta(hours=1)
    if window == "day":
        start = datetime(utc.year, utc.month, utc.day, 0, 0, 0, tzinfo=timezone.utc)
        return start, start + timedelta(days=1)
    raise ValueError(f"invalid budget window: {window!r}")


def _validate_non_negative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    return value


def normalize_usage_limits(raw: Any, *, base: dict[str, dict[str, int]] | None = None) -> dict[str, dict[str, int]]:
    """Validate and merge a partial or full usage_limits payload onto `base` (or defaults)."""
    if not isinstance(raw, dict):
        raise ValueError("usage_limits must be an object")
    merged = (
        {cls: dict(windows) for cls, windows in base.items()}
        if base is not None
        else default_usage_limits()
    )
    for cls, windows in raw.items():
        if cls not in BUDGET_CLASSES:
            raise ValueError(f"unknown budget class: {cls!r}")
        if not isinstance(windows, dict):
            raise ValueError(f"{cls} limits must be an object")
        for window, value in windows.items():
            if window not in BUDGET_WINDOWS:
                raise ValueError(f"unknown window {window!r} for class {cls!r}")
            merged[cls][window] = _validate_non_negative_int(value, f"{cls}.{window}")
    return merged


def _stored_limits_from_raw(raw: Any) -> dict[str, dict[str, int]]:
    if not isinstance(raw, dict):
        return default_usage_limits()
    try:
        return normalize_usage_limits(raw)
    except ValueError:
        return default_usage_limits()


def get_usage_limits(store, org_id: str) -> dict[str, dict[str, int]]:
    """Read an org's editable `usage_limits`, falling back to defaults."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.org_settings.get(org_id)
            return _stored_limits_from_raw(row.get("usage_limits") if row else None)
    with store.connection() as conn:
        row = conn.execute(
            "SELECT usage_limits FROM org_settings WHERE org_id = %s",
            (org_id,),
        ).fetchone()
    return _stored_limits_from_raw(row["usage_limits"] if row else None)


def set_usage_limits(
    store,
    org_id: str,
    limits_update: dict[str, Any],
    *,
    updated_by: str | None = None,
    at: datetime | None = None,
) -> dict[str, dict[str, int]]:
    """Validate and persist `org_settings.usage_limits` for `org_id`."""
    ts = _ensure_utc(at)
    if store.is_memory:
        with store.db.lock:
            existing = store.db.org_settings.get(org_id)
            base = _stored_limits_from_raw(existing.get("usage_limits") if existing else None)
            merged = normalize_usage_limits(limits_update, base=base)
            store.db.org_settings[org_id] = {
                "org_id": org_id,
                "usage_limits": merged,
                "updated_by": updated_by,
                "updated_at": ts,
            }
            return {cls: dict(w) for cls, w in merged.items()}

    with store.connection() as conn:
        row = conn.execute(
            "SELECT usage_limits FROM org_settings WHERE org_id = %s FOR UPDATE",
            (org_id,),
        ).fetchone()
        base = _stored_limits_from_raw(row["usage_limits"] if row else None)
        merged = normalize_usage_limits(limits_update, base=base)
        conn.execute(
            """
            INSERT INTO org_settings (org_id, usage_limits, updated_by, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (org_id) DO UPDATE SET
                usage_limits = EXCLUDED.usage_limits,
                updated_by = EXCLUDED.updated_by,
                updated_at = EXCLUDED.updated_at
            """,
            (org_id, Jsonb(merged), updated_by, ts),
        )
    return {cls: dict(w) for cls, w in merged.items()}


def get_budget_usage(
    store,
    org_id: str,
    *,
    now: datetime | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Return current counts, limits, and reset times for both classes and windows."""
    utc = _ensure_utc(now)
    bounds = {w: window_bounds(utc, w) for w in BUDGET_WINDOWS}
    limits = get_usage_limits(store, org_id)

    counts: dict[tuple[str, str], int] = {}
    if store.is_memory:
        with store.db.lock:
            for cls in BUDGET_CLASSES:
                for w in BUDGET_WINDOWS:
                    start, _ = bounds[w]
                    row = store.db.investigation_budget_counters.get((org_id, cls, w, start))
                    counts[(cls, w)] = int(row["count"]) if row else 0
    else:
        with store.connection() as conn:
            for cls in BUDGET_CLASSES:
                for w in BUDGET_WINDOWS:
                    start, _ = bounds[w]
                    row = conn.execute(
                        """
                        SELECT count FROM investigation_budget_counters
                        WHERE org_id = %s AND class = %s AND "window" = %s AND window_start = %s
                        """,
                        (org_id, cls, w, start),
                    ).fetchone()
                    counts[(cls, w)] = int(row["count"]) if row else 0

    result: dict[str, dict[str, dict[str, Any]]] = {}
    for cls in BUDGET_CLASSES:
        result[cls] = {}
        for w in BUDGET_WINDOWS:
            start, resets = bounds[w]
            limit_val = limits[cls][w]
            used = counts[(cls, w)]
            result[cls][w] = {
                "count": used,
                "limit": limit_val,
                "remaining": max(0, limit_val - used),
                "window_start": to_iso(start),
                "resets_at": to_iso(resets),
            }
    return result


def check_and_take(
    store,
    org_id: str,
    budget_class: str,
    now: datetime | None = None,
) -> BudgetCheckResult:
    """Atomically check and increment hourly and daily budget counters for `(org_id, budget_class)`.

    If either window (`hour`, then `day`) is at or above its configured limit, neither
    counter is incremented and a refused `BudgetCheckResult(allowed=False, window=..., limit=...)`
    is returned.
    """
    cls = _check_class(budget_class)
    utc = _ensure_utc(now)
    bounds = {w: window_bounds(utc, w) for w in BUDGET_WINDOWS}

    if store.is_memory:
        with store.db.lock:
            row = store.db.org_settings.get(org_id)
            limits = _stored_limits_from_raw(row.get("usage_limits") if row else None)
            cls_limits = limits[cls]

            for w in BUDGET_WINDOWS:
                start, resets = bounds[w]
                counter = store.db.investigation_budget_counters.get((org_id, cls, w, start))
                current = int(counter["count"]) if counter else 0
                limit_val = cls_limits[w]
                if current >= limit_val:
                    return BudgetCheckResult(
                        allowed=False,
                        budget_class=cls,
                        window=w,
                        limit=limit_val,
                        count=current,
                        resets_at=resets,
                    )

            for w in BUDGET_WINDOWS:
                start, _ = bounds[w]
                key = (org_id, cls, w, start)
                counter = store.db.investigation_budget_counters.get(key)
                if counter is None:
                    store.db.investigation_budget_counters[key] = {
                        "org_id": org_id,
                        "class": cls,
                        "window": w,
                        "window_start": start,
                        "count": 1,
                    }
                else:
                    counter["count"] = int(counter["count"]) + 1

            return BudgetCheckResult(allowed=True, budget_class=cls)

    with store.connection() as conn:
        settings_row = conn.execute(
            "SELECT usage_limits FROM org_settings WHERE org_id = %s",
            (org_id,),
        ).fetchone()
        limits = _stored_limits_from_raw(settings_row["usage_limits"] if settings_row else None)
        cls_limits = limits[cls]

        locked_counts: dict[str, int] = {}
        for w in BUDGET_WINDOWS:
            start, _ = bounds[w]
            conn.execute(
                """
                INSERT INTO investigation_budget_counters (org_id, class, "window", window_start, count)
                VALUES (%s, %s, %s, %s, 0)
                ON CONFLICT (org_id, class, "window", window_start) DO NOTHING
                """,
                (org_id, cls, w, start),
            )
            counter_row = conn.execute(
                """
                SELECT count FROM investigation_budget_counters
                WHERE org_id = %s AND class = %s AND "window" = %s AND window_start = %s
                FOR UPDATE
                """,
                (org_id, cls, w, start),
            ).fetchone()
            locked_counts[w] = int(counter_row["count"]) if counter_row else 0

        for w in BUDGET_WINDOWS:
            _, resets = bounds[w]
            current = locked_counts[w]
            limit_val = cls_limits[w]
            if current >= limit_val:
                conn.rollback()
                return BudgetCheckResult(
                    allowed=False,
                    budget_class=cls,
                    window=w,
                    limit=limit_val,
                    count=current,
                    resets_at=resets,
                )

        for w in BUDGET_WINDOWS:
            start, _ = bounds[w]
            conn.execute(
                """
                UPDATE investigation_budget_counters
                SET count = count + 1
                WHERE org_id = %s AND class = %s AND "window" = %s AND window_start = %s
                """,
                (org_id, cls, w, start),
            )

        return BudgetCheckResult(allowed=True, budget_class=cls)
