"""Monthly auto cap, Block manual work enforcement, scheduled run helper, and cap notifications (M12-08)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from . import messages as M
from .store import events as store_events
from .store import limits as store_limits
from .store.db import now_utc, to_iso

log = logging.getLogger("cinipal.caps")

DEFAULT_CAP_THRESHOLDS: tuple[int, ...] = (80, 100)

# Single source of truth for manual work surfaces blocked when `block_manual_work` is true (REQ-VIS-106).
MANUAL_WORK_SURFACES: dict[str, str] = {
    "chat": "Manual chat",
    "investigation": "Manual investigation",
    "task": "Manual task",
    "incident": "Manual incident",
    "run_now": "Manual Run now",
    "personal_api": "Personal-token API",
    "mcp": "Personal-token MCP",
}

AUTO_WORK_SURFACES: dict[str, str] = {
    "alert": "Automated alert investigation",
    "schedule": "Scheduled task run",
}

_UNSET = object()


def _ensure_utc(at: datetime | None) -> datetime:
    if at is None:
        return now_utc()
    if at.tzinfo is None:
        return at.replace(tzinfo=timezone.utc)
    return at.astimezone(timezone.utc)


def is_manual_surface(surface: str) -> bool:
    """Return True if `surface` is in the manual work definition table."""
    return surface in MANUAL_WORK_SURFACES


def validate_cap_thresholds(thresholds: Sequence[int]) -> list[int]:
    """Validate percentage thresholds: each must be an integer in 1..100, deduplicated and sorted."""
    if isinstance(thresholds, (str, bytes)) or not isinstance(thresholds, Sequence):
        raise ValueError("cap_thresholds must be a list of integers between 1 and 100")
    cleaned: set[int] = set()
    for item in thresholds:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1 or item > 100:
            raise ValueError("each cap threshold must be an integer between 1 and 100")
        cleaned.add(item)
    return sorted(cleaned)


def validate_cap_notify_channel(channel: str | None) -> str | None:
    """Validate a Slack channel id/name for cap notifications (None or blank disables notifications)."""
    if channel is None:
        return None
    if not isinstance(channel, str):
        raise ValueError("cap_notify_channel must be a string or null")
    clean = channel.strip()
    if not clean:
        return None
    if any(ch.isspace() for ch in clean):
        raise ValueError("cap_notify_channel must not contain whitespace")
    return clean


def effective_thresholds(thresholds: Sequence[int]) -> tuple[int, ...]:
    """Return sorted percentage thresholds to fire on, always including 100% (REQ-VIS-112)."""
    return tuple(sorted(set(validate_cap_thresholds(thresholds)) | {100}))


@dataclass(frozen=True)
class OrgCapSettings:
    org_id: str
    auto_monthly_cap: int | None = None
    block_manual_work: bool = False
    cap_notify_channel: str | None = None
    cap_thresholds: tuple[int, ...] = DEFAULT_CAP_THRESHOLDS

    def to_dict(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "auto_monthly_cap": self.auto_monthly_cap,
            "block_manual_work": self.block_manual_work,
            "cap_notify_channel": self.cap_notify_channel,
            "cap_thresholds": list(self.cap_thresholds),
        }


@dataclass(frozen=True)
class CapDecision:
    allowed: bool
    reason: str | None = None
    scope_type: str | None = None
    scope_id: str | None = None
    window: str | None = None
    resets_at: datetime | None = None
    limit_value: int | None = None
    used: int | None = None
    surface: str | None = None

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "window": self.window,
            "resets_at": to_iso(self.resets_at, timespec="milliseconds"),
            "limit_value": self.limit_value,
            "used": self.used,
            "surface": self.surface,
        }


@dataclass(frozen=True)
class CapNotification:
    org_id: str
    scope_type: str
    scope_id: str
    trigger_class: str
    window: str
    window_start: datetime
    threshold_pct: int
    channel_id: str
    limit_value: int
    used_value: int
    notified_at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "trigger_class": self.trigger_class,
            "window": self.window,
            "window_start": to_iso(self.window_start, timespec="milliseconds"),
            "threshold_pct": self.threshold_pct,
            "channel_id": self.channel_id,
            "limit_value": self.limit_value,
            "used_value": self.used_value,
            "notified_at": to_iso(self.notified_at, timespec="milliseconds"),
        }


def get_org_cap_settings(store, org_id: str) -> OrgCapSettings:
    """Read org cap settings (`auto_monthly_cap`, `block_manual_work`, `cap_notify_channel`, `cap_thresholds`)."""
    auto_limit = store_limits.get_limit(store, org_id, "org", org_id, "auto", "month")
    auto_monthly_cap = auto_limit["value"] if auto_limit is not None else None

    if store.is_memory:
        with store.db.lock:
            org = store.db.orgs.get(org_id) or {}
            block_manual = bool(org.get("block_manual_work", False))
            channel = org.get("cap_notify_channel")
            raw_thresholds = org.get("cap_thresholds")
    else:
        with store.connection() as conn:
            row = conn.execute(
                """
                SELECT block_manual_work, cap_notify_channel, cap_thresholds
                FROM orgs
                WHERE org_id = %s
                """,
                (org_id,),
            ).fetchone()
        if row:
            block_manual = bool(row.get("block_manual_work", False))
            channel = row.get("cap_notify_channel")
            raw_thresholds = row.get("cap_thresholds")
        else:
            block_manual = False
            channel = None
            raw_thresholds = None

    thresholds = tuple(int(x) for x in raw_thresholds) if raw_thresholds is not None else DEFAULT_CAP_THRESHOLDS
    return OrgCapSettings(
        org_id=org_id,
        auto_monthly_cap=auto_monthly_cap,
        block_manual_work=block_manual,
        cap_notify_channel=channel,
        cap_thresholds=thresholds,
    )


def set_org_cap_settings(
    store,
    org_id: str,
    *,
    auto_monthly_cap: Any = _UNSET,
    block_manual_work: Any = _UNSET,
    cap_notify_channel: Any = _UNSET,
    cap_thresholds: Any = _UNSET,
    updated_by: str | None = None,
    at: datetime | None = None,
    write_audit: bool = True,
) -> OrgCapSettings:
    """Update org cap settings (`auto_monthly_cap`, `block_manual_work`, `cap_notify_channel`, `cap_thresholds`)."""
    now = _ensure_utc(at)

    if auto_monthly_cap is not _UNSET:
        store_limits.validate_limit_value(auto_monthly_cap)
    if block_manual_work is not _UNSET:
        if not isinstance(block_manual_work, bool):
            raise ValueError("block_manual_work must be a boolean")
    if cap_notify_channel is not _UNSET:
        cap_notify_channel = validate_cap_notify_channel(cap_notify_channel)
    if cap_thresholds is not _UNSET:
        cap_thresholds = validate_cap_thresholds(cap_thresholds)

    previous = get_org_cap_settings(store, org_id)

    if auto_monthly_cap is not _UNSET:
        store_limits.set_limit(
            store,
            org_id,
            "org",
            org_id,
            "auto",
            "month",
            auto_monthly_cap,
            updated_by=updated_by,
            at=now,
            write_audit=write_audit,
        )

    org_changed = any(v is not _UNSET for v in (block_manual_work, cap_notify_channel, cap_thresholds))
    if org_changed:
        if store.is_memory:
            with store.db.lock:
                org = store.db.orgs.get(org_id)
                if org is None:
                    raise KeyError(f"unknown org_id: {org_id}")
                if block_manual_work is not _UNSET:
                    org["block_manual_work"] = block_manual_work
                if cap_notify_channel is not _UNSET:
                    org["cap_notify_channel"] = cap_notify_channel
                if cap_thresholds is not _UNSET:
                    org["cap_thresholds"] = list(cap_thresholds)
        else:
            sets: list[str] = []
            params: list[Any] = []
            if block_manual_work is not _UNSET:
                sets.append("block_manual_work = %s")
                params.append(block_manual_work)
            if cap_notify_channel is not _UNSET:
                sets.append("cap_notify_channel = %s")
                params.append(cap_notify_channel)
            if cap_thresholds is not _UNSET:
                sets.append("cap_thresholds = %s")
                params.append(list(cap_thresholds))
            params.append(org_id)
            with store.connection() as conn:
                row = conn.execute(
                    f"UPDATE orgs SET {', '.join(sets)} WHERE org_id = %s RETURNING org_id",
                    tuple(params),
                ).fetchone()
                if row is None:
                    raise KeyError(f"unknown org_id: {org_id}")

    updated = get_org_cap_settings(store, org_id)

    if write_audit and org_changed:
        store_events.append_event(
            store,
            org_id,
            incident_id="",
            type_="cap_settings_updated",
            data={
                "org_id": org_id,
                "previous": previous.to_dict(),
                "current": updated.to_dict(),
                "updated_by": updated_by,
            },
            ts=now,
        )

    return updated


def _check_auto_monthly_window(store, org_id: str, at: datetime) -> store_limits.WindowHeadroom:
    tz_name = store_limits.get_org_timezone(store, org_id)
    window_start, resets_at = store_limits.window_bounds(at, "month", tz_name)
    limit_row = store_limits.get_limit(store, org_id, "org", org_id, "auto", "month")
    value = limit_row["value"] if limit_row is not None else None
    used = store_limits.get_usage_counter(store, org_id, "org", org_id, "auto", "month", window_start)
    return store_limits.evaluate_window_headroom(
        value,
        used,
        scope_type="org",
        scope_id=org_id,
        trigger_class="auto",
        window="month",
        window_start=window_start,
        resets_at=resets_at,
    )


def check_auto_cap(
    store,
    org_id: str,
    *,
    surface: str = "alert",
    at: datetime | None = None,
) -> CapDecision:
    """Check whether automated work may start under the org's monthly auto cap (REQ-VIS-104).

    Refuses with reason `cap_monthly` when the monthly auto cap has no headroom, until
    the next month start in the org timezone or until the cap is raised.
    """
    utc_at = _ensure_utc(at)
    monthly = _check_auto_monthly_window(store, org_id, utc_at)
    if not monthly.headroom:
        return CapDecision(
            allowed=False,
            reason="cap_monthly",
            scope_type="org",
            scope_id=org_id,
            window="month",
            resets_at=monthly.resets_at,
            limit_value=monthly.value,
            used=monthly.used,
            surface=surface,
        )

    # Also check org auto daily limit if set.
    headroom = store_limits.has_headroom(store, org_id, [("org", org_id)], "auto", at=utc_at)
    if not headroom.headroom:
        reason = "cap_monthly" if headroom.failed_window == "month" else "cap_daily"
        return CapDecision(
            allowed=False,
            reason=reason,
            scope_type=headroom.failed_scope_type,
            scope_id=headroom.failed_scope_id,
            window=headroom.failed_window,
            resets_at=headroom.resets_at,
            limit_value=headroom.limit_value,
            used=headroom.used,
            surface=surface,
        )
    return CapDecision(allowed=True, surface=surface)


def check_manual_work(
    store,
    org_id: str,
    surface: str,
    *,
    starter_id: str | None = None,
    at: datetime | None = None,
) -> CapDecision:
    """Check whether manual work on `surface` is allowed under the org cap rules (REQ-VIS-105, REQ-VIS-106).

    Manual surfaces are defined in `MANUAL_WORK_SURFACES`:
    chats, investigations, tasks, incidents, Run now, personal API, and MCP.

    - When `block_manual_work` is false (default): a cap does not block manual work.
    - When `block_manual_work` is true: manual work is refused if the org auto monthly cap
      is reached OR if the manual (human) limit has no headroom.
    """
    if not is_manual_surface(surface):
        raise ValueError(f"unknown manual work surface: {surface!r}")

    utc_at = _ensure_utc(at)
    settings = get_org_cap_settings(store, org_id)
    if not settings.block_manual_work:
        return CapDecision(allowed=True, surface=surface)

    # 1. If the org's auto monthly cap is reached while Block manual work is set, pause manual work too.
    auto_decision = check_auto_cap(store, org_id, surface=surface, at=utc_at)
    if not auto_decision.allowed:
        return auto_decision

    # 2. If any manual (human) limit for the org or starter has no headroom, pause manual work.
    scopes: list[tuple[str, str]] = [("org", org_id)]
    if starter_id:
        scopes.append(("member", str(starter_id)))
    manual_headroom = store_limits.has_headroom(store, org_id, scopes, "human", at=utc_at)
    if not manual_headroom.headroom:
        reason = "cap_monthly" if manual_headroom.failed_window == "month" else "cap_daily"
        return CapDecision(
            allowed=False,
            reason=reason,
            scope_type=manual_headroom.failed_scope_type,
            scope_id=manual_headroom.failed_scope_id,
            window=manual_headroom.failed_window,
            resets_at=manual_headroom.resets_at,
            limit_value=manual_headroom.limit_value,
            used=manual_headroom.used,
            surface=surface,
        )

    return CapDecision(allowed=True, surface=surface)


def check_cap(
    store,
    org_id: str,
    trigger_class: str,
    *,
    surface: str | None = None,
    starter_id: str | None = None,
    worker_id: str | None = None,
    at: datetime | None = None,
) -> CapDecision:
    """Unified cap check for auto, human (manual), and worker trigger classes."""
    store_limits.validate_trigger_class(trigger_class)
    utc_at = _ensure_utc(at)
    if trigger_class == "auto":
        return check_auto_cap(store, org_id, surface=surface or "alert", at=utc_at)
    if trigger_class == "human":
        return check_manual_work(
            store,
            org_id,
            surface or "investigation",
            starter_id=starter_id,
            at=utc_at,
        )
    # worker class: check org + worker headroom
    scopes: list[tuple[str, str]] = [("org", org_id)]
    if worker_id:
        scopes.append(("worker", str(worker_id)))
    hr = store_limits.has_headroom(store, org_id, scopes, "worker", at=utc_at)
    if not hr.headroom:
        reason = "cap_monthly" if hr.failed_window == "month" else "cap_daily"
        return CapDecision(
            allowed=False,
            reason=reason,
            scope_type=hr.failed_scope_type,
            scope_id=hr.failed_scope_id,
            window=hr.failed_window,
            resets_at=hr.resets_at,
            limit_value=hr.limit_value,
            used=hr.used,
            surface=surface or "worker",
        )
    return CapDecision(allowed=True, surface=surface or "worker")


def scheduled_run_allowed(
    store,
    org_id: str,
    *,
    at: datetime | None = None,
) -> bool:
    """Return False when the org's auto cap is reached; M15 calls this before scheduled task runs (REQ-WF-114)."""
    return check_auto_cap(store, org_id, surface="schedule", at=at).allowed


