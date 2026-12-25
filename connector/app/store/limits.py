"""Usage limit model with scopes, windows, org timezone, usage counters, and headroom checks (M12-05)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import events as store_events
from .db import now_utc, to_iso
from .investigations import TRIGGER_CLASSES

SCOPE_TYPES: tuple[str, ...] = ("org", "member", "worker")
WINDOWS: tuple[str, ...] = ("day", "month")
DEFAULT_TIMEZONE = "UTC"
UNLIMITED_LABEL = "Unlimited"


@dataclass(frozen=True)
class WindowHeadroom:
    scope_type: str
    scope_id: str
    trigger_class: str
    window: str
    value: int | None
    used: int
    window_start: datetime
    resets_at: datetime
    headroom: bool
    state: str
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "trigger_class": self.trigger_class,
            "window": self.window,
            "value": self.value,
            "label": UNLIMITED_LABEL if self.value is None else str(self.value),
            "used": self.used,
            "window_start": to_iso(self.window_start, timespec="milliseconds"),
            "resets_at": to_iso(self.resets_at, timespec="milliseconds"),
            "headroom": self.headroom,
            "state": self.state,
            "warning": self.warning,
        }


@dataclass(frozen=True)
class HeadroomResult:
    headroom: bool
    state: str
    failed_scope_type: str | None = None
    failed_scope_id: str | None = None
    failed_window: str | None = None
    limit_value: int | None = None
    used: int | None = None
    resets_at: datetime | None = None
    checks: tuple[WindowHeadroom, ...] = ()

    def __bool__(self) -> bool:
        return self.headroom

    def to_dict(self) -> dict[str, Any]:
        return {
            "headroom": self.headroom,
            "state": self.state,
            "failed_scope_type": self.failed_scope_type,
            "failed_scope_id": self.failed_scope_id,
            "failed_window": self.failed_window,
            "limit_value": self.limit_value,
            "used": self.used,
            "resets_at": to_iso(self.resets_at, timespec="milliseconds"),
            "checks": [c.to_dict() for c in self.checks],
        }


def validate_timezone(tz_name: str) -> ZoneInfo:
    """Validate an IANA timezone name and return its ZoneInfo object."""
    if not isinstance(tz_name, str) or not tz_name.strip():
        raise ValueError("timezone must be a non-empty IANA timezone name")
    clean = tz_name.strip()
    try:
        return ZoneInfo(clean)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise ValueError(f"invalid IANA timezone: {tz_name!r}") from exc


def validate_scope(scope_type: str, scope_id: str) -> tuple[str, str]:
    if scope_type not in SCOPE_TYPES:
        raise ValueError(f"invalid scope_type: {scope_type!r}")
    if not isinstance(scope_id, str) or not scope_id.strip():
        raise ValueError("scope_id must be a non-empty string")
    return scope_type, scope_id.strip()


def validate_trigger_class(trigger_class: str) -> str:
    if trigger_class not in TRIGGER_CLASSES:
        raise ValueError(f"invalid trigger_class: {trigger_class!r}")
    return trigger_class


def validate_window(window: str) -> str:
    if window not in WINDOWS:
        raise ValueError(f"invalid window: {window!r}")
    return window


def validate_limit_value(value: int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("limit value must be a non-negative integer or None (Unlimited)")
    return value


def _ensure_utc(at: datetime | None) -> datetime:
    if at is None:
        return now_utc()
    if at.tzinfo is None:
        return at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc)


def window_bounds(at: datetime, window: str, tz_name: str = DEFAULT_TIMEZONE) -> tuple[datetime, datetime]:
    """Return (window_start, resets_at) in UTC for `window` ('day' or 'month') in `tz_name`.

    `day` starts at local midnight and resets at the next local midnight (23h/24h/25h across DST).
    `month` starts at local midnight on the 1st and resets at local midnight on the 1st of next month.
    """
    validate_window(window)
    tz = validate_timezone(tz_name)
    utc_at = _ensure_utc(at)
    local = utc_at.astimezone(tz)

    if window == "day":
        local_start = datetime(local.year, local.month, local.day, 0, 0, 0, tzinfo=tz)
        next_date = local.date() + timedelta(days=1)
        local_end = datetime(next_date.year, next_date.month, next_date.day, 0, 0, 0, tzinfo=tz)
    else:
        local_start = datetime(local.year, local.month, 1, 0, 0, 0, tzinfo=tz)
        if local.month == 12:
            next_year, next_month = local.year + 1, 1
        else:
            next_year, next_month = local.year, local.month + 1
        local_end = datetime(next_year, next_month, 1, 0, 0, 0, tzinfo=tz)

    return local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)


def window_start_for(at: datetime, window: str, tz_name: str = DEFAULT_TIMEZONE) -> datetime:
    """Return the UTC timestamp of the start of `window` containing `at` in `tz_name`."""
    start, _ = window_bounds(at, window, tz_name)
    return start


def next_window_start_for(at: datetime, window: str, tz_name: str = DEFAULT_TIMEZONE) -> datetime:
    """Return the UTC timestamp when `window` containing `at` resets in `tz_name`."""
    _, end = window_bounds(at, window, tz_name)
    return end


def evaluate_window_headroom(
    value: int | None,
    used: int,
    *,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    window_start: datetime,
    resets_at: datetime,
) -> WindowHeadroom:
    """Evaluate headroom and state for one (scope, trigger_class, window) pair."""
    used_int = max(0, int(used))
    if value is None:
        return WindowHeadroom(
            scope_type=scope_type,
            scope_id=scope_id,
            trigger_class=trigger_class,
            window=window,
            value=None,
            used=used_int,
            window_start=window_start,
            resets_at=resets_at,
            headroom=True,
            state="unlimited",
            warning=None,
        )
    if value < used_int:
        warning = (
            f"Limit ({value}) is below current usage ({used_int}); "
            f"new investigations are blocked until the limit is raised or the {window} window resets."
        )
        return WindowHeadroom(
            scope_type=scope_type,
            scope_id=scope_id,
            trigger_class=trigger_class,
            window=window,
            value=value,
            used=used_int,
            window_start=window_start,
            resets_at=resets_at,
            headroom=False,
            state="blocked_until_raised_or_reset",
            warning=warning,
        )
    if value == 0:
        return WindowHeadroom(
            scope_type=scope_type,
            scope_id=scope_id,
            trigger_class=trigger_class,
            window=window,
            value=0,
            used=used_int,
            window_start=window_start,
            resets_at=resets_at,
            headroom=False,
            state="blocked_zero",
            warning=None,
        )
    if used_int >= value:
        return WindowHeadroom(
            scope_type=scope_type,
            scope_id=scope_id,
            trigger_class=trigger_class,
            window=window,
            value=value,
            used=used_int,
            window_start=window_start,
            resets_at=resets_at,
            headroom=False,
            state="exhausted",
            warning=None,
        )
    return WindowHeadroom(
        scope_type=scope_type,
        scope_id=scope_id,
        trigger_class=trigger_class,
        window=window,
        value=value,
        used=used_int,
        window_start=window_start,
        resets_at=resets_at,
        headroom=True,
        state="ok",
        warning=None,
    )


def get_org_timezone(store, org_id: str) -> str:
    """Return the org's configured IANA timezone (default 'UTC')."""
    if store.is_memory:
        with store.db.lock:
            org = store.db.orgs.get(org_id)
            tz = org.get("timezone") if org else None
            return str(tz) if tz else DEFAULT_TIMEZONE
    with store.connection() as conn:
        row = conn.execute(
            "SELECT timezone FROM orgs WHERE org_id = %s",
            (org_id,),
        ).fetchone()
    if not row or not row.get("timezone"):
        return DEFAULT_TIMEZONE
    return str(row["timezone"])


