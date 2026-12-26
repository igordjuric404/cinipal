"""Admin-only Event Log and Audit read API under /api/v1/events (M12-14, REQ-API-028, REQ-API-040).

Serves audit_events newest first with optional `type`, `start_time`, and `end_time` filters,
a default 24-hour window capped at 7 days, and a 100 requests/minute per-token rate limit.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, Request

from api.errors import ApiError, ErrorCode
from app.store import audit as store_audit
from app.store import trail as store_trail

from ..auth import Principal
from ..authz import require
from ..store import User

EVENTS_RATE_LIMIT = 100
EVENTS_RATE_WINDOW_SECONDS = 60
DEFAULT_EVENT_WINDOW = timedelta(hours=24)
MAX_EVENT_WINDOW = timedelta(days=7)

router = APIRouter()


@router.get("/api/v1/events/trails/{incident_id}")
def get_incident_trail(
    request: Request, incident_id: str, user: User = Depends(require("events.read")),
) -> dict:
    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if audit_store is None or user.org_id != org_id:
        return {"trail": [], "evidence": []}
    return store_trail.get_investigation_trail(audit_store, org_id, incident_id)


def parse_iso_utc(raw: str, param_name: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a timezone-aware UTC datetime, or raise 400."""
    text = (raw or "").strip()
    if not text:
        raise ApiError(ErrorCode.invalid_argument, f"{param_name} must be a valid ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ApiError(
            ErrorCode.invalid_argument,
            f"Invalid {param_name}: expected an ISO-8601 timestamp.",
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def resolve_time_range(
    start_time: str | None,
    end_time: str | None,
    *,
    now: datetime,
) -> tuple[datetime, datetime]:
    """Resolve and validate the [start, end] UTC window for event/audit reads (REQ-API-040).

    - No range defaults to the last 24 hours (`[now - 24h, now]`).
    - Only `start_time` sets `end = now`.
    - Only `end_time` sets `start = end - 24h`.
    - Reversed (`start > end`) or longer than 7 days raises 400 (`invalid_argument`).
    """
    now_utc = now.astimezone(timezone.utc) if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    if start_time is None and end_time is None:
        end = now_utc
        start = end - DEFAULT_EVENT_WINDOW
    elif start_time is not None and end_time is None:
        start = parse_iso_utc(start_time, "start_time")
        end = now_utc
    elif start_time is None and end_time is not None:
        end = parse_iso_utc(end_time, "end_time")
        start = end - DEFAULT_EVENT_WINDOW
    else:
        start = parse_iso_utc(start_time, "start_time")
        end = parse_iso_utc(end_time, "end_time")

    if start > end:
        raise ApiError(ErrorCode.invalid_argument, "start_time must not be after end_time.")
    if end - start > MAX_EVENT_WINDOW:
        raise ApiError(ErrorCode.invalid_argument, "Requested time range exceeds the 7-day maximum.")
    return start, end


@router.get("/api/v1/events")
def list_events(
    request: Request,
    event_type: str | None = Query(default=None, alias="type"),
    start_time: str | None = None,
    end_time: str | None = None,
    user: User = Depends(require("events.read")),
) -> dict:
    org_id = request.app.state.org_id
    now = request.app.state.sessions.clock()

    principal: Principal | None = getattr(request.state, "principal", None)
    token_key = principal.token_id if principal is not None and principal.token_id else f"user:{user.id}"
    decision = request.app.state.events_rate_limiter.check(org_id, f"events:{token_key}", now)
    if not decision.allowed:
        raise ApiError(
            ErrorCode.resource_exhausted,
            "Rate limit exceeded. Try again later.",
            retry_after=decision.retry_after,
        )

    if event_type is not None:
        event_type = event_type.strip()
        if not event_type:
            raise ApiError(ErrorCode.invalid_argument, "type must not be empty.")

    start_utc, end_utc = resolve_time_range(start_time, end_time, now=now)

    if user.org_id != org_id:
        return {
            "items": [],
            "total": 0,
            "start_time": start_utc.isoformat(),
            "end_time": end_utc.isoformat(),
        }

    audit_store = getattr(request.app.state, "audit_store", None)
    if audit_store is None:
        return {
            "items": [],
            "total": 0,
            "start_time": start_utc.isoformat(),
            "end_time": end_utc.isoformat(),
        }

    items = store_audit.list_audit_events(
        audit_store,
        org_id,
        activity_type=event_type,
        start_time=start_utc,
        end_time=end_utc,
        newest_first=True,
    )
    return {
        "items": items,
        "total": len(items),
        "start_time": start_utc.isoformat(),
        "end_time": end_utc.isoformat(),
    }
