"""Unit tests for M11-02 agent and approver identity on actions (REQ-GOV-201)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.action_identity import (  # noqa: E402
    DEFAULT_AGENT_IDENTITY,
    build_action_identity,
)
from connectors.orders_sync import OrdersSyncPlugin  # noqa: E402
from tools.executor import ActionExecutor  # noqa: E402


def test_approved_action_records_agent_and_approver_while_deny_omits_approver():
    approved = build_action_identity(
        decision="approved",
        approver_user_id="user-alice-123",
        org_agent_id="cinipal-prod-agent",
    )
    assert approved["proposed_by_agent"] == "cinipal-prod-agent"
    assert approved["approved_by_user_id"] == "user-alice-123"

    default_agent = build_action_identity(decision="approved", approver_user_id="user-bob-456")
    assert default_agent["proposed_by_agent"] == DEFAULT_AGENT_IDENTITY
    assert default_agent["approved_by_user_id"] == "user-bob-456"

    denied = build_action_identity(decision="denied", approver_user_id="user-alice-123")
    assert denied["proposed_by_agent"] == DEFAULT_AGENT_IDENTITY
    assert denied["approved_by_user_id"] is None

    with pytest.raises(ValueError, match="approved_by_user_id"):
        build_action_identity(decision="approved", approver_user_id="")


def test_executor_sends_x_agent_id_header_on_approved_write():
    captured: dict = {}

    def _fake_send(method: str, url: str, *, body=None, headers=None, **_kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["headers"] = dict(headers or {})
        return {"status": 200, "body": '{"ok": true}'}

    plugin = OrdersSyncPlugin()
    write_tool = next(t for t in plugin.tools() if t.kind == "write")
    executor = ActionExecutor(
        org_id="00000000-0000-0000-0000-000000000001",
        send=_fake_send,
        is_approved=lambda _aid: True,
    )
    res = executor.execute(
        action_id="prop-1",
        approved_by="U-ALICE",
        proposed_by_agent="cinipal-oncall-bot",
        connection_id=None,
        plugin_id=plugin.plugin_id,
        config={"base_url": "http://orders-sync:8080"},
        tool_name=write_tool.name,
        params={"service": "pricing"},
        integration_key=plugin.plugin_id,
    )
    assert res["status"] == 200
    assert captured["headers"]["X-Approved-By"] == "U-ALICE"
    assert captured["headers"]["X-Agent-Id"] == "cinipal-oncall-bot"
    assert captured["headers"]["X-Proposal-Id"] == "prop-1"
