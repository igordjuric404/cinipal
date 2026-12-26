"""Unit tests for M11-05 Slack auto-join flag and manual-invite fallback."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_connection import (  # noqa: E402
    MANUAL_INVITE_MESSAGE,
    SlackJoinManager,
)


class _FakeSlackError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"ok": False, "error": code}


class _FakeWebClient:
    def __init__(self, errors_by_channel: dict[str, str] | None = None) -> None:
        self.errors_by_channel = errors_by_channel or {}
        self.join_calls: list[str] = []
        self.posts: list[tuple[str, str]] = []

    def conversations_join(self, *, channel: str) -> dict:
        self.join_calls.append(channel)
        if channel in self.errors_by_channel:
            raise _FakeSlackError(self.errors_by_channel[channel])
        return {"ok": True, "channel": {"id": channel}}

    def chat_postMessage(self, *, channel: str, text: str) -> dict:
        self.posts.append((channel, text))
        return {"ok": True, "ts": "1.0"}


def test_join_ok_with_auto_join_enabled():
    client = _FakeWebClient()
    mgr = SlackJoinManager(auto_join=True)
    res = mgr.join_channel(client, "C1")
    assert res["joined"] is True
    assert client.join_calls == ["C1"]
    assert mgr.channel_states["C1"] == "joined"


def test_join_skipped_when_auto_join_disabled():
    client = _FakeWebClient()
    mgr = SlackJoinManager(auto_join=False)
    res = mgr.join_channel(client, "C1")
    assert res["joined"] is False
    assert res["status"] == "auto_join_disabled"
    assert client.join_calls == []


@pytest.mark.parametrize(
    "error_code",
    ["not_in_channel", "method_not_supported_for_channel_type", "missing_scope"],
)
def test_join_declined_posts_manual_invite_once_and_does_not_block_other_channels(error_code: str):
    client = _FakeWebClient(errors_by_channel={"C-PRIV": error_code})
    mgr = SlackJoinManager(auto_join=True)

    r1 = mgr.join_channel(client, "C-PRIV")
    assert r1["joined"] is False
    assert r1["status"] == "needs_manual_invite"
    assert r1["posted_instruction"] is True
    assert mgr.channel_states["C-PRIV"] == "needs_manual_invite"
    assert client.posts == [("C-PRIV", MANUAL_INVITE_MESSAGE)]

    # Second attempt on the same channel does not duplicate the invite prompt.
    r2 = mgr.join_channel(client, "C-PRIV")
    assert r2["posted_instruction"] is False
    assert len(client.posts) == 1

    # Other channels still join cleanly after one channel failed.
    r3 = mgr.join_channel(client, "C-PUB")
    assert r3["joined"] is True
    assert mgr.channel_states["C-PUB"] == "joined"

    # Once manually invited, the channel transitions back to joined.
    mgr.mark_manually_invited("C-PRIV")
    assert mgr.channel_states["C-PRIV"] == "joined"
