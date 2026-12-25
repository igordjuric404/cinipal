"""Unit tests for M10-13: thumbs feedback capture on investigations."""

import json
import re
import time

from app import messages as M
from app.eventlog import EventLog
from app.feedback import DESCRIPTION_ACTION, DESCRIPTION_BLOCK, MODAL_CALLBACK, modal_view
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, feedback, investigations, sessions
from conftest import ROOT


class FakeSlackClient:
    def __init__(self):
        self.views = []
        self.ephemerals = []
        self.posted = []
        self.updated = []

    def users_info(self, *, user):
        return {"user": {"id": user, "is_bot": False, "real_name": "A Human", "team_id": "T1"}}

    def views_open(self, **kwargs):
        self.views.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}

    def chat_postMessage(self, **kwargs):
        ts = f"1700000000.{len(self.posted) + 1:06d}"
        self.posted.append({**kwargs, "ts": ts})
        return {"ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True}


def make_flow(tmp_path):
    store = MemoryStore()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store)
    client = FakeSlackClient()
    flow = Flow(client, "UBOT", "BBOT", events, store=store)
    return flow, client, store


def make_investigation(store, channel="C-FEEDBACK"):
    return investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id=channel,
        thread_ts="",
    )


def click_body(inv, session_id=None, user="U-HUMAN", channel="C-FEEDBACK"):
    return {
        "actions": [{"value": M.feedback_value(inv["id"], session_id)}],
        "user": {"id": user, "team_id": "T1"},
        "team": {"id": "T1"},
        "channel": {"id": channel},
        "container": {"type": "message", "channel_id": channel, "message_ts": "1700000000.000001"},
        "trigger_id": "trigger-test",
    }


def submit_view(flow, view, description, user="U-HUMAN"):
    values = {DESCRIPTION_BLOCK: {DESCRIPTION_ACTION: {"type": "plain_text_input", "value": description}}}
    modal = dict(view)
    modal["state"] = {"values": values}
    acks = []
    flow.feedback.on_submit(lambda **kwargs: acks.append(kwargs), {"user": {"id": user}}, modal)
    return acks


def wait_for(predicate, timeout=3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def action_blocks(blocks):
    return [block for block in blocks if block.get("type") == "actions"]


def test_feedback_migration_has_required_shape():
    sql = (ROOT / "db" / "migrations" / "1013_feedback.sql").read_text(encoding="utf-8")
    match = re.search(r"CREATE TABLE IF NOT EXISTS feedback\s*\((.*?)\n\);", sql, re.IGNORECASE | re.DOTALL)
    assert match
    body = match.group(1)
    for column in (
        "id uuid", "org_id uuid NOT NULL", "investigation_id uuid NOT NULL", "session_id uuid",
        "direction text NOT NULL", "description text", "user_id text NOT NULL", "source text NOT NULL",
        "created_at timestamptz", "superseded_by uuid",
    ):
        assert column in body
    assert "CHECK (direction IN ('up', 'down'))" in body
    assert "CHECK (source IN ('slack_button', 'slack_reaction', 'web', 'mcp'))" in body
    assert "direction = 'up' OR (description IS NOT NULL AND length(description) > 0)" in body
    assert "CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_one_current_per_user" in sql


def test_direction_description_rule_and_idempotent_replace_with_history():
    store = MemoryStore()
    inv = make_investigation(store)
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], status="idle")

    try:
        feedback.record_feedback(
            store, DEFAULT_ORG_ID, investigation_id=inv["id"], user_id="U1",
            direction="down", source="slack_button", description="   ",
        )
        raise AssertionError("empty thumbs-down description accepted")
    except ValueError as e:
        assert "requires a description" in str(e)
    try:
        feedback.record_feedback(
            store, DEFAULT_ORG_ID, investigation_id=inv["id"], user_id="U1",
            direction="sideways", source="slack_button",
        )
        raise AssertionError("bad direction accepted")
    except ValueError:
        pass

    first = feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=inv["id"], session_id=sess["id"], user_id="U1",
        direction="up", source="slack_button",
    )
    assert first["created"] is True and first["replaced"] is False
    assert first["org_id"] == DEFAULT_ORG_ID
    assert first["investigation_id"] == inv["id"]
    assert first["session_id"] == sess["id"]
    assert first["direction"] == "up" and first["source"] == "slack_button"

    repeat = feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=inv["id"], user_id="U1",
        direction="up", source="slack_button",
    )
    assert repeat["id"] == first["id"] and repeat["created"] is False
    assert len(feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])) == 1

    changed = feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=inv["id"], user_id="U1",
        direction="down", source="slack_button", description="The root cause missed the queue backlog.",
    )
    assert changed["created"] is True and changed["replaced"] is True
    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert len(rows) == 2
    old = feedback.get_feedback(store, DEFAULT_ORG_ID, first["id"])
    assert old["superseded_by"] == changed["id"]
    current = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"], include_superseded=False)
    assert [row["id"] for row in current] == [changed["id"]]
    assert current[0]["description"] == "The root cause missed the queue backlog."


