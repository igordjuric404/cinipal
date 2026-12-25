"""Usage ledger and limit state routes for the Usage page (M12-11).

Mounted at `/api/v1/usage`, `/admin/usage` (Admin-only, `analytics.read`) and
`/api/v1/usage/me` (signed-in member's own usage, `investigations.read_own`).
Aggregates M12-03 `usage_events` by billable action and combines them with
M12-05 limit states and org allowance.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request

from analytics.query import format_utc, parse_window
from api.errors import ApiError, ErrorCode
from app import metering
from app.store import limits as store_limits

from ..authz import require
from ..store import User

router = APIRouter()


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        dt = value
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _aggregate_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    input_tokens = sum(int(e["input_tokens"]) for e in events)
    output_tokens = sum(int(e["output_tokens"]) for e in events)
    cache_read_tokens = sum(int(e["cache_read_tokens"]) for e in events)
    cache_write_tokens = sum(int(e["cache_write_tokens"]) for e in events)
    total_tokens = input_tokens + output_tokens + cache_read_tokens + cache_write_tokens
    num_turns = sum(int(e["num_turns"]) for e in events)

    all_reported = bool(events) and all(
        e.get("cost_basis") == "reported" and e.get("cost_usd") is not None for e in events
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

    return {
        "units": len(events),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_write_tokens": cache_write_tokens,
        "total_tokens": total_tokens,
        "num_turns": num_turns,
        "cost_usd": cost_usd,
        "cost_basis": cost_basis,
        "cost_available": cost_available,
        "cost_display": cost_display,
    }


def _build_by_action(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {action: [] for action in metering.BILLABLE_ACTIONS}
    for event in events:
        action = event.get("billable_action")
        if action in grouped:
            grouped[action].append(event)
    return [
        {"billable_action": action, **_aggregate_events(grouped[action])}
        for action in metering.BILLABLE_ACTIONS
    ]


def _build_allowance(
    all_limits: list[dict[str, Any]],
    total_units: int,
    *,
    now: datetime,
    tz_name: str,
) -> dict[str, Any]:
    org_monthly = [
        item for item in all_limits
        if item.get("scope_type") == "org" and item.get("window") == "month"
    ]
    finite = [item for item in org_monthly if item.get("value") is not None]
    _, resets_dt = store_limits.window_bounds(now, "month", tz_name)
    resets_at = org_monthly[0]["resets_at"] if org_monthly and org_monthly[0].get("resets_at") else format_utc(resets_dt)

    if finite:
        limit_val: int | None = sum(int(item["value"]) for item in finite)
        used = sum(int(item.get("used", 0)) for item in org_monthly)
        remaining: int | None = max(0, limit_val - used)
        used_pct: float | None = (
            round((used / limit_val) * 100.0, 1) if limit_val > 0 else (100.0 if used > 0 else 0.0)
        )
        label = str(limit_val)
    else:
        limit_val = None
        used = sum(int(item.get("used", 0)) for item in org_monthly) if org_monthly else total_units
        remaining = None
        used_pct = None
        label = store_limits.UNLIMITED_LABEL

    return {
        "limit": limit_val,
        "label": label,
        "used": used,
        "remaining": remaining,
        "used_pct": used_pct,
        "window": "month",
        "resets_at": resets_at,
    }


def _load_investigation_starters_and_users(
    store: Any,
    org_id: str,
) -> tuple[dict[str, str], dict[str, str]]:
    """Return (investigation_id -> starter_id, user_id -> email) for org_id."""
    inv_to_starter: dict[str, str] = {}
    user_emails: dict[str, str] = {}

    db = getattr(store, "db", None)
    if db is not None and not getattr(db, "is_memory", False) and hasattr(db, "connection"):
        with db.connection() as conn:
            u_rows = conn.execute(
                "SELECT id, email FROM users WHERE org_id = %s ORDER BY email ASC",
                (org_id,),
            ).fetchall()
            for r in u_rows:
                user_emails[str(r["id"])] = str(r["email"])
            i_rows = conn.execute(
                "SELECT id, starter_id FROM investigations WHERE org_id = %s AND starter_id IS NOT NULL AND starter_id <> ''",
                (org_id,),
            ).fetchall()
            for r in i_rows:
                inv_to_starter[str(r["id"])] = str(r["starter_id"])
        return inv_to_starter, user_emails

    lock = getattr(store, "lock", None)
    users_map = getattr(store, "users", None)
    invs_map = getattr(store, "investigations", None)
    if lock is not None:
        with lock:
            if isinstance(users_map, dict):
                for uid, u in users_map.items():
                    if getattr(u, "org_id", None) == org_id:
                        user_emails[str(uid)] = str(getattr(u, "email", uid))
            if isinstance(invs_map, dict):
                for iid, inv in invs_map.items():
                    if getattr(inv, "org_id", None) == org_id:
                        sid = getattr(inv, "starter_id", None)
                        if sid:
                            inv_to_starter[str(iid)] = str(sid)
    if db is not None and getattr(db, "is_memory", False):
        with db.db.lock:
            for iid, inv in db.db.investigations.items():
                if inv.get("org_id") == org_id and inv.get("starter_id"):
                    inv_to_starter[str(iid)] = str(inv["starter_id"])
    return inv_to_starter, user_emails


def _build_user_rows(
    events: list[dict[str, Any]],
    inv_to_starter: dict[str, str],
    user_emails: dict[str, str],
    *,
    only_user: User | None = None,
) -> list[dict[str, Any]]:
    stats: dict[str, dict[str, Any]] = {}

    if only_user is not None:
        stats[only_user.id] = {
            "user": {"id": only_user.id, "email": only_user.email},
            "investigations": 0,
            "chats": 0,
            "tokens": 0,
            "cost_usd_sum": 0.0,
            "all_reported": True,
            "has_events": False,
        }
    else:
        for uid, email in sorted(user_emails.items(), key=lambda item: item[1]):
            stats[uid] = {
                "user": {"id": uid, "email": email},
                "investigations": 0,
                "chats": 0,
                "tokens": 0,
                "cost_usd_sum": 0.0,
                "all_reported": True,
                "has_events": False,
            }

    for event in events:
        inv_id = event.get("investigation_id")
        uid = inv_to_starter.get(str(inv_id)) if inv_id else None
        if uid is None:
            continue
        if only_user is not None and uid != only_user.id:
            continue
        entry = stats.get(uid)
        if entry is None:
            entry = {
                "user": {"id": uid, "email": user_emails.get(uid, uid)},
                "investigations": 0,
                "chats": 0,
                "tokens": 0,
                "cost_usd_sum": 0.0,
                "all_reported": True,
                "has_events": False,
            }
            stats[uid] = entry
        action = event.get("billable_action")
        if action == "chat":
            entry["chats"] += 1
        else:
            entry["investigations"] += 1
        tokens = (
            int(event["input_tokens"])
            + int(event["output_tokens"])
            + int(event["cache_read_tokens"])
            + int(event["cache_write_tokens"])
        )
        entry["tokens"] += tokens
        entry["has_events"] = True
        if event.get("cost_basis") == "reported" and event.get("cost_usd") is not None:
            entry["cost_usd_sum"] += float(event["cost_usd"])
        else:
            entry["all_reported"] = False

    rows: list[dict[str, Any]] = []
    for entry in stats.values():
        cost_usd = round(entry["cost_usd_sum"], 6) if (entry["has_events"] and entry["all_reported"]) else None
        rows.append({
            "user": entry["user"],
            "investigations": entry["investigations"],
            "chats": entry["chats"],
            "tokens": entry["tokens"],
            "cost_usd": cost_usd,
        })
    rows.sort(key=lambda r: (-r["tokens"], r["user"]["email"]))
    return rows


def _filter_events_by_window(
    events: list[dict[str, Any]],
    window: str | None,
    *,
    now: datetime,
) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
    if not window or window.strip().lower() == "all":
        return events, None
    try:
        start_utc, end_utc = parse_window(window, now=now)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    filtered = [
        e for e in events
        if e.get("created_at") is not None and start_utc <= _as_utc(e["created_at"]) < end_utc
    ]
    return filtered, {"start": format_utc(start_utc), "end": format_utc(end_utc)}


def _build_usage_response(
    request: Request,
    user: User,
    *,
    window: str | None = None,
    scope: str = "org",
) -> dict[str, Any]:
    now = request.app.state.sessions.clock()
    org_id = request.app.state.org_id
    limit_store = request.app.state.limit_store

    if limit_store is None or user.org_id != org_id:
        _, resets_dt = store_limits.window_bounds(now, "month", store_limits.DEFAULT_TIMEZONE)
        empty_by_action = _build_by_action([])
        return {
            "org_id": user.org_id,
            "source": "not_metered" if limit_store is None else "metered",
            "timezone": store_limits.DEFAULT_TIMEZONE,
            "window": None,
            "totals": _aggregate_events([]),
            "by_action": empty_by_action,
            "allowance": {
                "limit": None,
                "label": store_limits.UNLIMITED_LABEL,
                "used": 0,
                "remaining": None,
                "used_pct": None,
                "window": "month",
                "resets_at": format_utc(resets_dt),
            },
            "limits": [],
            "warnings": [],
            "rows": [] if scope == "org" else [
                {"user": {"id": user.id, "email": user.email}, "investigations": 0, "chats": 0, "tokens": 0, "cost_usd": None}
            ],
        }

    all_events = metering.list_usage_events(limit_store, org_id)
    windowed_events, window_info = _filter_events_by_window(all_events, window, now=now)
    inv_to_starter, user_emails = _load_investigation_starters_and_users(request.app.state.store, org_id)

    tz_name = store_limits.get_org_timezone(limit_store, org_id)
    all_limits = store_limits.list_limits(limit_store, org_id, at=now)

    if scope == "me":
        scoped_events = [
            e for e in windowed_events
            if e.get("investigation_id") and inv_to_starter.get(str(e["investigation_id"])) == user.id
        ]
        visible_limits = [
            item for item in all_limits
            if item.get("scope_type") == "member" and item.get("scope_id") == user.id
        ]
        rows = _build_user_rows(scoped_events, inv_to_starter, user_emails, only_user=user)
    else:
        scoped_events = windowed_events
        visible_limits = all_limits
        rows = _build_user_rows(scoped_events, inv_to_starter, user_emails)

    by_action = _build_by_action(scoped_events)
    totals = _aggregate_events(scoped_events)
    allowance = _build_allowance(all_limits, totals["units"], now=now, tz_name=tz_name)
    warnings = [item["warning"] for item in visible_limits if item.get("warning")]

    return {
        "org_id": org_id,
        "source": "metered",
        "timezone": tz_name,
        "window": window_info,
        "totals": totals,
        "by_action": by_action,
        "allowance": allowance,
        "limits": visible_limits,
        "warnings": warnings,
        "rows": rows,
    }


def _org_usage_handler(
    request: Request,
    window: str | None = None,
    user: User = Depends(require("analytics.read")),
) -> dict[str, Any]:
    return _build_usage_response(request, user, window=window, scope="org")


def _my_usage_handler(
    request: Request,
    window: str | None = None,
    user: User = Depends(require("investigations.read_own")),
) -> dict[str, Any]:
    return _build_usage_response(request, user, window=window, scope="me")


router.add_api_route("/api/v1/usage", _org_usage_handler, methods=["GET"])
router.add_api_route("/admin/usage", _org_usage_handler, methods=["GET"])
router.add_api_route("/api/v1/usage/me", _my_usage_handler, methods=["GET"])
