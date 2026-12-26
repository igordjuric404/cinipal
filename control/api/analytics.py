"""Admin analytics summary and sessions drill-down routes (M12-10).

Mounted under `/admin/analytics/*` (control plane path until M11 lands) and
`/api/v1/analytics/*`. Admin-only (`analytics.read`).
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from analytics.query import (
    DEFAULT_TOP_LIMIT,
    format_utc,
    get_analytics_summary,
    list_metric_sessions,
    parse_window,
    previous_window,
)
from api.errors import ApiError, ErrorCode

from ..authz import require
from ..store import User
from .sessions import decode_cursor, encode_cursor

router = APIRouter()


def _resolve_window(request: Request, window: str | None) -> tuple:
    now = request.app.state.sessions.clock()
    try:
        return parse_window(window, now=now)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc


def _sessions_handler(
    request: Request,
    metric: str = "sessions",
    window: str = "7d",
    sort: str = "-started_at",
    value: str | None = None,
    period: str = "current",
    cursor: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    user: User = Depends(require("analytics.read")),
) -> dict:
    start_utc, end_utc = _resolve_window(request, window)
    org_id = request.app.state.org_id
    if user.org_id != org_id:
        eff_start, eff_end = previous_window(start_utc, end_utc) if period == "previous" else (start_utc, end_utc)
        return {
            "metric": metric or "sessions",
            "period": period,
            "sort": sort,
            "window": {"start": format_utc(eff_start), "end": format_utc(eff_end)},
            "total": 0,
            "items": [],
            "next_cursor": None,
        }
    try:
        after = None
        if cursor:
            stamp, row_id = decode_cursor(cursor)
            if stamp.tzinfo is None:
                raise ValueError("Pagination cursor must include a time zone.")
            after = (stamp, str(UUID(row_id)))
        items = list_metric_sessions(
            request.app.state.store,
            org_id,
            metric=metric,
            start=start_utc,
            end=end_utc,
            sort=sort,
            value=value,
            period=period,
            after=after,
            limit=limit + 1,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    eff_start, eff_end = previous_window(start_utc, end_utc) if period == "previous" else (start_utc, end_utc)
    next_cursor = None
    if len(items) > limit:
        last = items[limit - 1]
        next_cursor = encode_cursor(datetime.fromisoformat(last["started_at"]), last["id"])
    items = items[:limit]
    return {
        "metric": metric or "sessions",
        "period": period,
        "sort": sort,
        "window": {"start": format_utc(eff_start), "end": format_utc(eff_end)},
        "total": len(items),
        "items": items,
        "next_cursor": next_cursor,
    }


def _summary_handler(
    request: Request,
    window: str = "7d",
    top_limit: int = DEFAULT_TOP_LIMIT,
    user: User = Depends(require("analytics.read")),
) -> dict:
    if top_limit < 1 or top_limit > 100:
        raise ApiError(ErrorCode.invalid_argument, "top_limit must be between 1 and 100.")
    start_utc, end_utc = _resolve_window(request, window)
    org_id = request.app.state.org_id
    if user.org_id != org_id:
        return get_analytics_summary([], org_id, start_utc, end_utc, top_limit=top_limit)
    return get_analytics_summary(
        request.app.state.store,
        org_id,
        start_utc,
        end_utc,
        top_limit=top_limit,
    )


router.add_api_route("/admin/analytics/sessions", _sessions_handler, methods=["GET"])
router.add_api_route("/api/v1/analytics/sessions", _sessions_handler, methods=["GET"])
router.add_api_route("/admin/analytics/summary", _summary_handler, methods=["GET"])
router.add_api_route("/api/v1/analytics/summary", _summary_handler, methods=["GET"])