def test_lineage_read_tracks_feedback_across_reinvestigations():
    store = MemoryStore()
    parent = make_investigation(store, "C-PARENT")
    child = investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-CHILD",
        thread_ts="",
        parent_investigation_id=parent["id"],
    )
    first = feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=parent["id"], user_id="U1",
        direction="down", source="slack_button", description="Wrong component.",
    )
    second = feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=child["id"], user_id="U2",
        direction="up", source="slack_button",
    )

    assert feedback.investigation_lineage_ids(store, DEFAULT_ORG_ID, child["id"]) == [parent["id"], child["id"]]
    rows = feedback.list_lineage_feedback(store, DEFAULT_ORG_ID, child["id"])
    assert [row["id"] for row in rows] == [first["id"], second["id"]]
    assert rows[0]["investigation_id"] == parent["id"], "the first run keeps its own attribution"
    assert rows[1]["investigation_id"] == child["id"], "the re-run is linked in the same history"


def test_root_cause_and_chat_answer_carry_feedback_buttons():
    inv_id = "00000000-0000-4000-8000-00000000feed"
    session_id = "00000000-0000-4000-8000-00000000beef"
    result = {
        "root_cause": {"summary": "database pool exhausted", "component": "database", "trigger_component": "worker"},
        "evidence": [], "ruled_out": [], "confidence": "high",
    }
    _text, blocks = M.root_cause_message(result, investigation_id=inv_id, session_id=session_id)
    feedback_blocks = [b for b in action_blocks(blocks) if b.get("block_id") == "cinipal_feedback"]
    assert len(feedback_blocks) == 1
    actions = {element["action_id"]: element for element in feedback_blocks[0]["elements"]}
    assert set(actions) == {"feedback_up", "feedback_down"}
    payload = json.loads(actions["feedback_up"]["value"])
    assert payload == {"investigation_id": inv_id, "session_id": session_id}

    _answer_text, answer_blocks = M.ask_answer_message(
        {"answer": "The queue filled because workers stopped.", "evidence": []},
        investigation_id=inv_id,
        session_id=session_id,
    )
    answer_feedback = [b for b in action_blocks(answer_blocks) if b.get("block_id") == "cinipal_feedback"]
    assert len(answer_feedback) == 1
    assert {e["action_id"] for e in answer_feedback[0]["elements"]} == {"feedback_up", "feedback_down"}


def test_answer_question_update_carries_the_investigation_feedback_buttons(tmp_path):
    flow, client, store = make_flow(tmp_path)
    inv = make_investigation(store)
    flow.run_agent = lambda *args, **kwargs: {
        "ok": True,
        "result": {"answer": "The queue backlog caused the stale prices.", "evidence": []},
        "session_id": "agent-session-1",
    }

    flow.answer_question("C-FEEDBACK", "1700000000.000010", "1700000000.000020", "why?", "U-HUMAN", 0.0, inv["id"])

    assert client.updated, "the Looking message was not updated with the answer"
    blocks = client.updated[-1].get("blocks") or []
    feedback_blocks = [b for b in action_blocks(blocks) if b.get("block_id") == "cinipal_feedback"]
    assert len(feedback_blocks) == 1
    button = next(e for e in feedback_blocks[0]["elements"] if e["action_id"] == "feedback_up")
    assert json.loads(button["value"])["investigation_id"] == inv["id"]


