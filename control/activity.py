"""Activity tab query, M03-to-spec status mapping, 90-day range validation, and CSV export (M12-13).

Covers REQ-WEB-020, REQ-WF-093, and REQ-GEN-005.

Product decision — status mapping from M03 / M12-01 states to the seven spec statuses
(also recorded in docs/product/gaps/08-visibility-commercial-gaps.md):
  - pending / requested / action_proposed                -> needs_approval ("Needs approval")
  - approved / running / in_progress / action_approved   -> running        ("Running")
  - executed / action_executed (applied/no_op/partial)   -> executed       ("Executed")
  - failed / unknown / action_failed / action_unknown    -> failed         ("Failed")
    (note: the row's `outcome` column preserves "unknown" vs "failed" vs "not_applied")
  - blocked / policy_applied == "blocked" / RBAC denial  -> blocked        ("Blocked")
  - denied / rejected / dismissed / action_rejected      -> dismissed      ("Dismissed")
  - expired / ended / action_expired                     -> expired        ("Expired")
"""

from __future__ import annotations

import base64
import csv
import io
import re
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta, timezone

from app.store import action_history as store_action_history
from app.store import audit as store_audit
from app.store.db import now_utc, to_iso

MAX_RANGE_DAYS = 90
MAX_ACTION_PAGE = 1000

ACTIVITY_STATUSES: tuple[str, ...] = (
    "needs_approval",
    "running",
    "executed",
    "failed",
    "blocked",
    "dismissed",
    "expired",
)

ACTIVITY_STATUS_LABELS: dict[str, str] = {
    "needs_approval": "Needs approval",
    "running": "Running",
    "executed": "Executed",
    "failed": "Failed",
    "blocked": "Blocked",
    "dismissed": "Dismissed",
    "expired": "Expired",
}

M03_TO_ACTIVITY_STATUS: dict[str, str] = {
    "pending": "needs_approval",
    "requested": "needs_approval",
    "needs_approval": "needs_approval",
    "approved": "running",
    "running": "running",
    "in_progress": "running",
    "executed": "executed",
    "failed": "failed",
    "unknown": "failed",
    "blocked": "blocked",
    "denied": "dismissed",
    "rejected": "dismissed",
    "dismissed": "dismissed",
    "expired": "expired",
    "ended": "expired",
}

_AUDIT_ACTIVITY_TO_STATUS: dict[str, str] = {
    "action_proposed": "needs_approval",
    "action_requested": "needs_approval",
    "action_approved": "running",
    "action_started": "running",
    "action_executed": "executed",
    "action_result": "executed",
    "action_failed": "failed",
    "action_unknown": "failed",
    "action_blocked": "blocked",
    "policy_blocked": "blocked",
    "action_rejected": "dismissed",
    "action_dismissed": "dismissed",
    "action_expired": "expired",
}

_BLOCKED_DENIAL_REASONS: frozenset[str] = frozenset({
    "blocked",
    "policy_blocked",
    "not_linked",
    "bot",
    "no_run_right",
    "missing_action_rights",
})

_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ACTIVITY_CSV_HEADERS: tuple[str, ...] = (
    "Time (UTC)",
    "Integration",
    "Action",
    "Investigation",
    "Requested by",
    "Status",
    "Approver",
    "Outcome",
)

AUDIT_CSV_HEADERS: tuple[str, ...] = (
    "Time (UTC)",
    "Event ID",
    "Category",
    "Activity Type",
    "Integration",
    "Action",
    "Investigation",
    "Proposal ID",
    "Requested by",
    "Approver",
    "Policy Applied",
    "Origin",
    "Alert ID",
    "Status",
    "Outcome",
)


def normalize_status_filter(status: str | None) -> str | None:
    """Validate and normalize a status query parameter against the seven spec statuses."""
    if status is None or not status.strip():
        return None
    norm = status.strip().lower()
    if norm not in ACTIVITY_STATUS_LABELS:
        valid = ", ".join(ACTIVITY_STATUSES)
        raise ValueError(f"Unknown status {status!r}. Expected one of: {valid}.")
    return norm


