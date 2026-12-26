"""Unit tests for M11-08 Slack channel settings storage and admin-only mutation."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.errors import ApiError, ErrorCode  # noqa: E402
from connector.app.slack_channels import ChannelSettingsStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"


def test_channel_settings_admin_only_and_defaults():
    store = ChannelSettingsStore()
    default = store.get_settings(ORG_ID, "C-1")
    assert default["type"] == "general"
    assert default["proactive"] is False

    # Non-admin changing type or proactive gets 403 permission_denied.
    with pytest.raises(ApiError) as exc1:
        store.update_settings(ORG_ID, "C-1", actor_role="member", actor_user_id="u-1", channel_type="incident")
    assert exc1.value.code is ErrorCode.permission_denied
    assert exc1.value.status == 403

    with pytest.raises(ApiError) as exc2:
        store.update_settings(ORG_ID, "C-1", actor_role="member", actor_user_id="u-1", proactive=True)
    assert exc2.value.code is ErrorCode.permission_denied

    # Admin succeeds and persists type + proactive flag.
    updated = store.update_settings(
        ORG_ID,
        "C-1",
        actor_role="admin",
        actor_user_id="u-admin",
        channel_type="incident",
        proactive=True,
    )
    assert updated["type"] == "incident"
    assert updated["proactive"] is True
    assert store.get_settings(ORG_ID, "C-1")["proactive"] is True
