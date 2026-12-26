"""Derive investigation milestones from report revisions (M07-07)."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

from .store import events as store_events
from .store import investigations as store_investigations
from .store import revisions as store_revisions
from .store.db import to_iso

WAIT_START_TYPES = frozenset({"fix_proposed"})
WAIT_END_TYPES = frozenset({"fix_approved", "fix_denied"})
CONFIRM_START = "root_cause_posted"
CONFIRM_END = "root_cause_confirmed"


def _as_datetime(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def _seconds_between(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds()))


def revision_lists_hypothesis(content: dict) -> bool:
    hypotheses = content.get("hypotheses")
    if isinstance(hypotheses, list) and any(isinstance(item, dict) or isinstance(item, str) for item in hypotheses):
        return True
    return False


def revision_root_cause(content: dict) -> str:
    root = content.get("root_cause")
    if isinstance(root, str):
        return root.strip()
    if not isinstance(root, dict):
        return ""
    summary = str(root.get("summary") or "").strip()
    component = str(root.get("component") or "").strip()
    if summary or component:
        return f"{component}:{summary}"
    return ""


def first_hypothesis_revision(revisions: list[dict]) -> dict | None:
    for row in revisions:
        if revision_lists_hypothesis(row.get("content") or {}):
            return row
    return None


def converged_root_cause_revision(revisions: list[dict]) -> dict | None:
    """First revision after which the root cause no longer changes."""
    if not revisions:
        return None
    causes = [revision_root_cause(row.get("content") or {}) for row in revisions]
    final = ""
    for cause in reversed(causes):
        if cause:
            final = cause
            break
    if not final:
        return revisions[-1]
    for index, cause in enumerate(causes):
        later = causes[index:]
        if cause == final and all(item == final or item == "" for item in later):
            return revisions[index]
    return revisions[-1]


def investigation_end_revision(revisions: list[dict]) -> dict | None:
    if not revisions:
        return None
    for row in reversed(revisions):
        content = row.get("content") or {}
        if row.get("reason") == "final_findings" or content.get("finished") is True or content.get("investigation_end"):
            return row
    return revisions[-1]


def wait_intervals(events: list[dict]) -> list[tuple[datetime, datetime]]:
    """Human-wait intervals: fix proposal to decision, and confirm wait to confirmation."""
    intervals: list[tuple[datetime, datetime]] = []
    pending_fix: datetime | None = None
    pending_confirm: datetime | None = None
    confirm_needed = False
    for event in events:
        kind = event.get("type")
        at = _as_datetime(event.get("ts"))
        if at is None:
            continue
        data = event.get("data") or {}
        if kind in WAIT_START_TYPES:
            pending_fix = at
        elif kind in WAIT_END_TYPES and pending_fix is not None:
            if at >= pending_fix:
                intervals.append((pending_fix, at))
            pending_fix = None
        elif kind == CONFIRM_START:
            analysis = data.get("analysis") if isinstance(data.get("analysis"), dict) else {}
            confidence = str((analysis or {}).get("confidence") or data.get("confidence") or "").lower()
            confirm_needed = confidence == "low" or bool(data.get("needs_confirmation"))
            if confirm_needed:
                pending_confirm = at
        elif kind == CONFIRM_END and pending_confirm is not None:
            if at >= pending_confirm:
                intervals.append((pending_confirm, at))
            pending_confirm = None
            confirm_needed = False
    return intervals


def excluded_wait_seconds(
    intervals: list[tuple[datetime, datetime]],
    *,
    start: datetime,
    end: datetime,
    open_until: datetime | None = None,
    open_start: datetime | None = None,
) -> int:
    total = 0
    for wait_start, wait_end in intervals:
        overlap_start = max(wait_start, start)
        overlap_end = min(wait_end, end)
        if overlap_end > overlap_start:
            total += _seconds_between(overlap_start, overlap_end)
    if open_start is not None and open_until is not None:
        overlap_start = max(open_start, start)
        overlap_end = min(open_until, end)
        if overlap_end > overlap_start:
            total += _seconds_between(overlap_start, overlap_end)
    return total


def _open_confirm_start(events: list[dict]) -> datetime | None:
    pending = None
    needed = False
    for event in events:
        kind = event.get("type")
        at = _as_datetime(event.get("ts"))
        data = event.get("data") or {}
        if kind == CONFIRM_START:
            analysis = data.get("analysis") if isinstance(data.get("analysis"), dict) else {}
            confidence = str((analysis or {}).get("confidence") or data.get("confidence") or "").lower()
            needed = confidence == "low" or bool(data.get("needs_confirmation"))
            pending = at if needed else None
        elif kind == CONFIRM_END:
            pending = None
            needed = False
    return pending


def _open_fix_start(events: list[dict]) -> datetime | None:
    pending = None
    for event in events:
        kind = event.get("type")
        at = _as_datetime(event.get("ts"))
        if kind in WAIT_START_TYPES:
            pending = at
        elif kind in WAIT_END_TYPES:
            pending = None
    return pending


def elapsed_for(
    *,
    start: datetime,
    at: datetime,
    intervals: list[tuple[datetime, datetime]],
    events: list[dict],
) -> tuple[int, int]:
    open_starts = [stamp for stamp in (_open_fix_start(events), _open_confirm_start(events)) if stamp is not None]
    excluded = excluded_wait_seconds(intervals, start=start, end=at)
    for open_start in open_starts:
        excluded += excluded_wait_seconds([], start=start, end=at, open_start=open_start, open_until=at)
    raw = _seconds_between(start, at)
    return max(0, raw - excluded), excluded


def _milestone_row(kind: str, at: datetime, elapsed: int, excluded: int, measured: bool) -> dict:
    return {
        "kind": kind,
        "at": at,
        "elapsed_seconds": elapsed,
        "excluded_wait_seconds": excluded,
        "measured": measured,
    }


def derive_from_revisions(
    revisions: list[dict],
    *,
    start: datetime,
    events: list[dict],
) -> list[dict]:
    intervals = wait_intervals(events)
    rows: list[dict] = []
    first = first_hypothesis_revision(revisions)
    if first is not None:
        at = _as_datetime(first["created_at"]) or start
        elapsed, excluded = elapsed_for(start=start, at=at, intervals=intervals, events=events)
        rows.append(_milestone_row("first_hypothesis", at, elapsed, excluded, True))
    converged = converged_root_cause_revision(revisions)
    if converged is not None:
        at = _as_datetime(converged["created_at"]) or start
        elapsed, excluded = elapsed_for(start=start, at=at, intervals=intervals, events=events)
        rows.append(_milestone_row("converged_root_cause", at, elapsed, excluded, True))
    end = investigation_end_revision(revisions)
    if end is not None:
        at = _as_datetime(end["created_at"]) or start
        elapsed, excluded = elapsed_for(start=start, at=at, intervals=intervals, events=events)
        rows.append(_milestone_row("investigation_end", at, elapsed, excluded, True))
    return rows


def derive_from_events(
    events: list[dict],
    *,
    start: datetime,
) -> list[dict]:
    """Unmeasured fallback: only investigation_end, taken from agent_finished."""
    finished = None
    for event in events:
        if event.get("type") == "agent_finished":
            finished = event
    if finished is None:
        return []
    at = _as_datetime(finished.get("ts")) or start
    intervals = wait_intervals(events)
    elapsed, excluded = elapsed_for(start=start, at=at, intervals=intervals, events=events)
    return [_milestone_row("investigation_end", at, elapsed, excluded, False)]


def _investigation_start(investigation: dict) -> datetime:
    return (
        _as_datetime(investigation.get("started_at"))
        or _as_datetime(investigation.get("created_at"))
        or datetime.now(timezone.utc)
    )


def refresh_milestones(store, org_id: str, investigation_id: str) -> dict:
    investigation = store_investigations.get_investigation(store, org_id, investigation_id)
    if investigation is None:
        return {"measured": False, "milestones": []}
    start = _investigation_start(investigation)
    revisions = store_revisions.list_revisions(store, org_id, investigation_id)
    events = store_events.list_events(store, org_id, investigation_id=investigation_id)
    if revisions:
        rows = derive_from_revisions(revisions, start=start, events=events)
        measured = True
    else:
        rows = derive_from_events(events, start=start)
        measured = False
    store_revisions.replace_milestones(store, org_id, investigation_id, rows)
    return api_payload(rows, measured=measured)


def api_payload(rows: list[dict], *, measured: bool) -> dict:
    by_kind = {row["kind"]: row for row in rows}
    payload = {
        "measured": measured,
        "investigation_end": None,
        "first_hypothesis": None,
    }
    end = by_kind.get("investigation_end")
    if end is not None:
        payload["investigation_end"] = {
            "at": to_iso(end["at"]) if not isinstance(end["at"], str) else end["at"],
            "elapsed_seconds": int(end["elapsed_seconds"]),
            "measured": bool(end["measured"]),
        }
    first = by_kind.get("first_hypothesis")
    if first is not None:
        payload["first_hypothesis"] = {
            "at": to_iso(first["at"]) if not isinstance(first["at"], str) else first["at"],
            "elapsed_seconds": int(first["elapsed_seconds"]),
            "measured": bool(first["measured"]),
        }
    if measured:
        converged = by_kind.get("converged_root_cause")
        if converged is not None:
            payload["converged_root_cause"] = {
                "at": to_iso(converged["at"]) if not isinstance(converged["at"], str) else converged["at"],
                "elapsed_seconds": int(converged["elapsed_seconds"]),
                "measured": bool(converged["measured"]),
            }
    return payload


def get_milestones(store, org_id: str, investigation_id: str) -> dict | None:
    investigation = store_investigations.get_investigation(store, org_id, investigation_id)
    if investigation is None:
        return None
    revisions = store_revisions.list_revisions(store, org_id, investigation_id)
    stored = store_revisions.list_milestones(store, org_id, investigation_id)
    if revisions:
        # VIS-035 / acceptance: never fall back to the event log when revisions exist.
        if stored and all(row["measured"] for row in stored):
            return api_payload(stored, measured=True)
        return refresh_milestones(store, org_id, investigation_id)
    if stored and all(not row["measured"] for row in stored):
        return api_payload(stored, measured=False)
    return refresh_milestones(store, org_id, investigation_id)


def _content_fingerprint(content: dict) -> str:
    return json.dumps(content, sort_keys=True, default=str, separators=(",", ":"))


def record_report_revision(
    store,
    org_id: str,
    investigation_id: str,
    content: dict,
    *,
    reason: str,
    section: str = "report",
    created_at=None,
    skip_if_unchanged: bool = True,
) -> dict | None:
    payload = copy.deepcopy(content) if isinstance(content, dict) else {}
    existing = store_revisions.list_revisions(store, org_id, investigation_id)
    if skip_if_unchanged and existing:
        last = existing[-1].get("content") or {}
        if _content_fingerprint(last) == _content_fingerprint(payload):
            refresh_milestones(store, org_id, investigation_id)
            return existing[-1]
    if not existing and reason != "initial":
        reason = "initial"
    row = store_revisions.insert_revision(
        store, org_id, investigation_id,
        content=payload, reason=reason, section=section, created_at=created_at,
    )
    refresh_milestones(store, org_id, investigation_id)
    return row