def map_to_activity_status(
    status: str | None,
    *,
    outcome: str | None = None,
    policy_applied: str | None = None,
    denial_reason: str | None = None,
    activity_type: str | None = None,
) -> str:
    """Map an M03 / M12-01 action state onto one of the seven spec Activity statuses."""
    policy_norm = (policy_applied or "").strip().lower()
    denial_norm = (denial_reason or "").strip().lower()
    act_norm = (activity_type or "").strip().lower()
    status_norm = (status or "").strip().lower()
    outcome_norm = (outcome or "").strip().lower()

    if (
        policy_norm == "blocked"
        or denial_norm in _BLOCKED_DENIAL_REASONS
        or act_norm in ("action_blocked", "policy_blocked")
        or status_norm == "blocked"
    ):
        return "blocked"

    if act_norm == "action_expired" or status_norm in ("expired", "ended"):
        return "expired"

    if act_norm in ("action_result", "action_executed") or status_norm == "executed":
        if outcome_norm in ("failed", "not_applied", "unknown"):
            return "failed"
        return "executed"

    if act_norm in _AUDIT_ACTIVITY_TO_STATUS:
        return _AUDIT_ACTIVITY_TO_STATUS[act_norm]

    if status_norm in M03_TO_ACTIVITY_STATUS:
        return M03_TO_ACTIVITY_STATUS[status_norm]

    if outcome_norm in ("failed", "not_applied", "unknown"):
        return "failed"
    if outcome_norm in ("applied", "no_op", "partially_applied"):
        return "executed"
    return "needs_approval"


def _parse_utc_timestamp(raw: str | datetime) -> datetime:
    if isinstance(raw, datetime):
        parsed = raw
    else:
        text = raw.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _parse_bound(raw: str, *, is_end: bool) -> tuple[datetime, bool]:
    """Parse an ISO-8601 date or timestamp bound. Returns (utc_dt, is_date_only)."""
    text = raw.strip()
    if _DATE_ONLY_RE.match(text):
        d = date.fromisoformat(text)
        dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        return dt, True
    try:
        dt = _parse_utc_timestamp(text)
    except ValueError as exc:
        label = "end" if is_end else "start"
        raise ValueError(f"Invalid {label} date/time {raw!r}; expected ISO-8601.") from exc
    return dt, False


def resolve_date_range(
    start: str | None = None,
    end: str | None = None,
    *,
    days: int | None = None,
    now: datetime | None = None,
) -> tuple[datetime, datetime, bool]:
    """Validate and resolve a date range capped at MAX_RANGE_DAYS (90 days).

    Returns (start_utc, end_utc, end_exclusive). Raises ValueError on invalid or > 90-day range.
    """
    current = (now or now_utc()).astimezone(timezone.utc)
    max_delta = timedelta(days=MAX_RANGE_DAYS)

    if days is not None:
        if days < 1:
            raise ValueError("Date range must be at least 1 day.")
        if days > MAX_RANGE_DAYS:
            raise ValueError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")
        return current - timedelta(days=days), current, False

    if not start and not end:
        return current - max_delta, current, False

    start_dt: datetime | None = None
    start_date_only = False
    end_dt: datetime | None = None
    end_date_only = False

    if start:
        start_dt, start_date_only = _parse_bound(start, is_end=False)
    if end:
        end_dt, end_date_only = _parse_bound(end, is_end=True)

    if start_dt is not None and end_dt is not None:
        if start_date_only and end_date_only:
            if end_dt < start_dt:
                raise ValueError("End date must be on or after start date.")
            if (end_dt - start_dt) > max_delta:
                raise ValueError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")
            return start_dt, end_dt + timedelta(days=1), True

        eff_end = (end_dt + timedelta(days=1)) if end_date_only else end_dt
        if eff_end < start_dt:
            raise ValueError("End time must be on or after start time.")
        if (eff_end - start_dt) > max_delta:
            raise ValueError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")
        return start_dt, eff_end, end_date_only

    if start_dt is not None:
        if current < start_dt:
            raise ValueError("Start time cannot be in the future.")
        if (current - start_dt) > max_delta:
            raise ValueError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")
        return start_dt, current, False

    assert end_dt is not None
    if end_date_only:
        return end_dt - max_delta, end_dt + timedelta(days=1), True
    return end_dt - max_delta, end_dt, False