def set_org_timezone(
    store,
    org_id: str,
    tz_name: str,
    *,
    updated_by: str | None = None,
    write_audit: bool = True,
) -> str:
    """Validate and update an org's IANA timezone setting."""
    validate_timezone(tz_name)
    clean = tz_name.strip()
    previous = get_org_timezone(store, org_id)

    if store.is_memory:
        with store.db.lock:
            org = store.db.orgs.get(org_id)
            if org is None:
                raise KeyError(f"unknown org_id: {org_id}")
            org["timezone"] = clean
    else:
        with store.connection() as conn:
            row = conn.execute(
                "UPDATE orgs SET timezone = %s WHERE org_id = %s RETURNING timezone",
                (clean, org_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"unknown org_id: {org_id}")

    if write_audit:
        store_events.append_event(
            store,
            org_id,
            incident_id="",
            type_="org_timezone_updated",
            data={
                "org_id": org_id,
                "previous_timezone": previous,
                "timezone": clean,
                "updated_by": updated_by,
            },
        )
    return clean


def _norm_limit_row(row: dict[str, Any]) -> dict[str, Any]:
    val = row["value"]
    return {
        "org_id": str(row["org_id"]),
        "scope_type": row["scope_type"],
        "scope_id": str(row["scope_id"]),
        "trigger_class": row["trigger_class"],
        "window": row["window"],
        "value": int(val) if val is not None else None,
        "label": UNLIMITED_LABEL if val is None else str(int(val)),
        "updated_by": row.get("updated_by"),
        "updated_at": to_iso(row["updated_at"], timespec="milliseconds"),
    }


def _enrich_limit_row(
    store,
    row: dict[str, Any],
    *,
    at: datetime,
    tz_name: str,
) -> dict[str, Any]:
    window_start, resets_at = window_bounds(at, row["window"], tz_name)
    used = get_usage_counter(
        store,
        row["org_id"],
        row["scope_type"],
        row["scope_id"],
        row["trigger_class"],
        row["window"],
        window_start,
    )
    eval_res = evaluate_window_headroom(
        row["value"],
        used,
        scope_type=row["scope_type"],
        scope_id=row["scope_id"],
        trigger_class=row["trigger_class"],
        window=row["window"],
        window_start=window_start,
        resets_at=resets_at,
    )
    return {
        **row,
        "used": eval_res.used,
        "window_start": to_iso(window_start, timespec="milliseconds"),
        "resets_at": to_iso(resets_at, timespec="milliseconds"),
        "headroom": eval_res.headroom,
        "state": eval_res.state,
        "warning": eval_res.warning,
    }


def set_limit(
    store,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    value: int | None,
    *,
    updated_by: str | None = None,
    at: datetime | None = None,
    write_audit: bool = True,
) -> dict[str, Any]:
    """Create or update a usage limit. Never writes or resets usage_counters."""
    scope_type, scope_id = validate_scope(scope_type, scope_id)
    trigger_class = validate_trigger_class(trigger_class)
    window = validate_window(window)
    value = validate_limit_value(value)
    now = _ensure_utc(at)

    existing = get_limit(store, org_id, scope_type, scope_id, trigger_class, window)
    previous_value = existing["value"] if existing is not None else None

    if store.is_memory:
        key = (org_id, scope_type, scope_id, trigger_class, window)
        with store.db.lock:
            row = {
                "org_id": org_id,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "trigger_class": trigger_class,
                "window": window,
                "value": value,
                "updated_by": updated_by,
                "updated_at": now,
            }
            store.db.limits[key] = row
            norm = _norm_limit_row(row)
    else:
        with store.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO limits (
                    org_id, scope_type, scope_id, trigger_class, "window", value, updated_by, updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (org_id, scope_type, scope_id, trigger_class, "window")
                DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = EXCLUDED.updated_at
                RETURNING org_id, scope_type, scope_id, trigger_class, "window", value, updated_by, updated_at
                """,
                (org_id, scope_type, scope_id, trigger_class, window, value, updated_by, now),
            ).fetchone()
            norm = _norm_limit_row(row)

    if write_audit:
        store_events.append_event(
            store,
            org_id,
            incident_id="",
            type_="limit_updated",
            data={
                "org_id": org_id,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "trigger_class": trigger_class,
                "window": window,
                "previous_value": previous_value,
                "value": value,
                "updated_by": updated_by,
            },
            ts=now,
        )

    tz_name = get_org_timezone(store, org_id)
    return _enrich_limit_row(store, norm, at=now, tz_name=tz_name)


def get_limit(
    store,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
) -> dict[str, Any] | None:
    scope_type, scope_id = validate_scope(scope_type, scope_id)
    trigger_class = validate_trigger_class(trigger_class)
    window = validate_window(window)

    if store.is_memory:
        key = (org_id, scope_type, scope_id, trigger_class, window)
        with store.db.lock:
            row = store.db.limits.get(key)
            return _norm_limit_row(row) if row else None

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, scope_type, scope_id, trigger_class, "window", value, updated_by, updated_at
            FROM limits
            WHERE org_id = %s
              AND scope_type = %s
              AND scope_id = %s
              AND trigger_class = %s
              AND "window" = %s
            """,
            (org_id, scope_type, scope_id, trigger_class, window),
        ).fetchone()
    return _norm_limit_row(row) if row else None


def list_limits(
    store,
    org_id: str,
    *,
    scope_type: str | None = None,
    scope_id: str | None = None,
    trigger_class: str | None = None,
    window: str | None = None,
    at: datetime | None = None,
) -> list[dict[str, Any]]:
    if scope_type is not None and scope_type not in SCOPE_TYPES:
        raise ValueError(f"invalid scope_type: {scope_type!r}")
    if trigger_class is not None:
        validate_trigger_class(trigger_class)
    if window is not None:
        validate_window(window)

    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_limit_row(r)
                for r in store.db.limits.values()
                if r["org_id"] == org_id
                and (scope_type is None or r["scope_type"] == scope_type)
                and (scope_id is None or r["scope_id"] == scope_id)
                and (trigger_class is None or r["trigger_class"] == trigger_class)
                and (window is None or r["window"] == window)
            ]
            rows.sort(key=lambda r: (r["scope_type"], r["scope_id"], r["trigger_class"], r["window"]))
    else:
        clauses = ["org_id = %s"]
        params: list[Any] = [org_id]
        if scope_type is not None:
            clauses.append("scope_type = %s")
            params.append(scope_type)
        if scope_id is not None:
            clauses.append("scope_id = %s")
            params.append(scope_id)
        if trigger_class is not None:
            clauses.append("trigger_class = %s")
            params.append(trigger_class)
        if window is not None:
            clauses.append('"window" = %s')
            params.append(window)
        with store.connection() as conn:
            raw_rows = conn.execute(
                f"""
                SELECT org_id, scope_type, scope_id, trigger_class, "window", value, updated_by, updated_at
                FROM limits
                WHERE {' AND '.join(clauses)}
                ORDER BY scope_type ASC, scope_id ASC, trigger_class ASC, "window" ASC
                """,
                params,
            ).fetchall()
        rows = [_norm_limit_row(r) for r in raw_rows]

    now = _ensure_utc(at)
    tz_name = get_org_timezone(store, org_id)
    return [_enrich_limit_row(store, r, at=now, tz_name=tz_name) for r in rows]


