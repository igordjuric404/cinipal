"""Repository functions for org usage limits and investigation budget counters."""

import copy
from collections.abc import Mapping
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from .db import now_utc

USAGE_CLASSES = ("triage", "deep")
USAGE_WINDOWS = ("hour", "day")

DEFAULT_USAGE_LIMITS: dict[str, dict[str, int]] = {
    "triage": {"hour": 250, "day": 750},
    "deep": {"hour": 30, "day": 100},
}


def default_usage_limits() -> dict[str, dict[str, int]]:
    return copy.deepcopy(DEFAULT_USAGE_LIMITS)


def coerce_now(now=None) -> datetime:
    value = now if now is not None else now_utc()
    if not isinstance(value, datetime):
        raise TypeError("now must be a datetime")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def window_start(now: datetime, window: str) -> datetime:
    value = coerce_now(now)
    if window == "hour":
        return value.replace(minute=0, second=0, microsecond=0)
    if window == "day":
        return value.replace(hour=0, minute=0, second=0, microsecond=0)
    raise ValueError(f"unknown usage window: {window}")


def _usage_payload(value):
    if not isinstance(value, Mapping):
        return value
    if "usage_limits" in value and set(value.keys()) <= {"usage_limits", "org_id"}:
        return value["usage_limits"]
    # GET returns org_id next to the limits; accepting it makes a GET/PUT round-trip valid.
    return {key: val for key, val in value.items() if key != "org_id"}


def normalize_usage_limits(value, base: dict | None = None) -> dict[str, dict[str, int]]:
    """Validate a full or partial usage-limits object and merge it over `base` (or defaults)."""
    value = _usage_payload(value)
    if not isinstance(value, Mapping):
        raise ValueError("usage limits must be an object")
    unknown_classes = sorted(set(value.keys()) - set(USAGE_CLASSES))
    if unknown_classes:
        raise ValueError(f"unknown usage class: {', '.join(unknown_classes)}")
    merged = copy.deepcopy(base) if base is not None else default_usage_limits()
    for cls, windows in value.items():
        if not isinstance(windows, Mapping):
            raise ValueError(f"usage limits for {cls} must be an object")
        unknown_windows = sorted(set(windows.keys()) - set(USAGE_WINDOWS))
        if unknown_windows:
            raise ValueError(f"unknown usage window for {cls}: {', '.join(unknown_windows)}")
        for window, limit in windows.items():
            if isinstance(limit, bool) or not isinstance(limit, int):
                raise ValueError(f"{cls}.{window} must be an integer")
            if limit < 0 or limit > 2_147_483_647:
                raise ValueError(f"{cls}.{window} must be between 0 and 2147483647")
            merged[cls][window] = limit
    return merged


