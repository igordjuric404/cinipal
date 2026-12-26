"""Unit tests for M11-06 Slack asker identity mapping, unlinked refusal, and broker credential scoping."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_mentions import UNLINKED_ASKER_MESSAGE, SlackMentionRouter  # noqa: E402
from tests.test_slack_mentions import FakeSlackClient  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"


def test_unlinked_asker_refused_without_starting_turn_and_linked_asker_uses_broker_identity():
    router = SlackMentionRouter(public_url="https://app.cinipal.test")
    router.mark_channel(ORG_ID, "C-OPS", joined=True)
    slack = FakeSlackClient()
    started_calls: list[dict] = []
    broker_calls: list[tuple[str, str]] = []

    # Unlinked asker -> refused with link-account message and zero turns started.
    refused = router.handle_mention(
        ORG_ID,
        channel_id="C-OPS",
        thread_ts="1800.1",
        message_ts="1800.1",
        asker_slack_user_id="U-UNLINKED",
        text="<@BOT> investigate checkout 500s",
        slack_client=slack,
        investigation_starter=lambda **kw: (started_calls.append(kw), {"canvasId": "inv-x"})[1],
        credential_broker=lambda oid, uid: (broker_calls.append((oid, uid)), {"token": f"tok-{uid}"})[1],
    )
    assert refused["status"] == "refused_unlinked"
    assert started_calls == []
    assert broker_calls == []
    assert UNLINKED_ASKER_MESSAGE in slack.posted[0]["text"]

    # Linked asker -> broker receives linked_user_id, investigation runs, reply links to web app.
    router.link_account(ORG_ID, "U-ALICE", "user-alice-99")
    ok = router.handle_mention(
        ORG_ID,
        channel_id="C-OPS",
        thread_ts="1900.1",
        message_ts="1900.1",
        asker_slack_user_id="U-ALICE",
        text="<@BOT> investigate checkout 500s",
        slack_client=slack,
        investigation_starter=lambda **kw: (started_calls.append(kw), {"canvasId": "inv-99", "summary": "Found RCA"})[1],
        credential_broker=lambda oid, uid: (broker_calls.append((oid, uid)), {"token": f"tok-{uid}"})[1],
    )
    assert ok["status"] == "replied"
    assert broker_calls == [(ORG_ID, "user-alice-99")]
    assert started_calls[0]["actor_user_id"] == "user-alice-99"
    assert started_calls[0]["credentials"] == {"token": "tok-user-alice-99"}
    assert "https://app.cinipal.test/investigations/inv-99" in slack.updated[-1]["text"]