def _in_range(ts: str | None, start_utc: datetime, end_utc: datetime, end_exclusive: bool) -> bool:
    if not ts:
        return False
    try:
        dt = _parse_utc_timestamp(ts)
    except ValueError:
        return False
    if dt < start_utc:
        return False
    return dt < end_utc if end_exclusive else dt <= end_utc


def _derive_entry_activity_status(entry: dict) -> str:
    events = entry.get("audit_events") or []
    last_act = None
    for ev in events:
        if ev.get("activity_type"):
            last_act = ev["activity_type"]
    return map_to_activity_status(
        entry.get("status"),
        outcome=entry.get("outcome"),
        policy_applied=entry.get("policy_applied"),
        activity_type=last_act,
    )


def _format_utc(ts: str | datetime | None) -> str:
    if not ts:
        return ""
    return to_iso(_parse_utc_timestamp(ts), timespec="seconds")


def query_activity(
    store,
    org_id: str,
    *,
    status: str | None = None,
    requester: str | None = None,
    action: str | None = None,
    integration: str | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    now: datetime | None = None,
) -> list[dict]:
    """Query grouped action activity rows with status, requester, action, integration, and 90-day filters."""
    status_filter = normalize_status_filter(status)
    start_utc, end_utc, end_exclusive = resolve_date_range(start, end, days=days, now=now)
    requester_norm = requester.strip().lower() if requester and requester.strip() else None
    action_norm = action.strip().lower() if action and action.strip() else None
    integration_norm = integration.strip().lower() if integration and integration.strip() else None

    entries = store_action_history.list_action_history_grouped(store, org_id)
    rows: list[dict] = []
    for entry in entries:
        ts = entry.get("created_at") or entry.get("updated_at")
        if not _in_range(ts, start_utc, end_utc, end_exclusive):
            continue

        mapped_status = _derive_entry_activity_status(entry)
        if status_filter is not None and mapped_status != status_filter:
            continue

        requested_by = entry.get("requester_id") or ""
        if requester_norm is not None and requested_by.strip().lower() != requester_norm:
            continue

        tool = entry.get("tool") or ""
        if action_norm is not None and tool.strip().lower() != action_norm:
            continue

        integ = entry.get("integration_key") or "orders-sync"
        if integration_norm is not None and integ.strip().lower() != integration_norm:
            continue

        histories = entry.get("history_entries") or []
        reason = ""
        if histories:
            reason = histories[0].get("reason") or ""
        rows.append({
            "id": entry["proposal_id"],
            "time": _format_utc(ts),
            "integration": integ,
            "action": tool,
            "investigation_id": entry.get("investigation_id") or "",
            "requested_by": requested_by,
            "status": mapped_status,
            "approver_id": entry.get("approver_id"),
            "outcome": entry.get("outcome"),
            "policy_applied": entry.get("policy_applied") or "none",
            "origin": entry.get("origin"),
            "alert_id": entry.get("alert_id"),
            "reason": reason,
        })

    rows.sort(key=lambda r: (r["time"], r["id"]), reverse=True)
    return rows