def _norm_settings_row(row: dict) -> dict:
    return {
        "org_id": str(row["org_id"]),
        "usage_limits": copy.deepcopy(row["usage_limits"] or {}),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_usage_limits(store, org_id: str) -> dict[str, dict[str, int]]:
    """Return the org's limits, with defaults filled in when no row or key exists."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.org_settings.get(org_id)
            stored = copy.deepcopy(row["usage_limits"]) if row else {}
    else:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT usage_limits FROM org_settings WHERE org_id = %s",
                (org_id,),
            ).fetchone()
        stored = copy.deepcopy(row["usage_limits"]) if row else {}
    return normalize_usage_limits(stored or {})


def put_usage_limits(store, org_id: str, limits: dict) -> dict[str, dict[str, int]]:
    """Merge and store a full or partial usage-limits update for one org."""
    current = get_usage_limits(store, org_id)
    merged = normalize_usage_limits(limits, base=current)
    if store.is_memory:
        now = now_utc()
        with store.db.lock:
            row = store.db.org_settings.get(org_id)
            if row is None:
                row = {"org_id": org_id, "created_at": now, "updated_at": now, "usage_limits": {}}
                store.db.org_settings[org_id] = row
            row["usage_limits"] = copy.deepcopy(merged)
            row["updated_at"] = now
        return copy.deepcopy(merged)

    with store.connection() as conn:
        conn.execute(
            """
            INSERT INTO org_settings (org_id, usage_limits, created_at, updated_at)
            VALUES (%s, %s, now(), now())
            ON CONFLICT (org_id) DO UPDATE SET
                usage_limits = EXCLUDED.usage_limits,
                updated_at = now()
            """,
            (org_id, Jsonb(merged)),
        )
    return copy.deepcopy(merged)


def get_org_settings(store, org_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.org_settings.get(org_id)
            return copy.deepcopy(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            "SELECT org_id, usage_limits, created_at, updated_at FROM org_settings WHERE org_id = %s",
            (org_id,),
        ).fetchone()
    return _norm_settings_row(row) if row else None


def _memory_check_and_take(store, org_id: str, usage_class: str, now: datetime) -> dict:
    starts = {window: window_start(now, window) for window in USAGE_WINDOWS}
    with store.db.lock:
        row = store.db.org_settings.get(org_id)
        limits = normalize_usage_limits(copy.deepcopy(row["usage_limits"]) if row else {})
        counts = {}
        for window in USAGE_WINDOWS:
            key = (org_id, usage_class, window, starts[window])
            counts[window] = store.db.budget_counters.get(key, 0)
        for window in USAGE_WINDOWS:
            limit = limits[usage_class][window]
            if counts[window] >= limit:
                return {
                    "allowed": False,
                    "class": usage_class,
                    "window": window,
                    "limit": limit,
                    "count": counts[window],
                    "window_start": starts[window],
                }
        for window in USAGE_WINDOWS:
            key = (org_id, usage_class, window, starts[window])
            store.db.budget_counters[key] = counts[window] + 1
        return {
            "allowed": True,
            "class": usage_class,
            "window": None,
            "limit": None,
            "count": counts["hour"] + 1,
            "window_start": starts["hour"],
        }


def _postgres_limits_in_tx(conn, org_id: str) -> dict[str, dict[str, int]]:
    conn.execute(
        """
        INSERT INTO org_settings (org_id, usage_limits, created_at, updated_at)
        VALUES (%s, %s, now(), now())
        ON CONFLICT (org_id) DO NOTHING
        """,
        (org_id, Jsonb(default_usage_limits())),
    )
    row = conn.execute(
        "SELECT usage_limits FROM org_settings WHERE org_id = %s",
        (org_id,),
    ).fetchone()
    return normalize_usage_limits(copy.deepcopy(row["usage_limits"]) if row else {})


def _postgres_check_and_take(store, org_id: str, usage_class: str, now: datetime) -> dict:
    starts = {window: window_start(now, window) for window in USAGE_WINDOWS}
    with store.connection() as conn:
        with conn.transaction():
            limits = _postgres_limits_in_tx(conn, org_id)
            rows = {}
            for window in USAGE_WINDOWS:
                conn.execute(
                    """
                    INSERT INTO usage_budget_counters (org_id, "class", "window", window_start, count)
                    VALUES (%s, %s, %s, %s, 0)
                    ON CONFLICT (org_id, "class", "window", window_start) DO NOTHING
                    """,
                    (org_id, usage_class, window, starts[window]),
                )
                rows[window] = conn.execute(
                    """
                    SELECT count FROM usage_budget_counters
                    WHERE org_id = %s AND "class" = %s AND "window" = %s AND window_start = %s
                    FOR UPDATE
                    """,
                    (org_id, usage_class, window, starts[window]),
                ).fetchone()

            for window in USAGE_WINDOWS:
                limit = limits[usage_class][window]
                count = int(rows[window]["count"])
                if count >= limit:
                    return {
                        "allowed": False,
                        "class": usage_class,
                        "window": window,
                        "limit": limit,
                        "count": count,
                        "window_start": starts[window],
                    }

            for window in USAGE_WINDOWS:
                conn.execute(
                    """
                    UPDATE usage_budget_counters
                    SET count = count + 1
                    WHERE org_id = %s AND "class" = %s AND "window" = %s AND window_start = %s
                    """,
                    (org_id, usage_class, window, starts[window]),
                )
            return {
                "allowed": True,
                "class": usage_class,
                "window": None,
                "limit": None,
                "count": int(rows["hour"]["count"]) + 1,
                "window_start": starts["hour"],
            }


def check_and_take(store, org_id: str, usage_class: str, now=None) -> dict:
    """Atomically check both windows and increment them when both have headroom.

    The Postgres implementation locks both counter rows in one transaction before either
    increment, so two concurrent callers cannot both take the last unit.
    """
    if usage_class not in USAGE_CLASSES:
        raise ValueError(f"unknown usage class: {usage_class}")
    moment = coerce_now(now)
    if store.is_memory:
        return _memory_check_and_take(store, org_id, usage_class, moment)
    return _postgres_check_and_take(store, org_id, usage_class, moment)


def counter_counts(store, org_id: str, usage_class: str, now=None) -> dict[str, int]:
    """Current hour/day counts for tests, diagnostics and later analytics."""
    moment = coerce_now(now)
    starts = {window: window_start(moment, window) for window in USAGE_WINDOWS}
    if store.is_memory:
        with store.db.lock:
            return {
                window: store.db.budget_counters.get((org_id, usage_class, window, starts[window]), 0)
                for window in USAGE_WINDOWS
            }
    out = {}
    with store.connection() as conn:
        for window in USAGE_WINDOWS:
            row = conn.execute(
                """
                SELECT count FROM usage_budget_counters
                WHERE org_id = %s AND "class" = %s AND "window" = %s AND window_start = %s
                """,
                (org_id, usage_class, window, starts[window]),
            ).fetchone()
            out[window] = int(row["count"]) if row else 0
    return out
