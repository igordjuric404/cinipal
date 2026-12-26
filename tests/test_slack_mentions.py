"""Unit tests for M11-06 Slack mentions: thread replies, context, joined-only reads, private channels, reply box."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_mentions import (  # noqa: E402
    PRIVATE_CHANNEL_INVITE_MESSAGE,
    SlackMentionRouter,
)

ORG_ID = "00000000-0000-0000-0000-000000000001"


class FakeSlackClient:
    def __init__(self, *, replies: list[dict] | None = None, history: list[dict] | None = None) -> None:
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.joined_calls: list[str] = []
        self.replies_calls: list[str] = []
        self.history_calls: list[str] = []
        self._replies = list(replies or [])
        self._history = list(history or [])

    def chat_postMessage(self, **kwargs):
        self.posted.append(kwargs)
        return {"ok": True, "ts": f"1700000.{len(self.posted)}"}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True}

    def conversations_join(self, *, channel: str):
        self.joined_calls.append(channel)
        return {"ok": True}

    def conversations_replies(self, *, channel: str, ts: str):
        self.replies_calls.append(channel)
        return {"ok": True, "messages": self._replies}

    def conversations_history(self, *, channel: str, limit: int = 20):
        self.history_calls.append(channel)
        return {"ok": True, "messages": self._history[:limit]}


def test_non_incident_joined_channel_mention_thread_context_progress_update_and_reply_box():
    router = SlackMentionRouter(public_url="https://app.cinipal.test", thread_context_limit=3)
    router.mark_channel(ORG_ID, "C-GENERAL", joined=True)
    slack = FakeSlackClient(
        replies=[{"text": f"msg-{i}"} for i in range(5)],
    )
    captured_inputs: list[dict] = []

    rec = router.handle_mention(
        ORG_ID,
        channel_id="C-GENERAL",
        thread_ts="1700.1",
        message_ts="1700.2",
        asker_slack_user_id="U-ALICE",
        text="<@BOT> what changed on pricing? <#C-UNJOINED>",
        slack_client=slack,
        existing_investigation_id="inv-42",
        ask_runner=lambda **kw: (captured_inputs.append(kw), {"answer": "Cache TTL dropped."})[1],
    )
    assert rec["status"] == "replied"
    # Thread context capped at 3 latest messages; unjoined <#C-UNJOINED> was NEVER read.
    assert [m["text"] for m in captured_inputs[0]["thread_context"]] == ["msg-2", "msg-3", "msg-4"]
    assert slack.history_calls == []
    # Progress posted in thread, then updated via chat.update with link + reply box block.
    assert slack.posted[0]["thread_ts"] == "1700.1"
    assert len(slack.updated) == 1
    assert "https://app.cinipal.test/investigations/inv-42" in slack.updated[0]["text"]
    block_types = [b["type"] for b in slack.updated[0]["blocks"]]
    assert "input" in block_types and "actions" in block_types


def test_joined_only_reads_and_private_channel_never_auto_joined():
    router = SlackMentionRouter()
    slack = FakeSlackClient(replies=[{"text": "secret"}], history=[{"text": "secret"}])

    # Unjoined channel -> conversations.replies and conversations.history are NEVER called.
    assert router.read_thread_context(ORG_ID, "C-NOT-JOINED", "1700.1", slack_client=slack) == []
    assert router.read_channel_history(ORG_ID, "C-NOT-JOINED", slack_client=slack) == []
    assert slack.replies_calls == []
    assert slack.history_calls == []

    # Private channel -> conversations.join is NEVER called; manual invite message is posted.
    res = router.join_channel(ORG_ID, "G-PRIVATE", is_private=True, slack_client=slack)
    assert res["joined"] is False
    assert slack.joined_calls == []
    assert PRIVATE_CHANNEL_INVITE_MESSAGE in slack.posted[0]["text"]