def query_audit_rows(
    store,
    org_id: str,
    *,
    status: str | None = None,
    requester: str | None = None,
    action: str | None = None,
    integration: str | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    now: datetime | None = None,
) -> list[dict]:
    """Query raw M12-01 audit_events rows with the same Activity filters and 90-day range validation."""
    status_filter = normalize_status_filter(status)
    start_utc, end_utc, end_exclusive = resolve_date_range(start, end, days=days, now=now)
    requester_norm = requester.strip().lower() if requester and requester.strip() else None
    action_norm = action.strip().lower() if action and action.strip() else None
    integration_norm = integration.strip().lower() if integration and integration.strip() else None

    events = store_audit.list_audit_events(store, org_id)
    rows: list[dict] = []
    for ev in events:
        ts = ev.get("time")
        if not _in_range(ts, start_utc, end_utc, end_exclusive):
            continue

        mapped_status = map_to_activity_status(
            None,
            outcome=ev.get("outcome"),
            policy_applied=ev.get("policy_applied"),
            activity_type=ev.get("activity_type"),
        )
        if status_filter is not None and mapped_status != status_filter:
            continue

        requested_by = ev.get("requester_id") or ev.get("actor") or ""
        if requester_norm is not None and requested_by.strip().lower() != requester_norm:
            continue

        tool = ev.get("tool") or ""
        if action_norm is not None and tool.strip().lower() != action_norm:
            continue

        integ = ev.get("integration_key") or ""
        if integration_norm is not None and integ.strip().lower() != integration_norm:
            continue

        rows.append({
            "event_id": ev.get("event_id") or "",
            "time": _format_utc(ts),
            "category": ev.get("category") or "",
            "activity_type": ev.get("activity_type") or "",
            "integration": integ,
            "action": tool,
            "investigation_id": ev.get("investigation_id") or "",
            "proposal_id": ev.get("proposal_id") or ev.get("action_id") or "",
            "requested_by": requested_by,
            "approver_id": ev.get("approver_id") or "",
            "policy_applied": ev.get("policy_applied") or "",
            "origin": ev.get("origin") or "",
            "alert_id": ev.get("alert_id") or "",
            "status": mapped_status,
            "outcome": ev.get("outcome") or "",
        })

    rows.sort(key=lambda r: (r["time"], r["event_id"]), reverse=True)
    return rows


def encode_action_cursor(time: str, action_id: str) -> str:
    raw = f"{time}|{action_id}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_action_cursor(cursor: str) -> tuple[str, str]:
    padded = cursor + ("=" * (-len(cursor) % 4))
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Invalid cursor.") from exc
    time, sep, action_id = raw.partition("|")
    if not sep or not time or not action_id:
        raise ValueError("Invalid cursor.")
    return time, action_id


def resolve_action_limit(limit: int | None) -> int:
    if limit is None:
        return MAX_ACTION_PAGE
    if limit < 1 or limit > MAX_ACTION_PAGE:
        raise ValueError(f"limit must be between 1 and {MAX_ACTION_PAGE}.")
    return limit


def page_action_rows(rows: list[dict], *, limit: int | None = None, cursor: str | None = None) -> dict:
    """Slice newest-first rows. `next_cursor` is set whenever more rows remain, even on a short page."""
    page_size = resolve_action_limit(limit)
    start = 0
    if cursor:
        cursor_time, cursor_id = decode_action_cursor(cursor)
        start = next(
            (index + 1 for index, row in enumerate(rows) if row["time"] == cursor_time and row["id"] == cursor_id),
            None,
        )
        if start is None:
            raise ValueError("Invalid cursor.")
    page = rows[start:start + page_size]
    next_cursor = None
    if start + page_size < len(rows) and page:
        next_cursor = encode_action_cursor(page[-1]["time"], page[-1]["id"])
    return {"items": page, "next_cursor": next_cursor, "total": len(rows)}


def follow_action_pages(fetch: Callable[[str | None], dict]) -> list[dict]:
    """Keep requesting pages until `next_cursor` is null, even when a page is shorter than `limit`."""
    items: list[dict] = []
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        page = fetch(cursor)
        items.extend(page.get("items") or [])
        cursor = page.get("next_cursor")
        if not cursor:
            return items
        if cursor in seen:
            raise RuntimeError("action page cursor did not advance")
        seen.add(cursor)


def _matches_search(row: dict, query: str | None) -> bool:
    if not query or not query.strip():
        return True
    needle = query.strip().lower()
    haystack = " ".join(
        str(row.get(key) or "") for key in ("action", "integration", "reason", "id")
    ).lower()
    return needle in haystack


