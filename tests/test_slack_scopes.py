"""Unit tests for M11-05 fixed Slack bot scopes and SLACK_AUTO_JOIN config."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_scopes import (  # noqa: E402
    SLACK_BOT_SCOPES,
    SLACK_OPTIONAL_SCOPES,
    load_manifest_bot_scopes,
    slack_auto_join_enabled,
)


def test_manifest_bot_scopes_equal_constant_and_include_channels_join():
    manifest_scopes = load_manifest_bot_scopes()
    assert set(manifest_scopes) == set(SLACK_BOT_SCOPES)
    assert len(manifest_scopes) == len(SLACK_BOT_SCOPES)
    assert "channels:join" in SLACK_BOT_SCOPES
    assert "channels:join" in SLACK_OPTIONAL_SCOPES


def test_slack_auto_join_default_on_and_respects_zero():
    assert slack_auto_join_enabled({}) is True
    assert slack_auto_join_enabled({"SLACK_AUTO_JOIN": "1"}) is True
    assert slack_auto_join_enabled({"SLACK_AUTO_JOIN": "0"}) is False
    assert slack_auto_join_enabled({"SLACK_AUTO_JOIN": "false"}) is False
