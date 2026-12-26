"""Unit tests for M11-08 mentionless thread follow-ups, bot/subtype filtering, and proactive findings cap."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_channels import (  # noqa: E402
    ChannelSettingsStore,
    ProactiveFindingsEmitter,
    route_incident_thread_followup,
)

ORG_ID = "00000000-0000-0000-0000-000000000001"


class _FakeSlack:
    def __init__(self) -> None:
        self.posted: list[dict] = []

    def chat_postMessage(self, **kwargs):
        self.posted.append(kwargs)
        return {"ok": True}


def test_proactive_incident_thread_followup_and_bot_subtype_ignores():
    store = ChannelSettingsStore()
    store.update_settings(
        ORG_ID, "C-INC", actor_role="admin", actor_user_id="admin-1", channel_type="incident", proactive=True
    )
    slack = _FakeSlack()
    threads = {("C-INC", "1700.1")}

    # Mentionless human reply in proactive incident thread -> answered in thread.
    ok = route_incident_thread_followup(
        ORG_ID,
        {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.2", "text": "did latency drop?"},
        settings_store=store,
        investigation_threads=threads,
        slack_client=slack,
        followup_runner=lambda ev: f"Checked: {ev['text']}",
    )
    assert ok is True
    assert len(slack.posted) == 1
    assert slack.posted[0]["thread_ts"] == "1700.1"

    # Bot message and subtypes NEVER trigger handler.
    for ignored in (
        {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.3", "bot_id": "B-1", "text": "bot"},
        {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.4", "subtype": "channel_join", "text": "joined"},
        {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.5", "subtype": "message_changed", "text": "edit"},
        {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.6", "subtype": "message_deleted", "text": "del"},
    ):
        assert (
            route_incident_thread_followup(
                ORG_ID,
                ignored,
                settings_store=store,
                investigation_threads=threads,
                slack_client=slack,
                followup_runner=lambda _ev: "should-not-run",
            )
            is False
        )
    assert len(slack.posted) == 1

    # With proactive OFF, the same human thread reply gets no answer.
    store.update_settings(ORG_ID, "C-INC", actor_role="admin", actor_user_id="admin-1", proactive=False)
    assert (
        route_incident_thread_followup(
            ORG_ID,
            {"channel": "C-INC", "thread_ts": "1700.1", "ts": "1700.7", "text": "anyone there?"},
            settings_store=store,
            investigation_threads=threads,
            slack_client=slack,
            followup_runner=lambda _ev: "should-not-run",
        )
        is False
    )
    assert len(slack.posted) == 1


def test_proactive_findings_stop_at_configured_cap():
    store = ChannelSettingsStore()
    store.update_settings(
        ORG_ID, "C-INC", actor_role="admin", actor_user_id="admin-1", channel_type="incident", proactive=True
    )
    slack = _FakeSlack()
    emitter = ProactiveFindingsEmitter(max_findings=3)

    results = [
        emitter.emit_finding(
            ORG_ID,
            incident_id="inc-1",
            channel_id="C-INC",
            thread_ts="1700.1",
            summary=f"Finding #{i}",
            evidence_timestamp=f"2026-12-26T21:0{i}:00Z",
            evidence_source="loki",
            settings_store=store,
            slack_client=slack,
        )
        for i in range(5)
    ]
    assert results == [True, True, True, False, False]
    assert len(slack.posted) == 3