def test_modal_view_requires_a_description_and_carries_investigation_identity():
    inv_id = "00000000-0000-4000-8000-00000000feed"
    view = modal_view(inv_id, "00000000-0000-4000-8000-00000000beef")
    assert view["callback_id"] == MODAL_CALLBACK
    assert json.loads(view["private_metadata"])["investigation_id"] == inv_id
    inputs = [block for block in view["blocks"] if block.get("type") == "input"]
    assert len(inputs) == 1
    assert inputs[0].get("optional") is not True
    assert inputs[0]["element"]["action_id"] == DESCRIPTION_ACTION


def test_slack_up_click_records_and_down_requires_modal_description(tmp_path):
    flow, client, store = make_flow(tmp_path)
    inv = make_investigation(store)
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], status="idle")

    flow.feedback.on_click(click_body(inv, sess["id"]), "up")
    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert len(rows) == 1
    assert rows[0]["direction"] == "up" and rows[0]["user_id"] == "U-HUMAN"
    assert rows[0]["source"] == "slack_button" and rows[0]["org_id"] == DEFAULT_ORG_ID
    assert any(ev["type"] == "feedback_recorded" for ev in flow.events.get("C-FEEDBACK"))

    flow.feedback.on_click(click_body(inv, sess["id"]), "down")
    assert len(feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])) == 1
    assert client.views and client.views[-1]["view"]["callback_id"] == MODAL_CALLBACK
    assert any(ev["type"] == "feedback_modal_opened" for ev in flow.events.get("C-FEEDBACK"))

    view = client.views[-1]["view"]
    acks = submit_view(flow, view, "   ")
    assert acks and acks[0]["response_action"] == "errors"
    assert DESCRIPTION_BLOCK in acks[0]["errors"]
    assert len(feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])) == 1

    acks = submit_view(flow, view, "The evidence pointed at the wrong service.")
    assert acks == [{}]
    assert wait_for(lambda: len(feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])) == 2)
    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert rows[-1]["direction"] == "down"
    assert rows[-1]["description"] == "The evidence pointed at the wrong service."
    assert rows[0]["superseded_by"] == rows[-1]["id"]


def test_modal_description_is_redacted_and_capped_before_storage(tmp_path):
    flow, _client, store = make_flow(tmp_path)
    inv = make_investigation(store)
    secret = "xoxb-1234-abcd"
    long_text = ("token " + secret + " " + "x" * 3000)

    flow.feedback.record("C-FEEDBACK", inv["id"], None, "U-HUMAN", "down", long_text, "test")

    row = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"])[-1]
    assert secret not in row["description"]
    assert "[redacted]" in row["description"]
    assert len(row["description"]) <= 2000


def test_feedback_on_finished_or_reset_investigation_still_records(tmp_path):
    flow, _client, store = make_flow(tmp_path)
    inv = make_investigation(store)
    inv = investigations.update_investigation(store, DEFAULT_ORG_ID, inv["id"], status="closed")
    flow.ended_channels["C-FEEDBACK"] = M.RESET_TEXT

    flow.feedback.on_click(click_body(inv), "up")

    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, investigation_id=inv["id"], include_superseded=False)
    assert len(rows) == 1 and rows[0]["direction"] == "up"


def test_ended_proposal_shows_closed_text_instead_of_buttons():
    fix = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {}, "reason": "stale cache"}
    _text, blocks = M.fix_proposal_message(fix, "prop-test", decision=f"*{M.ENDED_TEXT}*")
    assert not action_blocks(blocks)
    assert M.ENDED_TEXT in json.dumps(blocks)


def test_feedback_write_does_not_change_knowledge_memory_or_sessions(tmp_path):
    flow, _client, store = make_flow(tmp_path)
    inv = make_investigation(store)
    knowledge_versions_before = len(store.db.knowledge_versions)
    sessions_before = dict(store.db.sessions)

    flow.feedback.on_click(click_body(inv), "up")

    assert len(store.db.knowledge_versions) == knowledge_versions_before
    assert store.db.sessions == sessions_before
