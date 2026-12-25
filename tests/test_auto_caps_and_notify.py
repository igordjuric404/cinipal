"""Unit and flow tests for M12-08: monthly auto cap, Block manual work, scheduled runs, and cap notifications."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app import caps, metering
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, migrate
from app.store import events as store_events
from app.store import investigations as store_investigations
from app.store import limits as store_limits


class FakeClock:
    def __init__(self, initial: datetime) -> None:
        self.now = initial

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class FakeSlackClient:
    def __init__(self, *, fail_channel: str | None = None) -> None:
        self.posted: list[dict] = []
        self.ephemerals: list[dict] = []
        self.joined: list[str] = []
        self.fail_channel = fail_channel
        self._ts_seq = 0

    def conversations_join(self, channel: str) -> dict:
        self.joined.append(channel)
        return {"ok": True}

    def conversations_info(self, channel: str) -> dict:
        return {"channel": {"id": channel, "name": f"inc-{channel}"}}

    def conversations_history(self, channel: str, limit: int = 10) -> dict:
        return {"messages": [{"text": "Grafana alert: StalePrices firing", "user": "U_ALERT"}]}

    def chat_postMessage(self, *, channel: str, text: str = "", blocks=None, thread_ts=None) -> dict:
        if self.fail_channel and channel == self.fail_channel:
            raise RuntimeError("slack transient failure")
        self._ts_seq += 1
        ts = f"1700000000.{self._ts_seq:06d}"
        self.posted.append({"channel": channel, "text": text, "blocks": blocks, "thread_ts": thread_ts, "ts": ts})
        return {"ok": True, "ts": ts}

    def chat_postEphemeral(self, *, channel: str, user: str, text: str = "") -> dict:
        self.ephemerals.append({"channel": channel, "user": user, "text": text})
        return {"ok": True}


# ---------------------------------------------------------------------------
# 1. Manual / auto matrix over block_manual_work and headroom states
# ---------------------------------------------------------------------------


def test_manual_surfaces_definition_table_covers_all_required_surfaces():
    assert set(caps.MANUAL_WORK_SURFACES.keys()) == {
        "chat",
        "investigation",
        "task",
        "incident",
        "run_now",
        "personal_api",
        "mcp",
    }
    for surface in caps.MANUAL_WORK_SURFACES:
        assert caps.is_manual_surface(surface) is True
    assert caps.is_manual_surface("alert") is False
    assert caps.is_manual_surface("schedule") is False


@pytest.mark.parametrize("surface", sorted(caps.MANUAL_WORK_SURFACES.keys()))
def test_manual_work_matrix_over_block_manual_work_and_auto_cap(surface):
    store = MemoryStore()
    now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

    # Set auto monthly cap = 2, exhaust it.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=2, block_manual_work=False, at=now)
    store_limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=now, amount=2)

    # Auto is refused with cap_monthly.
    auto_dec = caps.check_auto_cap(store, DEFAULT_ORG_ID, at=now)
    assert auto_dec.allowed is False
    assert auto_dec.reason == "cap_monthly"

    # REQ-VIS-105: With block_manual_work=False, every manual surface proceeds even when auto cap is reached.
    dec_unblocked = caps.check_manual_work(store, DEFAULT_ORG_ID, surface, starter_id="user-1", at=now)
    assert dec_unblocked.allowed is True

    # REQ-VIS-106: With block_manual_work=True, every manual surface is refused at the cap.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, block_manual_work=True, at=now)
    dec_blocked = caps.check_manual_work(store, DEFAULT_ORG_ID, surface, starter_id="user-1", at=now)
    assert dec_blocked.allowed is False
    assert dec_blocked.reason == "cap_monthly"
    assert dec_blocked.surface == surface

    # Raising the cap above usage restores headroom for manual work even with block_manual_work=True.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=5, at=now)
    dec_raised = caps.check_manual_work(store, DEFAULT_ORG_ID, surface, starter_id="user-1", at=now)
    assert dec_raised.allowed is True


def test_manual_work_blocked_when_manual_limit_exhausted_and_block_manual_work_true():
    store = MemoryStore()
    now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)

    # Auto cap has headroom, but human monthly limit is exhausted.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=100, block_manual_work=False, at=now)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "u-1", "human", "month", 3, at=now)
    store_limits.increment_usage_counters(
        store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID), ("member", "u-1")], "human", at=now, amount=3
    )

    # With block_manual_work=False, manual work is not blocked by the cap rule.
    assert caps.check_manual_work(store, DEFAULT_ORG_ID, "chat", starter_id="u-1", at=now).allowed is True

    # With block_manual_work=True, exhausted manual limit refuses manual work.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, block_manual_work=True, at=now)
    dec = caps.check_manual_work(store, DEFAULT_ORG_ID, "chat", starter_id="u-1", at=now)
    assert dec.allowed is False
    assert dec.reason == "cap_monthly"
    assert dec.scope_type == "member"
    assert dec.scope_id == "u-1"


def test_unknown_manual_surface_raises_value_error():
    store = MemoryStore()
    with pytest.raises(ValueError, match="unknown manual work surface"):
        caps.check_manual_work(store, DEFAULT_ORG_ID, "unknown_surface")


# ---------------------------------------------------------------------------
# 2. Auto pause, month rollover in org timezone, and raising cap (REQ-VIS-104)
# ---------------------------------------------------------------------------


def test_auto_cap_pauses_and_resumes_at_next_month_in_org_timezone_or_cap_raise():
    store = MemoryStore()
    # Europe/Berlin is UTC+1 in winter: 2027-01-01 00:00 CET == 2026-12-31 23:00 UTC.
    store_limits.set_org_timezone(store, DEFAULT_ORG_ID, "Europe/Berlin")
    t_before_midnight = datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc)
    t_after_midnight_berlin = datetime(2026, 12, 31, 23, 5, tzinfo=timezone.utc)

    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=2, at=t_before_midnight)
    store_limits.increment_usage_counters(
        store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=t_before_midnight, amount=2
    )

    # At 22:30 UTC (23:30 CET Dec 31), cap is reached -> refused with cap_monthly.
    dec = caps.check_auto_cap(store, DEFAULT_ORG_ID, at=t_before_midnight)
    assert dec.allowed is False
    assert dec.reason == "cap_monthly"
    assert dec.resets_at == datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc)

    # At 23:05 UTC (00:05 CET Jan 1), new month started in Europe/Berlin -> auto work resumes!
    dec_next_month = caps.check_auto_cap(store, DEFAULT_ORG_ID, at=t_after_midnight_berlin)
    assert dec_next_month.allowed is True

    # Raising the cap while still in December also resumes immediately without resetting usage.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=3, at=t_before_midnight)
    assert caps.check_auto_cap(store, DEFAULT_ORG_ID, at=t_before_midnight).allowed is True
    used, _, _ = store_limits.get_current_usage(
        store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "month", at=t_before_midnight
    )
    assert used == 2


# ---------------------------------------------------------------------------
# 3. Scheduled runs vs Run now (REQ-WF-114)
# ---------------------------------------------------------------------------


def test_scheduled_run_allowed_and_run_now_at_cap_and_below():
    store = MemoryStore()
    now = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=3, block_manual_work=False, at=now)

    # Below cap: both scheduled runs and Run now are allowed.
    store_limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=now, amount=2)
    assert caps.scheduled_run_allowed(store, DEFAULT_ORG_ID, at=now) is True
    assert caps.run_now_allowed(store, DEFAULT_ORG_ID, starter_id="u-1", at=now) is True

    # Reach cap (3/3): scheduled run is skipped (False), Run now still proceeds when block_manual_work=False.
    store_limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=now, amount=1)
    assert caps.scheduled_run_allowed(store, DEFAULT_ORG_ID, at=now) is False
    assert caps.run_now_allowed(store, DEFAULT_ORG_ID, starter_id="u-1", at=now) is True

    # With block_manual_work=True, Run now is also paused.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, block_manual_work=True, at=now)
    assert caps.scheduled_run_allowed(store, DEFAULT_ORG_ID, at=now) is False
    assert caps.run_now_allowed(store, DEFAULT_ORG_ID, starter_id="u-1", at=now) is False

    # Next month rollover re-enables both.
    next_month = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
    assert caps.scheduled_run_allowed(store, DEFAULT_ORG_ID, at=next_month) is True
    assert caps.run_now_allowed(store, DEFAULT_ORG_ID, starter_id="u-1", at=next_month) is True


# ---------------------------------------------------------------------------
# 4. Threshold crossing & dedupe with fake clock & fake Slack client (REQ-VIS-112)
# ---------------------------------------------------------------------------


def test_cap_notifier_threshold_crossing_dedupe_and_window_reset():
    store = MemoryStore()
    clock = FakeClock(datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc))
    slack = FakeSlackClient()
    notifier = caps.CapNotifier(store, slack_client=slack, clock=clock)

    # Configure auto monthly cap = 10, thresholds = [50, 80] (100% is always included), channel = C_CAP_ALERTS.
    caps.set_org_cap_settings(
        store,
        DEFAULT_ORG_ID,
        auto_monthly_cap=10,
        cap_notify_channel="C_CAP_ALERTS",
        cap_thresholds=[50, 80],
        at=clock(),
    )

    def record_auto_unit(idx: int) -> None:
        inv = store_investigations.create_investigation(
            store, DEFAULT_ORG_ID, trigger_class="auto", trigger_source="alert"
        )
        metering.record_investigation_unit(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            trigger_class="auto",
            trigger_source="alert",
            at=clock(),
            cap_notifier=notifier,
        )

    # Units 1..4 (10%..40%): no notification.
    for i in range(4):
        record_auto_unit(i)
    assert len(slack.posted) == 0

    # Unit 5 (50%): fires 50% threshold once to C_CAP_ALERTS.
    record_auto_unit(5)
    assert len(slack.posted) == 1
    assert slack.posted[-1]["channel"] == "C_CAP_ALERTS"
    assert "50%" in slack.posted[-1]["text"]

    # Units 6..7 (60%..70%): 50% is NOT repeated!
    record_auto_unit(6)
    record_auto_unit(7)
    assert len(slack.posted) == 1

    # Unit 8 (80%): fires 80% threshold once.
    record_auto_unit(8)
    assert len(slack.posted) == 2
    assert "80%" in slack.posted[-1]["text"]

    # Unit 9 (90%): no new threshold crossed.
    record_auto_unit(9)
    assert len(slack.posted) == 2

    # Unit 10 (100%): fires 100% once even though admin configured [50, 80].
    record_auto_unit(10)
    assert len(slack.posted) == 3
    assert "100%" in slack.posted[-1]["text"]

    # Calling check_and_notify repeatedly in the same window never duplicates any notification.
    extra = notifier.check_and_notify(DEFAULT_ORG_ID, trigger_class="auto", at=clock())
    assert extra == []
    assert len(slack.posted) == 3

    # Every notification went ONLY to C_CAP_ALERTS.
    assert {m["channel"] for m in slack.posted} == {"C_CAP_ALERTS"}
    assert len(caps.list_cap_notifications(store, DEFAULT_ORG_ID, trigger_class="auto", window="month")) == 3

    # Advance to next month -> dedupe window resets and 50% fires again for the new month.
    clock.now = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)
    for i in range(5):
        record_auto_unit(100 + i)
    assert len(slack.posted) == 4
    assert "50%" in slack.posted[-1]["text"]


def test_cap_notifier_silent_when_no_channel_configured():
    store = MemoryStore()
    clock = FakeClock(datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc))
    slack = FakeSlackClient()
    notifier = caps.CapNotifier(store, slack_client=slack, clock=clock)

    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=1, cap_notify_channel=None, at=clock())
    inv = store_investigations.create_investigation(store, DEFAULT_ORG_ID, trigger_class="auto", trigger_source="alert")
    metering.record_investigation_unit(
        store, DEFAULT_ORG_ID, inv["id"], trigger_class="auto", trigger_source="alert", at=clock(), cap_notifier=notifier
    )
    assert slack.posted == []
    assert caps.list_cap_notifications(store, DEFAULT_ORG_ID) == []


def test_cap_notifier_releases_dedupe_on_slack_failure_and_retries():
    store = MemoryStore()
    clock = FakeClock(datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc))
    slack = FakeSlackClient(fail_channel="C_FLAKY")
    notifier = caps.CapNotifier(store, slack_client=slack, clock=clock)

    caps.set_org_cap_settings(
        store, DEFAULT_ORG_ID, auto_monthly_cap=1, cap_notify_channel="C_FLAKY", cap_thresholds=[100], at=clock()
    )
    store_limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=clock(), amount=1)

    # First attempt fails Slack delivery -> dedupe row is released, no crash.
    assert notifier.check_and_notify(DEFAULT_ORG_ID, trigger_class="auto", at=clock()) == []
    assert caps.list_cap_notifications(store, DEFAULT_ORG_ID) == []

    # Slack recovers -> next check succeeds and records dedupe row.
    slack.fail_channel = None
    sent = notifier.check_and_notify(DEFAULT_ORG_ID, trigger_class="auto", at=clock())
    assert len(sent) == 1
    assert len(slack.posted) == 1
    assert len(caps.list_cap_notifications(store, DEFAULT_ORG_ID)) == 1


# ---------------------------------------------------------------------------
# 5. Flow integration: run_incident (auto vs manual) & on_mention
# ---------------------------------------------------------------------------


def test_flow_run_incident_refuses_auto_at_cap_and_allows_manual_unless_blocked(tmp_path: Path):
    store = MemoryStore()
    slack = FakeSlackClient()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    flow = Flow(slack, "U_BOT", "B_BOT", events, store=store, org_id=DEFAULT_ORG_ID)

    # Set auto monthly cap = 0 -> auto investigation is immediately refused with cap_monthly, no agent turn starts.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, auto_monthly_cap=0, block_manual_work=False)

    with patch.object(flow, "agent_turn", return_value=None) as mock_turn:
        flow.run_incident("C_AUTO_1", "inc-0001-staleprices")
        assert mock_turn.call_count == 0

    refusals = store_events.list_events(store, DEFAULT_ORG_ID, event_type="investigation_refused")
    assert len(refusals) == 1
    assert refusals[0]["data"]["reason"] == "cap_monthly"
    assert any("cap_monthly" in m["text"] for m in slack.posted if m["channel"] == "C_AUTO_1")

    # Manual investigation via @Cinipal mention in a fresh incident channel STILL runs when block_manual_work=False.
    with patch.object(flow, "start") as mock_start:
        flow.on_mention(
            {"channel": "C_MAN_1", "ts": "100.1", "user": "U_HUMAN", "text": "<@U_BOT> investigate latency"},
            source="slack",
        )
        assert mock_start.call_count == 1

    # Now enable block_manual_work=True -> a new manual investigation is refused and no agent work starts.
    caps.set_org_cap_settings(store, DEFAULT_ORG_ID, block_manual_work=True)
    with patch.object(flow, "start") as mock_start:
        flow.on_mention(
            {"channel": "C_MAN_2", "ts": "200.1", "user": "U_HUMAN", "text": "<@U_BOT> investigate errors"},
            source="slack",
        )
        assert mock_start.call_count == 0

    assert any(e["channel"] == "C_MAN_2" and e["user"] == "U_HUMAN" for e in slack.ephemerals)


def test_flow_posts_cap_notification_to_configured_channel_after_unit_insert(tmp_path: Path):
    store = MemoryStore()
    slack = FakeSlackClient()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    flow = Flow(slack, "U_BOT", "B_BOT", events, store=store, org_id=DEFAULT_ORG_ID)

    caps.set_org_cap_settings(
        store,
        DEFAULT_ORG_ID,
        auto_monthly_cap=1,
        cap_notify_channel="C_OPS_CAPS",
        cap_thresholds=[80, 100],
    )

    with patch.object(flow, "agent_turn", return_value=None) as mock_turn:
        flow.run_incident("C_AUTO_OK", "inc-0002-staleprices")
        assert mock_turn.call_count == 1

    cap_posts = [m for m in slack.posted if m["channel"] == "C_OPS_CAPS"]
    # 1/1 crosses both 80% and 100%, each posted once to C_OPS_CAPS.
    assert len(cap_posts) == 2
    assert any("80%" in m["text"] for m in cap_posts)
    assert any("100%" in m["text"] for m in cap_posts)


# ---------------------------------------------------------------------------
# 6. Postgres integration (runs when DATABASE_URL is configured)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_cap_settings_and_notification_dedupe():
    database_url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(database_url)
    store = PostgresStore(database_url)
    org = create_org(store, f"m12-08-test-{datetime.now(timezone.utc).timestamp()}")
    org_id = org["org_id"]

    clock = FakeClock(datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc))
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ok": True, "ts": "1.1"}
    notifier = caps.CapNotifier(store, slack_client=slack, clock=clock)

    saved = caps.set_org_cap_settings(
        store,
        org_id,
        auto_monthly_cap=2,
        block_manual_work=True,
        cap_notify_channel="C_PG_CAPS",
        cap_thresholds=[50, 100],
        updated_by="admin-pg",
        at=clock(),
    )
    assert saved.auto_monthly_cap == 2
    assert saved.block_manual_work is True
    assert saved.cap_notify_channel == "C_PG_CAPS"
    assert saved.cap_thresholds == (50, 100)

    store_limits.increment_usage_counters(store, org_id, [("org", org_id)], "auto", at=clock(), amount=1)
    assert len(notifier.check_and_notify(org_id, trigger_class="auto", at=clock())) == 1
    assert len(notifier.check_and_notify(org_id, trigger_class="auto", at=clock())) == 0
    assert slack.chat_postMessage.call_count == 1
