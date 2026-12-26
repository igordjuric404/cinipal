from unittest.mock import MagicMock, Mock

import pytest

from app import kb, main
from app.flow import Flow
from app.knowledge_proposals import memory_download
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, knowledge, knowledge_proposals

ORG = DEFAULT_ORG_ID
CHANNEL = "C_INC"
THREAD = "1700000000.000001"
CARD = "1700000000.000002"
RULE = "StalePrices"
FACT = "The price cache refreshes on Mondays."
CANDIDATES = [{"title": "Price cache schedule", "body": FACT, "evidence_refs": ["ev-1"]}]


@pytest.fixture
def slack_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit")
    monkeypatch.setenv("KB_DIR", str(tmp_path))
    monkeypatch.delenv("CINIPAL_PUBLIC_URL", raising=False)
    monkeypatch.setattr(kb, "root", lambda *_: str(tmp_path))
    bolt = MagicMock()
    bolt.client.chat_postMessage.return_value = {"ts": CARD}
    bolt.client.chat_update.return_value = {"ts": CARD}
    monkeypatch.setattr(main, "App", lambda **_: bolt)
    monkeypatch.setattr(main, "SocketModeHandler", Mock())
    store = MemoryStore()
    flows = []

    def make_flow(*args, **kwargs):
        flow = Flow(*args, **kwargs)
        flows.append(flow)
        monkeypatch.setattr(flow, "resolve_slack_actor", lambda *_a, **_kw: ({"id": "U_PERSON"}, None, ""))
        monkeypatch.setattr(flow, "start", lambda fn, *args: fn(*args))
        return flow

    monkeypatch.setattr(main, "Flow", make_flow)
    main.build({"user_id": "UBOT"}, store=store)
    handlers = {call.args[0]: call for call in bolt.action.call_args_list}
    return flows[0], bolt, handlers


def propose(flow, *, origin="slack", root_cause_ts=None):
    inv = investigations.create_investigation(
        flow.store, ORG, slack_channel_id=CHANNEL, thread_ts=THREAD if root_cause_ts is None else None,
        origin=origin,
    )
    prop, = flow.knowledge_proposals.propose_memories_from_investigation(
        CHANNEL, inv["id"], CANDIDATES, root_cause_ts=root_cause_ts, alert_rule=RULE,
    )
    return inv, prop


def click(bolt, handlers, action, prop, *, channel=CHANNEL):
    assert action in handlers
    handler = bolt.action.return_value.call_args_list[list(handlers).index(action)].args[0]
    ack = Mock()
    handler(ack, {
        "actions": [{"action_id": action, "value": prop["id"]}],
        "user": {"id": "U_PERSON"},
        "channel": {"id": channel},
        "container": {"message_ts": CARD},
    })
    ack.assert_called_once_with()


def test_thread_card_download_and_idempotent_approval(slack_flow, tmp_path):
    flow, bolt, handlers = slack_flow
    inv, prop = propose(flow)
    posted = bolt.client.chat_postMessage.call_args.kwargs
    assert posted["thread_ts"] == THREAD
    assert FACT in posted["blocks"][1]["text"]["text"]
    assert "Price cache schedule" in posted["blocks"][0]["text"]["text"]
    assert {button["action_id"]: button["text"]["text"] for button in posted["blocks"][-1]["elements"]} == {
        "memory_approve": "Approve", "memory_reject": "Reject", "memory_download": "Download",
    }
    assert prop["state"] == "proposed"
    assert flow.memory_input(RULE) == []
    assert not (tmp_path / prop["target_path"]).exists()

    filename, content = memory_download(prop)
    assert filename.endswith(".md")
    assert FACT in content
    click(bolt, handlers, "memory_download", prop, channel="C_OTHER")
    bolt.client.files_upload_v2.assert_not_called()
    click(bolt, handlers, "memory_download", prop)
    bolt.client.files_upload_v2.assert_called_once_with(
        channel=CHANNEL, thread_ts=THREAD, filename=filename, content=content,
    )
    assert knowledge_proposals.get_proposal(flow.store, ORG, prop["id"])["state"] == "proposed"

    click(bolt, handlers, "memory_approve", prop)
    click(bolt, handlers, "memory_approve", prop)
    bolt.client.chat_update.assert_called_once()
    update = bolt.client.chat_update.call_args.kwargs
    assert (update["channel"], update["ts"]) == (CHANNEL, CARD)
    assert all(block["type"] != "actions" for block in update["blocks"])
    assert "Approved by <@U_PERSON>" in update["blocks"][-1]["text"]["text"]
    doc = knowledge.get_published_document(flow.store, ORG, prop["target_path"])
    assert (doc["kind"], doc["status"], doc["version"]) == ("memory", "published", 1)
    assert doc["source_investigation_id"] == inv["id"]
    assert doc["source_session_url"] == "https://app.slack.com/archives/C_INC/p1700000000000001"
    assert doc["source_session_url"] in update["text"]
    assert inv["id"] in content and doc["source_session_url"] in content
    assert (tmp_path / prop["target_path"]).read_text() == content
    assert knowledge.search_documents(flow.store, ORG, RULE)[0]["path"] == prop["target_path"]


