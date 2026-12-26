"""Investigation budgets and limits (M02-11, REQ-INT-291).

Counts investigations in two separate classes (`triage` and `deep`) across a rolling hour and a UTC day, backed by `org_settings.usage_limits` (JSONB) and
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
ROLLING_HOUR = timedelta(hours=1)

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


def _window_counts(charges, utc, day_count):
    return {
        "hour": (len(charges), (charges[0] + ROLLING_HOUR) if charges else utc + ROLLING_HOUR),
        "day": (day_count, window_bounds(utc, "day")[1]),
    }


def _read_counts(conn, org_id, cls, utc):
    day_start, _ = window_bounds(utc, "day")
    charges = conn.execute(
        """SELECT charged_at FROM investigation_budget_charges
           WHERE org_id = %s AND class = %s AND charged_at > %s AND charged_at <= %s
           ORDER BY charged_at""", (org_id, cls, utc - ROLLING_HOUR, utc),
    ).fetchall()
    daily = conn.execute(
        """SELECT count FROM investigation_budget_counters
           WHERE org_id = %s AND class = %s AND "window" = 'day' AND window_start = %s""",
        (org_id, cls, day_start),
    ).fetchone()
    return _window_counts([row["charged_at"] for row in charges], utc, daily["count"] if daily else 0)


def _memory_counts(store, org_id, cls, utc):
    day_start, _ = window_bounds(utc, "day")
    daily = store.db.investigation_budget_counters.get((org_id, cls, "day", day_start))
    charges = store.db.investigation_budget_charges.get((org_id, cls), [])
    return _window_counts(sorted(stamp for stamp in charges if utc - ROLLING_HOUR < stamp <= utc),
                          utc, daily["count"] if daily else 0)


def get_budget_usage(store, org_id: str, *, now: datetime | None = None) -> dict:
    utc = _ensure_utc(now)
    limits = get_usage_limits(store, org_id)
    if store.is_memory:
        with store.db.lock:
            counts = {cls: _memory_counts(store, org_id, cls, utc) for cls in BUDGET_CLASSES}
    else:
        with store.connection() as conn:
            counts = {cls: _read_counts(conn, org_id, cls, utc) for cls in BUDGET_CLASSES}
    return {
        cls: {
            window: {
                "count": count,
                "limit": limits[cls][window],
                "remaining": max(0, limits[cls][window] - count),
                "window_start": to_iso(utc - ROLLING_HOUR if window == "hour" else window_bounds(utc, "day")[0]),
                "resets_at": to_iso(reset),
            }
            for window, (count, reset) in windows.items()
        }
        for cls, windows in counts.items()
    }


def _budget_result(cls, counts, limits):
    for window in BUDGET_WINDOWS:
        count, resets = counts[window]
        limit = limits[cls][window]
        if count >= limit:
            return BudgetCheckResult(False, cls, window, limit, count, resets)
    return BudgetCheckResult(True, cls)


def check_and_take(store, org_id: str, budget_class: str, now: datetime | None = None) -> BudgetCheckResult:
    """Atomically charge both the rolling hour and UTC day, or neither."""
    cls = _check_class(budget_class)
    utc = _ensure_utc(now)
    day_start, _ = window_bounds(utc, "day")
    if store.is_memory:
        with store.db.lock:
            settings = store.db.org_settings.get(org_id) or {}
            result = _budget_result(cls, _memory_counts(store, org_id, cls, utc),
                                    _stored_limits_from_raw(settings.get("usage_limits")))
            if result.allowed:
                charges = store.db.investigation_budget_charges.setdefault((org_id, cls), [])
                charges[:] = [stamp for stamp in charges if stamp > utc - ROLLING_HOUR]
                charges.append(utc)
                day_key = (org_id, cls, "day", day_start)
                counter = store.db.investigation_budget_counters.setdefault(day_key, {"count": 0})
                counter["count"] += 1
            return result
    with store.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))", (org_id, "budget:" + cls))
        settings = conn.execute("SELECT usage_limits FROM org_settings WHERE org_id = %s", (org_id,)).fetchone() or {}
        result = _budget_result(cls, _read_counts(conn, org_id, cls, utc),
                                _stored_limits_from_raw(settings.get("usage_limits")))
        if result.allowed:
            conn.execute(
                """DELETE FROM investigation_budget_charges WHERE org_id = %s AND class = %s AND charged_at <= %s""",
                (org_id, cls, utc - ROLLING_HOUR),
            )
            conn.execute("INSERT INTO investigation_budget_charges VALUES (%s, %s, %s)", (org_id, cls, utc))
            conn.execute(
                """INSERT INTO investigation_budget_counters (org_id, class, "window", window_start, count)
                   VALUES (%s, %s, 'day', %s, 1)
                   ON CONFLICT (org_id, class, "window", window_start)
                   DO UPDATE SET count = investigation_budget_counters.count + 1""",
                (org_id, cls, day_start),
            )
        return result
