import threading
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from slack_bolt.request import BoltRequest
from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

import app.flow as flow_module
from app.flow import MAX_QUESTION_CHARS, Flow
from app.injection import wrap_turn_input
from app.main import build
from app.store import MemoryStore
from test_skill_loader import make_flow, md


def payload(name="queue-triage", text=""):
    return {"command": f"/{name}", "channel_id": "C-SLASH", "user_id": "U1", "text": text}


def test_bolt_dispatches_new_skill_without_restart(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setenv("SKILLS_API_KEY", "unit-skills-key")
    def auth_test(self, **_kwargs):
        return SlackResponse(client=self, http_verb="POST", api_url="https://slack.com/api/auth.test",
                             req_args={}, data={"ok": True, "user_id": "UBOT", "team_id": "T1"},
                             headers={}, status_code=200)

    monkeypatch.setattr(WebClient, "auth_test", auth_test)
    captured = []
    monkeypatch.setattr(Flow, "start", lambda self, target, command, respond: captured.append((target, command)))
    handler, api, _judge = build({"user_id": "UBOT", "bot_id": "BBOT"}, store=MemoryStore())
    client = TestClient(api)
    headers = {"Authorization": "Bearer unit-skills-key"}
    assert client.get("/slack/skill-commands").status_code == 401
    assert client.get("/slack/skill-commands", headers=headers).json() == {"skills": []}
    for name in ("cinipal", "queue-triage"):
        result = client.post("/skills", content=md(name, "Check queues."), headers=headers)
        assert result.status_code == 201
    assert client.get("/slack/skill-commands", headers=headers).json() == {
        "skills": [{"name": "queue-triage", "description": "Check queues."}]
    }
    for command in (payload(text="  a   b  "), payload("cinipal", text="link 123")):
        response = handler.app.dispatch(BoltRequest(body=command, mode="socket_mode"))
        assert response.status == 200
    assert [(target.__name__, command) for target, command in captured] == [
        ("on_skill_command", payload(text="  a   b  ")),
        ("on_slash_command", payload("cinipal", text="link 123")),
    ]


@pytest.mark.parametrize("text, threaded", [("  " + "ü" * MAX_QUESTION_CHARS, True), ("", False)])
def test_skill_ask_runs_on_existing_queue_and_attributes_answer(monkeypatch, text, threaded):
    flow = make_flow(MemoryStore())
    flow.skills.create(md("queue-triage", "Check queues.", "Count the items.\n"))
    flow.skills.add_file("queue-triage", "private.txt", b"not loaded")
    flow.client.users_info.return_value = {"user": {"id": "U1"}}
    cmd = payload(text=text)
    cid = cmd["channel_id"]
    partition = flow.ensure_investigation(cid) if threaded else cid
    flow.sessions[cid] = "earlier-session"
    execution = {}

    def run_turn(_cid, _turn, input_obj, _on_line, _name, _timeout):
        execution["thread"] = threading.current_thread().name
        execution["input"] = input_obj
        return {"ok": True, "result": {"answer": "Queue checked.", "evidence": []}, "session_id": "skill-session"}

    monkeypatch.setattr(flow_module, "run_turn", run_turn)
    respond = MagicMock()
    if threaded:
        cmd["thread_ts"] = "1700000000.000001"
    flow.on_skill_command(cmd, respond)
    respond.assert_not_called()
    assert flow.client.chat_postMessage.call_args.kwargs.get("thread_ts") == cmd.get("thread_ts")
    assert execution["thread"].startswith(f"wf-{partition[:16]}")
    assert execution["input"]["skill"] == "queue-triage"
    assert execution["input"]["skill_input"] == text[:MAX_QUESTION_CHARS]
    assert execution["input"]["skill_body"] == "Count the items.\n"
    assert execution["input"]["session_id"] is None
    assert flow.sessions[cid] == "earlier-session"
    assert "*Skill*: `queue-triage`" in flow.client.chat_update.call_args.kwargs["blocks"][0]["text"]["text"]
    assert any(ev["type"] == "skill_invoked" for ev in flow.events.get(cid))
    assert wrap_turn_input(execution["input"])["skill_input"].startswith("<<<CINIPAL_UNTRUSTED_DATA>>>")
    flow.workflow.close()


@pytest.mark.parametrize("published", [False, True])
def test_unknown_skill_lists_options_without_starting_turn(published):
    flow = make_flow(MemoryStore())
    flow.answer_question = MagicMock()
    if published:
        flow.skills.create(md("queue-triage", "Check queues."))
    respond = MagicMock()
    flow.on_skill_command(payload("unknown"), respond)
    respond.assert_called_once_with(
        text=f"Available skill commands: {'`/queue-triage`' if published else 'none.'}",
        response_type="ephemeral",
    )
    flow.answer_question.assert_not_called()
    flow.client.chat_postMessage.assert_not_called()


def test_bot_cannot_start_skill_turn():
    flow = make_flow(MemoryStore())
    flow.skills.create(md("queue-triage", "Check queues."))
    flow.client.users_info.return_value = {"user": {"id": "U1", "is_bot": True}}
    respond = MagicMock()
    flow.on_skill_command(payload(), respond)
    respond.assert_called_once_with(text="Could not verify your Slack user.", response_type="ephemeral")
    flow.client.chat_postMessage.assert_not_called()