def visible_to_actor(row: dict, *, user_id: str, email: str, can_approve: bool) -> bool:
    identities = {user_id.strip().lower(), email.strip().lower()} - {""}
    requester = str(row.get("requested_by") or "").strip().lower()
    approver = str(row.get("approver_id") or "").strip().lower()
    if requester in identities or approver in identities:
        return True
    return can_approve and row.get("status") == "needs_approval"


def query_actions(
    store,
    org_id: str,
    *,
    status: str | None = None,
    requester: str | None = None,
    q: str | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    now: datetime | None = None,
    limit: int | None = None,
    cursor: str | None = None,
    viewer_id: str | None = None,
    viewer_email: str | None = None,
    viewer_can_approve: bool = False,
) -> dict:
    """Paged actions query: newest first, 90-day window, status/requester/search filters."""
    rows = query_activity(
        store, org_id, status=status, requester=requester, start=start, end=end, days=days, now=now,
    )
    rows = [row for row in rows if _matches_search(row, q)]
    if viewer_id is not None or viewer_email is not None:
        rows = [
            row for row in rows
            if visible_to_actor(
                row,
                user_id=viewer_id or "",
                email=viewer_email or "",
                can_approve=viewer_can_approve,
            )
        ]
    return page_action_rows(rows, limit=limit, cursor=cursor)


def action_record(entry: dict) -> dict:
    """VIS-041 record: what, why, who, result, and source."""
    histories = entry.get("history_entries") or []
    history = histories[0] if histories else {}
    content = history.get("content") if isinstance(history.get("content"), dict) else {}
    events = entry.get("audit_events") or []
    task_id = next((ev.get("task_id") for ev in events if ev.get("task_id")), None)
    mapped = map_to_activity_status(
        entry.get("status"),
        outcome=entry.get("outcome"),
        policy_applied=entry.get("policy_applied"),
    )
    return {
        "action_id": entry["proposal_id"],
        "what": {
            "tool": entry.get("tool"),
            "args": content.get("args", content),
            "target": entry.get("integration_key"),
        },
        "why": {
            "reason": history.get("reason") or "",
            "source": entry.get("origin"),
        },
        "who": {
            "requester": entry.get("requester_id"),
            "approver": entry.get("approver_id"),
        },
        "result": {
            "outcome": entry.get("outcome"),
            "status": mapped,
        },
        "source": {
            "investigation_id": entry.get("investigation_id"),
            "alert_id": entry.get("alert_id"),
            "task_id": task_id,
        },
    }


def build_activity_csv(rows: Iterable[dict]) -> str:
    """Serialize Activity rows to RFC 4180 UTF-8 CSV with header row, Approver, and Outcome."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(ACTIVITY_CSV_HEADERS)
    for row in rows:
        status_code = row.get("status") or ""
        status_label = ACTIVITY_STATUS_LABELS.get(status_code, status_code)
        writer.writerow([
            row.get("time") or "",
            row.get("integration") or "",
            row.get("action") or "",
            row.get("investigation_id") or "",
            row.get("requested_by") or "",
            status_label,
            row.get("approver_id") or "",
            row.get("outcome") or "",
        ])
    return buf.getvalue()


def build_audit_csv(rows: Iterable[dict]) -> str:
    """Serialize raw M12-01 audit_events rows to RFC 4180 UTF-8 CSV with Approver and Outcome."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(AUDIT_CSV_HEADERS)
    for row in rows:
        status_code = row.get("status") or ""
        status_label = ACTIVITY_STATUS_LABELS.get(status_code, status_code)
        writer.writerow([
            row.get("time") or "",
            row.get("event_id") or "",
            row.get("category") or "",
            row.get("activity_type") or "",
            row.get("integration") or "",
            row.get("action") or "",
            row.get("investigation_id") or "",
            row.get("proposal_id") or "",
            row.get("requested_by") or "",
            row.get("approver_id") or "",
            row.get("policy_applied") or "",
            row.get("origin") or "",
            row.get("alert_id") or "",
            status_label,
            row.get("outcome") or "",
        ])
    return buf.getvalue()