def run_now_allowed(
    store,
    org_id: str,
    *,
    starter_id: str | None = None,
    at: datetime | None = None,
) -> bool:
    """Return True for manual Run now unless Block manual work is set and a cap is reached (REQ-WF-114)."""
    return check_manual_work(store, org_id, "run_now", starter_id=starter_id, at=at).allowed


def _claim_notification_dedupe(
    store,
    *,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    window_start: datetime,
    threshold_pct: int,
    channel_id: str,
    limit_value: int,
    used_value: int,
    notified_at: datetime,
) -> bool:
    """Atomically claim a dedupe row in `cap_notifications`. Returns True if newly claimed, False if already sent."""
    if store.is_memory:
        key = (org_id, scope_type, scope_id, trigger_class, window, window_start, threshold_pct)
        with store.db.lock:
            if key in store.db.cap_notifications:
                return False
            store.db.cap_notifications[key] = {
                "org_id": org_id,
                "scope_type": scope_type,
                "scope_id": scope_id,
                "trigger_class": trigger_class,
                "window": window,
                "window_start": window_start,
                "threshold_pct": threshold_pct,
                "channel_id": channel_id,
                "limit_value": limit_value,
                "used_value": used_value,
                "notified_at": notified_at,
            }
            return True

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO cap_notifications (
                org_id, scope_type, scope_id, trigger_class, "window",
                window_start, threshold_pct, channel_id, limit_value, used_value, notified_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, scope_type, scope_id, trigger_class, "window", window_start, threshold_pct)
            DO NOTHING
            RETURNING threshold_pct
            """,
            (
                org_id,
                scope_type,
                scope_id,
                trigger_class,
                window,
                window_start,
                threshold_pct,
                channel_id,
                limit_value,
                used_value,
                notified_at,
            ),
        ).fetchone()
    return row is not None


def _release_notification_dedupe(
    store,
    *,
    org_id: str,
    scope_type: str,
    scope_id: str,
    trigger_class: str,
    window: str,
    window_start: datetime,
    threshold_pct: int,
) -> None:
    """Release a dedupe row if Slack posting failed so the alert is not permanently lost."""
    if store.is_memory:
        key = (org_id, scope_type, scope_id, trigger_class, window, window_start, threshold_pct)
        with store.db.lock:
            store.db.cap_notifications.pop(key, None)
        return
    with store.connection() as conn:
        conn.execute(
            """
            DELETE FROM cap_notifications
            WHERE org_id = %s
              AND scope_type = %s
              AND scope_id = %s
              AND trigger_class = %s
              AND "window" = %s
              AND window_start = %s
              AND threshold_pct = %s
            """,
            (org_id, scope_type, scope_id, trigger_class, window, window_start, threshold_pct),
        )


def list_cap_notifications(
    store,
    org_id: str,
    *,
    trigger_class: str | None = None,
    window: str | None = None,
) -> list[dict[str, Any]]:
    """List recorded cap notification dedupe rows for an org."""
    if store.is_memory:
        with store.db.lock:
            rows = [
                {
                    "org_id": r["org_id"],
                    "scope_type": r["scope_type"],
                    "scope_id": r["scope_id"],
                    "trigger_class": r["trigger_class"],
                    "window": r["window"],
                    "window_start": to_iso(r["window_start"], timespec="milliseconds"),
                    "threshold_pct": int(r["threshold_pct"]),
                    "channel_id": r["channel_id"],
                    "limit_value": int(r["limit_value"]),
                    "used_value": int(r["used_value"]),
                    "notified_at": to_iso(r["notified_at"], timespec="milliseconds"),
                }
                for r in store.db.cap_notifications.values()
                if r["org_id"] == org_id
                and (trigger_class is None or r["trigger_class"] == trigger_class)
                and (window is None or r["window"] == window)
            ]
            rows.sort(key=lambda r: (r["window_start"] or "", r["threshold_pct"]))
            return rows

    clauses = ["org_id = %s"]
    params: list[Any] = [org_id]
    if trigger_class is not None:
        clauses.append("trigger_class = %s")
        params.append(trigger_class)
    if window is not None:
        clauses.append('"window" = %s')
        params.append(window)
    with store.connection() as conn:
        raw_rows = conn.execute(
            f"""
            SELECT org_id, scope_type, scope_id, trigger_class, "window",
                   window_start, threshold_pct, channel_id, limit_value, used_value, notified_at
            FROM cap_notifications
            WHERE {' AND '.join(clauses)}
            ORDER BY window_start ASC, threshold_pct ASC
            """,
            tuple(params),
        ).fetchall()
    return [
        {
            "org_id": str(r["org_id"]),
            "scope_type": r["scope_type"],
            "scope_id": str(r["scope_id"]),
            "trigger_class": r["trigger_class"],
            "window": r["window"],
            "window_start": to_iso(r["window_start"], timespec="milliseconds"),
            "threshold_pct": int(r["threshold_pct"]),
            "channel_id": r["channel_id"],
            "limit_value": int(r["limit_value"]),
            "used_value": int(r["used_value"]),
            "notified_at": to_iso(r["notified_at"], timespec="milliseconds"),
        }
        for r in raw_rows
    ]


class CapNotifier:
    """Checks usage counters after unit inserts and posts once per threshold per window to one Slack channel."""

    def __init__(
        self,
        store,
        *,
        post_fn: Callable[[str, tuple[str, list]], Any] | None = None,
        slack_client: Any = None,
        clock: Callable[[], datetime] = now_utc,
    ) -> None:
        self.store = store
        self.post_fn = post_fn
        self.slack_client = slack_client
        self.clock = clock

    def _send(self, channel: str, msg: tuple[str, list]) -> None:
        if self.post_fn is not None:
            self.post_fn(channel, msg)
            return
        if self.slack_client is not None:
            text, blocks = M.redact_all(msg)
            self.slack_client.chat_postMessage(channel=channel, text=text, blocks=blocks)
            return
        raise RuntimeError("CapNotifier requires post_fn or slack_client to deliver notifications")

    def check_and_notify(
        self,
        org_id: str,
        *,
        trigger_class: str,
        scopes: Sequence[tuple[str, str]] | None = None,
        at: datetime | None = None,
    ) -> list[CapNotification]:
        """Check configured limits/counters and post to `cap_notify_channel` for each newly crossed threshold."""
        store_limits.validate_trigger_class(trigger_class)
        settings = get_org_cap_settings(self.store, org_id)
        if not settings.cap_notify_channel:
            return []
        if self.post_fn is None and self.slack_client is None:
            return []

        now = _ensure_utc(at if at is not None else self.clock())
        tz_name = store_limits.get_org_timezone(self.store, org_id)
        thresholds = effective_thresholds(settings.cap_thresholds)
        target_scopes = list(scopes) if scopes is not None else [("org", org_id)]

        sent: list[CapNotification] = []
        for scope_type, scope_id in target_scopes:
            scope_type, scope_id = store_limits.validate_scope(scope_type, scope_id)
            for window in store_limits.WINDOWS:
                limit_row = store_limits.get_limit(self.store, org_id, scope_type, scope_id, trigger_class, window)
                if limit_row is None or limit_row["value"] is None:
                    continue
                limit_value = int(limit_row["value"])
                window_start, resets_at = store_limits.window_bounds(now, window, tz_name)
                used = store_limits.get_usage_counter(
                    self.store, org_id, scope_type, scope_id, trigger_class, window, window_start
                )
                for threshold in thresholds:
                    if limit_value == 0:
                        crossed = used > 0 and threshold == 100
                    else:
                        crossed = used * 100 >= threshold * limit_value
                    if not crossed:
                        continue

                    claimed = _claim_notification_dedupe(
                        self.store,
                        org_id=org_id,
                        scope_type=scope_type,
                        scope_id=scope_id,
                        trigger_class=trigger_class,
                        window=window,
                        window_start=window_start,
                        threshold_pct=threshold,
                        channel_id=settings.cap_notify_channel,
                        limit_value=limit_value,
                        used_value=used,
                        notified_at=now,
                    )
                    if not claimed:
                        continue

                    resets_iso = to_iso(resets_at, timespec="seconds") or ""
                    msg = M.cap_notification_message(
                        trigger_class=trigger_class,
                        window=window,
                        threshold_pct=threshold,
                        used=used,
                        limit_value=limit_value,
                        resets_at_iso=resets_iso,
                        block_manual_work=settings.block_manual_work,
                    )
                    try:
                        self._send(settings.cap_notify_channel, msg)
                    except Exception:
                        _release_notification_dedupe(
                            self.store,
                            org_id=org_id,
                            scope_type=scope_type,
                            scope_id=scope_id,
                            trigger_class=trigger_class,
                            window=window,
                            window_start=window_start,
                            threshold_pct=threshold,
                        )
                        log.exception(
                            "cap notification failed: org=%s channel=%s threshold=%s",
                            org_id,
                            settings.cap_notify_channel,
                            threshold,
                        )
                        continue

                    note = CapNotification(
                        org_id=org_id,
                        scope_type=scope_type,
                        scope_id=scope_id,
                        trigger_class=trigger_class,
                        window=window,
                        window_start=window_start,
                        threshold_pct=threshold,
                        channel_id=settings.cap_notify_channel,
                        limit_value=limit_value,
                        used_value=used,
                        notified_at=now,
                    )
                    store_events.append_event(
                        self.store,
                        org_id,
                        incident_id="",
                        type_="cap_notification_sent",
                        data=note.to_dict(),
                        ts=now,
                    )
                    sent.append(note)

        return sent


__all__ = [
    "AUTO_WORK_SURFACES",
    "CapDecision",
    "CapNotification",
    "CapNotifier",
    "DEFAULT_CAP_THRESHOLDS",
    "MANUAL_WORK_SURFACES",
    "OrgCapSettings",
    "check_auto_cap",
    "check_cap",
    "check_manual_work",
    "effective_thresholds",
    "get_org_cap_settings",
    "is_manual_surface",
    "list_cap_notifications",
    "run_now_allowed",
    "scheduled_run_allowed",
    "set_org_cap_settings",
    "validate_cap_notify_channel",
    "validate_cap_thresholds",
]
