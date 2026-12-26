"""Unit tests for M11-08 alert-type channel filter match, progress reply, and completion link."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from connector.app.slack_channels import ChannelSettingsStore, handle_alert_channel_message  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"


class _FakeSlack:
    def __init__(self) -> None:
        self.posted: list[dict] = []

    def chat_postMessage(self, **kwargs):
        self.posted.append(kwargs)
        return {"ok": True}


def test_alert_channel_matching_gets_progress_then_link_and_non_matching_gets_nothing():
    store = ChannelSettingsStore()
    store.update_settings(
        ORG_ID,
        "C-ALERTS",
        actor_role="admin",
        actor_user_id="admin-1",
        channel_type="alert",
        auto_investigate_filter={"action": "Investigate", "labels": {"service": "orders", "severity": "critical"}},
    )
    repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")
    slack = _FakeSlack()

    # Non-matching alert -> zero replies and zero investigations.
    non_match = handle_alert_channel_message(
        ORG_ID,
        channel_id="C-ALERTS",
        message_ts="1700.1",
        alert_payload={"alertname": "DiskWarn", "labels": {"service": "billing", "severity": "warning"}},
        settings_store=store,
        investigation_repo=repo,
        slack_client=slack,
    )
    assert non_match is None
    assert slack.posted == []
    assert repo.enqueued_jobs == []

    # Matching alert -> progress reply ('Investigating...') then investigation link in thread.
    matched = handle_alert_channel_message(
        ORG_ID,
        channel_id="C-ALERTS",
        message_ts="1700.2",
        alert_payload={"alertname": "Orders5xx", "labels": {"service": "orders", "severity": "critical"}},
        settings_store=store,
        investigation_repo=repo,
        slack_client=slack,
    )
    assert matched is not None
    assert len(repo.enqueued_jobs) == 1
    assert len(slack.posted) == 2
    assert slack.posted[0]["thread_ts"] == "1700.2"
    assert "Investigating" in slack.posted[0]["text"]
    assert matched["canvasUrl"] in slack.posted[1]["text"]