def test_rejection_stays_auditable_and_not_searchable(slack_flow, tmp_path):
    flow, bolt, handlers = slack_flow
    inv, prop = propose(flow, root_cause_ts=THREAD)
    assert bolt.client.chat_postMessage.call_args.kwargs["thread_ts"] == THREAD
    click(bolt, handlers, "memory_reject", prop)
    click(bolt, handlers, "memory_approve", prop)
    update = bolt.client.chat_update.call_args.kwargs
    assert update["ts"] == CARD
    assert all(block["type"] != "actions" for block in update["blocks"])
    assert "Rejected by <@U_PERSON>" in update["blocks"][-1]["text"]["text"]
    stored = knowledge_proposals.get_proposal(flow.store, ORG, prop["id"])
    assert (stored["state"], stored["decided_by"], stored["investigation_id"]) == ("rejected", "U_PERSON", inv["id"])
    assert knowledge.search_documents(flow.store, ORG, "Price cache") == []
    assert not (tmp_path / prop["target_path"]).exists()


def test_web_proposal_and_decision_are_session_events(slack_flow, monkeypatch):
    flow, bolt, _ = slack_flow
    monkeypatch.setenv("CINIPAL_PUBLIC_URL", "https://cinipal.example/")
    inv, prop = propose(flow, origin="web")
    bolt.client.chat_postMessage.assert_not_called()
    published = flow.knowledge_proposals.approve_and_publish_web(prop["id"], actor_id="person", actor_role="member")
    assert flow.knowledge_proposals.approve_and_publish_web(
        prop["id"], actor_id="person", actor_role="member",
    ) == published
    bolt.client.chat_update.assert_not_called()
    doc = knowledge.get_published_document(flow.store, ORG, prop["target_path"])
    assert doc["source_session_url"] == f"https://cinipal.example/investigations/{inv['id']}"
    events = [event for event in flow.events.get() if event["data"].get("proposal_id") == prop["id"]]
    assert [event["data"]["state"] for event in events] == ["proposed", "published"]

    _, slack_prop = propose(flow, root_cause_ts=THREAD)
    flow.knowledge_proposals.reject_memory_web(slack_prop["id"], actor_id="person", actor_role="admin")
    assert "Rejected by an organization reviewer" in bolt.client.chat_update.call_args.kwargs["text"]


def test_approved_memory_reaches_subsequent_investigate_and_ask_inputs(slack_flow, monkeypatch):
    flow, bolt, handlers = slack_flow
    _, prop = propose(flow)
    click(bolt, handlers, "memory_approve", prop)
    inv = investigations.create_investigation(flow.store, ORG, slack_channel_id="C_SECOND")
    agent_turn = Mock(return_value={"result": {}})
    monkeypatch.setattr(flow, "agent_turn", agent_turn)
    flow._run_investigate_step("C_SECOND", "inc-2", f"Alert firing: {RULE}", "", inv["id"], {})
    investigation_input = agent_turn.call_args.args[3]
    assert FACT in investigation_input["memories"][0]["text"]
    assert investigation_input["memories"][0]["path"] == prop["target_path"]

    flow.sessions["C_SECOND"] = "session-id"
    ask_inputs = []

    def ask(_channel, _turn, make_input, *_args, **_kwargs):
        ask_inputs.append(make_input())
        return {"ok": False, "error": "test ended after capturing input"}

    monkeypatch.setattr(flow, "run_agent", ask)
    flow.answer_question("C_SECOND", "123", "456", "price cache schedule", "U_PERSON", 0, inv["id"])
    assert ask_inputs[0]["memories"] == investigation_input["memories"]


def test_manual_creation_refused_and_invalid_candidates_skipped(slack_flow):
    flow, bolt, _ = slack_flow
    with pytest.raises(ValueError, match="approved investigation proposal"):
        knowledge.put_document_version(flow.store, ORG, path="memories/manual.md", kind="memory", body=FACT)
    with pytest.raises(ValueError, match="must be proposed by an investigation"):
        knowledge_proposals.create_proposal(
            flow.store, ORG, kind="memory", source="chat", target_path="memories/manual.md", body=FACT,
        )
    assert flow.knowledge_proposals.propose_from_chat(
        CHANNEL, THREAD, None, {"kind": "doc_edit", "path": "memories/manual.md", "body": FACT},
    ) is None
    inv = investigations.create_investigation(flow.store, ORG, slack_channel_id=CHANNEL)
    assert flow.knowledge_proposals.propose_memories_from_investigation(
        CHANNEL, inv["id"], [None, {"title": "No body"}, {"body": "No title"}],
    ) == []
    assert flow.knowledge_proposals.propose_memories_from_investigation(CHANNEL, None, CANDIDATES) == []
    bolt.client.chat_postMessage.assert_not_called()


def test_download_error_does_not_decide_proposal(slack_flow):
    flow, bolt, handlers = slack_flow
    _, prop = propose(flow)
    bolt.client.files_upload_v2.side_effect = RuntimeError("upload error")
    click(bolt, handlers, "memory_download", prop)
    bolt.client.chat_postEphemeral.assert_called_once()
    assert knowledge_proposals.get_proposal(flow.store, ORG, prop["id"])["state"] == "proposed"
