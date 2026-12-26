"""The action executor (M02-04): write secrets only for an approved action, and never in a stored text."""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from app import flow as flow_mod
from app import messages as M
from app.eventlog import EventLog
from app.outbound import OutboundClient
from app.store import DEFAULT_ORG_ID, MemoryStore, action_history, investigations, proposals
from app.store import audit as store_audit
from stub_http import recording_server

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.base import ToolDef
from secrets_store import MemorySecretRepo, SecretStore
from tools.executor import ActionExecutor, ActionNotSentError
from tools.registry import DEMO_CONNECTION_IDS

pytestmark = pytest.mark.usefixtures("approvers")

MARKER = "marker-write-51c0de"
CONN = DEMO_CONNECTION_IDS["orders-sync"]
TOOL = "rebuild_price_cache"


def plugin(template="$.load.TOKEN"):
    tools = [
        ToolDef(TOOL, "write", metadata={"path": "rebuild-price-cache"}, headers={"Authorization": template}),
        ToolDef("read_prices", "read", metadata={"path": "prices"}),
    ]
    return SimpleNamespace(plugin_id="orders-sync", tools=lambda: tools)


@pytest.fixture
def secrets(tmp_path):
    store = SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek")), MemorySecretRepo())
    store.put(DEFAULT_ORG_ID, CONN, "write", MARKER)
    store.get_for_use = MagicMock(wraps=store.get_for_use)
    return store


def make_executor(secrets, approved=("act-1",), template="$.load.TOKEN", send=None):
    return ActionExecutor(
        org_id=DEFAULT_ORG_ID, send=send or OutboundClient(MemoryStore(), DEFAULT_ORG_ID).request,
        is_approved=lambda action_id: action_id in approved,
        secret_store=secrets, plugins={"orders-sync": plugin(template)},
    )


def run(executor, url, **changes):
    return executor.execute(**{
        "action_id": "act-1", "approved_by": "U1", "connection_id": CONN, "plugin_id": "orders-sync",
        "config": {"base_url": url}, "tool_name": TOOL, "params": {"k": "v"}, "integration_key": "orders-sync",
        "result_limit": 4096, **changes,
    })


def test_an_approved_action_is_sent_with_the_write_secret(secrets):
    with recording_server() as (url, received):
        response = run(make_executor(secrets), url)
    [request] = received
    assert response.status == 200
    assert request["path"] == "/admin/fix/rebuild-price-cache" and json.loads(request["body"]) == {"k": "v"}
    assert request["headers"]["authorization"] == MARKER
    assert request["headers"]["x-approved-by"] == "U1" and request["headers"]["x-proposal-id"] == "act-1"


@pytest.mark.parametrize("action_id", [None, "", "act-2"])
def test_without_an_approval_nothing_is_loaded_or_sent(secrets, action_id):
    with recording_server() as (url, received):
        with pytest.raises(ActionNotSentError):
            run(make_executor(secrets), url, action_id=action_id)
    assert received == []
    secrets.get_for_use.assert_not_called()


@pytest.mark.parametrize("template", ["$.load.token", "$.load.TOKEN2"])
def test_a_placeholder_without_an_exact_secret_sends_nothing(secrets, template):
    with recording_server() as (url, received):
        with pytest.raises(ActionNotSentError):
            run(make_executor(secrets, template=template), url)
    assert received == []


@pytest.mark.parametrize("changes", [{"tool_name": "read_prices"}, {"tool_name": "nope"}, {"plugin_id": "nope"}])
def test_only_a_write_tool_of_the_plugin_can_run(secrets, changes):
    send = MagicMock()
    with pytest.raises(ActionNotSentError):
        run(make_executor(secrets, send=send), "http://stub.test", **changes)
    send.assert_not_called()


def test_a_placeholder_in_the_approver_id_is_not_filled_in(secrets):
    with recording_server() as (url, received):
        run(make_executor(secrets), url, approved_by="$.load.TOKEN")
    assert received[0]["headers"]["x-approved-by"] == "$.load.TOKEN"


def run_flow(monkeypatch, url, make=None):
    """One Approve click through Flow. Returns every text that Flow stored, posted or gave to the agent."""
    monkeypatch.setattr(flow_mod, "ORDERS_SYNC_URL", url)
    store, cid, proposal_id = MemoryStore(), f"C{uuid.uuid4().hex[:8]}", f"prop-{uuid.uuid4().hex[:12]}"
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id=cid)
    fix = {"action": TOOL, "target": "orders-sync", "params": {}, "reason": "stale"}
    proposals.create_proposal(
        store, DEFAULT_ORG_ID, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id=cid,
        slack_ts="1.1", action=TOOL, target="orders-sync", params={}, reason="stale",
    )
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", EventLog(store=store, org_id=DEFAULT_ORG_ID), store=store)
    if make:
        flow._action_executor = lambda: make(flow)
    flow.agent_turn = MagicMock(return_value=None)
    flow.proposals[proposal_id] = {
        "state": "pending", "channel": cid, "ts": "1.1", "fix": fix, "plan": M.fix_plan(fix),
        "investigation_id": inv["id"],
    }
    flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": "U1"}}, approve=True)
    texts = [
        json.dumps(flow.events.get(cid), default=str),
        json.dumps(store_audit.list_audit_events(store, DEFAULT_ORG_ID), default=str),
        json.dumps(action_history.list_action_history(store, DEFAULT_ORG_ID, proposal_id=proposal_id), default=str),
        str(slack.mock_calls),
        str(flow.agent_turn.mock_calls),
    ]
    return flow, proposal_id, "\n".join(texts)


def test_a_demo_fix_goes_through_the_executor_without_a_credential(monkeypatch):
    with recording_server() as (url, received):
        flow, proposal_id, _ = run_flow(monkeypatch, url)
    [request] = received
    assert request["path"] == "/admin/fix/rebuild-price-cache"
    assert request["headers"]["x-proposal-id"] == proposal_id and "authorization" not in request["headers"]
    assert flow.proposals[proposal_id]["state"] == "executed"


@pytest.mark.parametrize("status", [200, 500])
def test_the_value_is_in_no_event_message_or_agent_input(monkeypatch, secrets, capsys, status):
    def make(flow):
        return ActionExecutor(org_id=flow.org_id, send=flow.outbound.request, is_approved=flow._is_approved_action,
                              secret_store=secrets, plugins={"orders-sync": plugin()})

    with recording_server(status) as (url, received):
        _, _, texts = run_flow(monkeypatch, url, make)
    assert received[0]["headers"]["authorization"] == MARKER
    assert MARKER not in texts + capsys.readouterr().out
    assert "$.load.TOKEN" in texts and "[redacted]" in texts


def test_a_missing_secret_ends_as_failed_and_not_as_unknown(monkeypatch):
    def make(flow):
        return ActionExecutor(org_id=flow.org_id, send=flow.outbound.request, is_approved=flow._is_approved_action,
                              plugins={"orders-sync": plugin()})

    with recording_server() as (url, received):
        flow, proposal_id, _ = run_flow(monkeypatch, url, make)
    assert received == []
    assert flow.proposals[proposal_id]["state"] == "failed"