def get_usage_counter(
    store,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    window_start: datetime,
) -> int:
    scope_type, scope_id = validate_scope(scope_type, scope_id)
    trigger_class = validate_trigger_class(trigger_class)
    window = validate_window(window)
    ws = _ensure_utc(window_start)

    if store.is_memory:
        key = (org_id, scope_type, scope_id, trigger_class, window, ws)
        with store.db.lock:
            row = store.db.usage_counters.get(key)
            return int(row["used"]) if row else 0

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT used
            FROM usage_counters
            WHERE org_id = %s
              AND scope_type = %s
              AND scope_id = %s
              AND trigger_class = %s
              AND "window" = %s
              AND window_start = %s
            """,
            (org_id, scope_type, scope_id, trigger_class, window, ws),
        ).fetchone()
    return int(row["used"]) if row else 0


def get_current_usage(
    store,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    *,
    at: datetime | None = None,
    tz_name: str | None = None,
) -> tuple[int, datetime, datetime]:
    """Return (used, window_start, resets_at) for the active window at `at`."""
    resolved_tz = tz_name if tz_name is not None else get_org_timezone(store, org_id)
    window_start, resets_at = window_bounds(_ensure_utc(at), window, resolved_tz)
    used = get_usage_counter(store, org_id, scope_type, scope_id, trigger_class, window, window_start)
    return used, window_start, resets_at


def scopes_for_unit(
    org_id: str,
    trigger_class: str,
    *,
    starter_id: str | None = None,
    worker_id: str | None = None,
) -> list[tuple[str, str]]:
    """Return every (scope_type, scope_id) whose usage_counters increment for one unit."""
    validate_trigger_class(trigger_class)
    scopes: list[tuple[str, str]] = [("org", org_id)]
    if trigger_class == "human" and starter_id:
        scopes.append(("member", str(starter_id)))
    elif trigger_class == "worker" and worker_id:
        scopes.append(("worker", str(worker_id)))
    return scopes


def increment_usage_counters_in_memory(
    db,
    org_id: str,
    scopes: Sequence[tuple[str, str]],
    trigger_class: str,
    at: datetime,
    *,
    tz_name: str | None = None,
    amount: int = 1,
) -> None:
    """Increment usage_counters in MemoryDatabase (caller must hold db.lock)."""
    validate_trigger_class(trigger_class)
    if amount <= 0:
        return
    if tz_name is None:
        org = db.orgs.get(org_id)
        tz_name = str(org.get("timezone")) if org and org.get("timezone") else DEFAULT_TIMEZONE
    utc_at = _ensure_utc(at)
    for scope_type, scope_id in scopes:
        scope_type, scope_id = validate_scope(scope_type, scope_id)
        for window in WINDOWS:
            ws = window_start_for(utc_at, window, tz_name)
            key = (org_id, scope_type, scope_id, trigger_class, window, ws)
            row = db.usage_counters.get(key)
            if row is None:
                db.usage_counters[key] = {
                    "org_id": org_id,
                    "scope_type": scope_type,
                    "scope_id": scope_id,
                    "trigger_class": trigger_class,
                    "window": window,
                    "window_start": ws,
                    "used": int(amount),
                }
            else:
                row["used"] = int(row["used"]) + int(amount)


def increment_usage_counters_on_conn(
    conn,
    org_id: str,
    scopes: Sequence[tuple[str, str]],
    trigger_class: str,
    at: datetime,
    *,
    tz_name: str | None = None,
    amount: int = 1,
) -> None:
    """Increment usage_counters inside an open Postgres transaction."""
    validate_trigger_class(trigger_class)
    if amount <= 0:
        return
    if tz_name is None:
        row = conn.execute("SELECT timezone FROM orgs WHERE org_id = %s", (org_id,)).fetchone()
        tz_name = str(row["timezone"]) if row and row.get("timezone") else DEFAULT_TIMEZONE
    utc_at = _ensure_utc(at)
    for scope_type, scope_id in scopes:
        scope_type, scope_id = validate_scope(scope_type, scope_id)
        for window in WINDOWS:
            ws = window_start_for(utc_at, window, tz_name)
            conn.execute(
                """
                INSERT INTO usage_counters (
                    org_id, scope_type, scope_id, trigger_class, "window", window_start, used
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (org_id, scope_type, scope_id, trigger_class, "window", window_start)
                DO UPDATE SET used = usage_counters.used + EXCLUDED.used
                """,
                (org_id, scope_type, scope_id, trigger_class, window, ws, int(amount)),
            )


def increment_usage_counters(
    store,
    org_id: str,
    scopes: Sequence[tuple[str, str]],
    trigger_class: str,
    *,
    at: datetime | None = None,
    amount: int = 1,
) -> None:
    """Increment usage_counters for all given scopes across day and month windows."""
    utc_at = _ensure_utc(at)
    if store.is_memory:
        with store.db.lock:
            increment_usage_counters_in_memory(store.db, org_id, scopes, trigger_class, utc_at, amount=amount)
        return
    with store.connection() as conn:
        increment_usage_counters_on_conn(conn, org_id, scopes, trigger_class, utc_at, amount=amount)


def has_headroom(
    store,
    org_id: str,
    scopes: Sequence[tuple[str, str]],
    trigger_class: str,
    *,
    at: datetime | None = None,
) -> HeadroomResult:
    """Check whether every (scope, window) for `trigger_class` has headroom.

    Returns a HeadroomResult with headroom=True/False and the first failing scope and window.
    Worker headroom requires both its daily and monthly windows to have headroom (REQ-WF-178).
    """
    validate_trigger_class(trigger_class)
    utc_at = _ensure_utc(at)
    tz_name = get_org_timezone(store, org_id)

    checks: list[WindowHeadroom] = []
    first_failure: WindowHeadroom | None = None

    for scope_type, scope_id in scopes:
        scope_type, scope_id = validate_scope(scope_type, scope_id)
        for window in WINDOWS:
            window_start, resets_at = window_bounds(utc_at, window, tz_name)
            limit_row = get_limit(store, org_id, scope_type, scope_id, trigger_class, window)
            value = limit_row["value"] if limit_row is not None else None
            used = get_usage_counter(store, org_id, scope_type, scope_id, trigger_class, window, window_start)
            check = evaluate_window_headroom(
                value,
                used,
                scope_type=scope_type,
                scope_id=scope_id,
                trigger_class=trigger_class,
                window=window,
                window_start=window_start,
                resets_at=resets_at,
            )
            checks.append(check)
            if not check.headroom and first_failure is None:
                first_failure = check

    if first_failure is not None:
        return HeadroomResult(
            headroom=False,
            state=first_failure.state,
            failed_scope_type=first_failure.scope_type,
            failed_scope_id=first_failure.scope_id,
            failed_window=first_failure.window,
            limit_value=first_failure.value,
            used=first_failure.used,
            resets_at=first_failure.resets_at,
            checks=tuple(checks),
        )

    all_unlimited = bool(checks) and all(c.state == "unlimited" for c in checks)
    return HeadroomResult(
        headroom=True,
        state="unlimited" if all_unlimited else "ok",
        checks=tuple(checks),
    )


__all__ = [
    "DEFAULT_TIMEZONE",
    "HeadroomResult",
    "SCOPE_TYPES",
    "TRIGGER_CLASSES",
    "UNLIMITED_LABEL",
    "WINDOWS",
    "WindowHeadroom",
    "evaluate_window_headroom",
    "get_current_usage",
    "get_limit",
    "get_org_timezone",
    "get_usage_counter",
    "has_headroom",
    "increment_usage_counters",
    "increment_usage_counters_in_memory",
    "increment_usage_counters_on_conn",
    "list_limits",
    "next_window_start_for",
    "scopes_for_unit",
    "set_limit",
    "set_org_timezone",
    "validate_limit_value",
    "validate_scope",
    "validate_timezone",
    "validate_trigger_class",
    "validate_window",
    "window_bounds",
    "window_start_for",
]
