"""Daily on-call digest: 09:00 Pacific by default, previous 24 hours, up to 10 extra channels."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from ..store import investigations as store_investigations
from ..store import paging as store_paging
from ..store.db import now_utc
from .adapter import PagingAdapter

DEFAULT_HOUR = store_paging.DEFAULT_DIGEST_HOUR
DEFAULT_TIMEZONE = store_paging.DEFAULT_DIGEST_TIMEZONE
MAX_CHANNELS = store_paging.MAX_DIGEST_CHANNELS


def digest_window(now: datetime) -> tuple[datetime, datetime]:
    """Previous 24 hours ending at `now`."""
    end = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    return end - timedelta(hours=24), end


def digest_is_due(
    now: datetime,
    last_sent_at: datetime | None,
    *,
    hour: int = DEFAULT_HOUR,
    tz_name: str = DEFAULT_TIMEZONE,
) -> bool:
    """True at the configured local hour when today's digest has not been sent."""
    tz = ZoneInfo(tz_name)
    local = (now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)).astimezone(tz)
    if local.hour != hour:
        return False
    if last_sent_at is None:
        return True
    last_local = (
        last_sent_at if last_sent_at.tzinfo is not None else last_sent_at.replace(tzinfo=timezone.utc)
    ).astimezone(tz)
    return last_local.date() != local.date()


def next_digest_at(
    now: datetime,
    *,
    hour: int = DEFAULT_HOUR,
    tz_name: str = DEFAULT_TIMEZONE,
) -> datetime:
    tz = ZoneInfo(tz_name)
    local = (now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)).astimezone(tz)
    candidate = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if candidate <= local:
        candidate = candidate + timedelta(days=1)
    return candidate.astimezone(timezone.utc)


def build_digest_text(
    store,
    org_id: str,
    adapter: PagingAdapter,
    *,
    now: datetime | None = None,
) -> tuple[str, Any]:
    clock = now or now_utc()
    start, end = digest_window(clock)
    person = adapter.on_call()
    rows = []
    for inv in store_investigations.list_investigations(store, org_id):
        created = inv.get("created_at") or inv.get("started_at")
        if created is None:
            continue
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if start <= created <= end:
            rows.append(inv)
    recipient = person.name if person else "unassigned"
    lines = [
        f"Daily digest for {recipient}",
        f"Window: {start.isoformat()} to {end.isoformat()} (previous 24 hours)",
        f"Investigations: {len(rows)}",
    ]
    for inv in rows[:20]:
        lines.append(f"- {inv.get('id')}: {inv.get('status') or 'unknown'}")
    return "\n".join(lines), person


def send_digest(
    store,
    org_id: str,
    adapter: PagingAdapter,
    post_fn: Callable[[str, tuple[str, list]], Any],
    *,
    now: datetime | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Send the digest to the current primary and up to 10 extra channels."""
    clock = now or now_utc()
    connection = store_paging.get_connection(store, org_id)
    if connection is None:
        return {"sent": False, "reason": "no_paging_connection"}
    hour = int(connection.get("digest_hour") or DEFAULT_HOUR)
    tz_name = connection.get("digest_timezone") or DEFAULT_TIMEZONE
    if not force and not digest_is_due(clock, connection.get("last_digest_at"), hour=hour, tz_name=tz_name):
        return {"sent": False, "reason": "not_due"}
    text, person = build_digest_text(store, org_id, adapter, now=clock)
    targets: list[str] = []
    if connection.get("on_call_channel"):
        targets.append(str(connection["on_call_channel"]))
    elif person is not None:
        targets.append(person.id)
    extras = list(connection.get("digest_channels") or [])
    if len(extras) > MAX_CHANNELS:
        raise store_paging.DigestChannelLimitError(
            f"digest can post to at most {MAX_CHANNELS} extra channels",
        )
    for channel in extras:
        if channel not in targets:
            targets.append(channel)
    posted = []
    message = (text, [])
    for target in targets:
        post_fn(target, message)
        posted.append(target)
    store_paging.mark_digest_sent(store, org_id, clock)
    return {
        "sent": True,
        "recipient": None if person is None else {"id": person.id, "name": person.name, "email": person.email},
        "channels": posted,
        "text": text,
        "window": digest_window(clock),
    }
