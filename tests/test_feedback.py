"""Unit tests for M10-13: thumbs feedback capture on investigations and chat answers."""

import json
import re
from unittest.mock import MagicMock

import pytest
from app import messages as M
from app.actor import ActorResult
from app.eventlog import EventLog
from app.feedback import (
    FEEDBACK_DESC_ACTION,
    FEEDBACK_DESC_BLOCK,
    FEEDBACK_DOWN_ACTION,
    FEEDBACK_MODAL_CALLBACK,
    FEEDBACK_UP_ACTION,
    feedback_modal_view,
)
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    FEEDBACK_DIRECTIONS,
    FEEDBACK_SOURCES,
    FeedbackValidationError,
    MemoryDatabase,
    MemoryStore,
    create_org,
    feedback,
    investigations,
    proposals,
    sessions,
)
from conftest import ROOT


def _make_flow(tmp_path, *, actor_client=None):
    db = MemoryDatabase()
    store = MemoryStore(db)
    client = MagicMock()
    client.users_info.side_effect = lambda user: {
        "user": {
            "id": user,
            "is_bot": user.startswith("B") or user == "USLACKBOT",
            "name": user.lower(),
            "profile": {"real_name": f"User {user}"},
        }
    }
    client.chat_postMessage.return_value = {"ts": "1700000000.000100"}
    client.chat_postEphemeral.return_value = {"ok": True}
    client.views_open.return_value = {"ok": True}
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    flow = Flow(
        client,
        "UBOT",
        "BBOT",
        events,
        store=store,
        org_id=DEFAULT_ORG_ID,
        actor_client=actor_client,
    )
    # Run background work synchronously in unit tests so assertions are deterministic.
    flow.start = lambda fn, *args: fn(*args)
    return flow, store, client


def _sample_root_cause_result():
    return {
        "root_cause": {
            "summary": "Nightly price import reset the price cache.",
            "component": "price-cache",
            "trigger_component": "price-import",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "log",
                "query": '{service_name="orders-sync"}',
                "excerpt": "price-cache: cache reset by price-import",
                "ts": "2026-11-29T14:01:41.512Z",
            }
        ],
        "confidence": "high",
    }


def test_migration_1013_defines_feedback_and_lineage_tables():
    path = ROOT / "db" / "migrations" / "1013_feedback.sql"
    assert path.is_file()
    sql = path.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS feedback" in sql
    assert "CREATE TABLE IF NOT EXISTS investigation_lineage" in sql
    assert re.search(r"direction\s+text\s+NOT\s+NULL\s+CHECK\s*\(\s*direction\s+IN\s*\('up',\s*'down'\)", sql)
    assert "('slack_button', 'slack_reaction', 'web', 'mcp')" in sql
    assert "superseded_by uuid REFERENCES feedback(id)" in sql
    assert "WHERE superseded_by IS NULL" in sql


def test_feedback_validation_rules():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")

    # Thumbs up needs no description.
    up = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="up",
        source="slack_button",
    )
    assert up["direction"] == "up"
    assert up["description"] is None
    assert up["source"] == "slack_button"
    assert up["org_id"] == DEFAULT_ORG_ID
    assert up["investigation_id"] == inv["id"]
    assert up["user_id"] == "U1"
    assert up["superseded_by"] is None

    # Thumbs down requires non-empty description.
    for bad_desc in (None, "", "   ", "\n\t"):
        with pytest.raises(FeedbackValidationError):
            feedback.record_feedback(
                store,
                DEFAULT_ORG_ID,
                inv["id"],
                user_id="U2",
                direction="down",
                source="slack_button",
                description=bad_desc,
            )

    # Invalid direction or source rejected.
    with pytest.raises(FeedbackValidationError):
        feedback.record_feedback(
            store, DEFAULT_ORG_ID, inv["id"], user_id="U2", direction="sideways", source="slack_button"
        )
    with pytest.raises(FeedbackValidationError):
        feedback.record_feedback(
            store, DEFAULT_ORG_ID, inv["id"], user_id="U2", direction="up", source="email"
        )
    with pytest.raises(FeedbackValidationError):
        feedback.record_feedback(
            store, DEFAULT_ORG_ID, inv["id"], user_id="  ", direction="up", source="web"
        )

    assert set(FEEDBACK_DIRECTIONS) == {"up", "down"}
    assert set(FEEDBACK_SOURCES) == {"slack_button", "slack_reaction", "web", "mcp"}


def test_idempotent_vote_and_replace_keeps_history():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"])

    first = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="up",
        source="slack_button",
        session_id=sess["id"],
    )
    # Repeating the exact same vote is idempotent (same row id, no duplicate history).
    repeat = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="up",
        source="slack_button",
        session_id=sess["id"],
    )
    assert repeat["id"] == first["id"]
    assert len(feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=True)) == 1

    # Changing vote to down replaces the current row and keeps the earlier row superseded.
    second = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="down",
        description="Missed the upstream timeout.",
        source="slack_button",
        session_id=sess["id"],
    )
    assert second["id"] != first["id"]
    assert second["direction"] == "down"
    assert second["description"] == "Missed the upstream timeout."
    assert second["superseded_by"] is None
    assert second["session_id"] == sess["id"]

    current = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=False)
    assert [r["id"] for r in current] == [second["id"]]

    history = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=True)
    assert len(history) == 2
    old_row = feedback.get_feedback(store, DEFAULT_ORG_ID, first["id"])
    assert old_row is not None
    assert old_row["superseded_by"] == second["id"]

    # Another user's vote is independent.
    other = feedback.record_feedback(
        store, DEFAULT_ORG_ID, inv["id"], user_id="U2", direction="up", source="web"
    )
    current_after = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=False)
    assert {r["id"] for r in current_after} == {second["id"], other["id"]}

    # Org isolation: a different org cannot see DEFAULT_ORG_ID feedback.
    other_org = create_org(store, "other-org")
    assert feedback.list_feedback(store, other_org["id"], inv["id"], include_history=True) == []


def test_reinvestigation_lineage_tracks_earlier_feedback():
    store = MemoryStore()
    inv1 = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    inv2 = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    inv3 = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="C1", parent_investigation_id=inv2["id"]
    )

    feedback.link_investigation_lineage(store, DEFAULT_ORG_ID, inv1["id"], inv2["id"])
    # Self-link is rejected.
    with pytest.raises(FeedbackValidationError):
        feedback.link_investigation_lineage(store, DEFAULT_ORG_ID, inv1["id"], inv1["id"])

    fb1 = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv1["id"],
        user_id="U1",
        direction="down",
        description="First run blamed the wrong service.",
        source="slack_button",
    )
    fb2 = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv2["id"],
        user_id="U1",
        direction="up",
        source="slack_button",
    )

    # Earlier feedback remains recorded directly against inv1.
    inv1_only = feedback.list_feedback(store, DEFAULT_ORG_ID, inv1["id"])
    assert [r["id"] for r in inv1_only] == [fb1["id"]]
    assert inv1_only[0]["investigation_id"] == inv1["id"]

    # Querying lineage from inv2 or inv3 returns inv1's feedback linked to the chain.
    lineage2 = feedback.get_investigation_lineage(store, DEFAULT_ORG_ID, inv2["id"])
    assert lineage2["ancestors"] == [inv1["id"]]
    assert lineage2["descendants"] == [inv3["id"]]
    assert lineage2["all_ids"] == [inv1["id"], inv2["id"], inv3["id"]]

    from_inv2 = feedback.list_feedback_for_lineage(store, DEFAULT_ORG_ID, inv2["id"])
    assert [r["id"] for r in from_inv2] == [fb1["id"], fb2["id"]]
    assert from_inv2[0]["investigation_id"] == inv1["id"]
    assert from_inv2[1]["investigation_id"] == inv2["id"]

    from_inv3 = feedback.list_feedback_for_lineage(store, DEFAULT_ORG_ID, inv3["id"])
    assert [r["id"] for r in from_inv3] == [fb1["id"], fb2["id"]]


def test_root_cause_and_chat_answer_messages_include_feedback_buttons():
    inv_id = "11111111-1111-4111-8111-111111111111"
    sess_id = "22222222-2222-4222-8222-222222222222"

    _, rc_blocks = M.root_cause_message(
        _sample_root_cause_result(), investigation_id=inv_id, session_id=sess_id
    )
    rc_fb = [b for b in rc_blocks if b.get("block_id") == M.FEEDBACK_BLOCK_ID]
    assert len(rc_fb) == 1
    assert rc_fb[0]["type"] == "actions"
    rc_actions = {el["action_id"]: el for el in rc_fb[0]["elements"]}
    assert set(rc_actions) == {FEEDBACK_UP_ACTION, FEEDBACK_DOWN_ACTION}
    assert M.parse_feedback_value(rc_actions[FEEDBACK_UP_ACTION]["value"]) == (inv_id, sess_id)
    assert M.parse_feedback_value(rc_actions[FEEDBACK_DOWN_ACTION]["value"]) == (inv_id, sess_id)

    _, ask_blocks = M.ask_answer_message(
        {"answer": "The cache was reset at 14:01 UTC.", "evidence": []},
        investigation_id=inv_id,
        session_id=sess_id,
    )
    ask_fb = [b for b in ask_blocks if b.get("block_id") == M.FEEDBACK_BLOCK_ID]
    assert len(ask_fb) == 1
    ask_actions = {el["action_id"]: el for el in ask_fb[0]["elements"]}
    assert set(ask_actions) == {FEEDBACK_UP_ACTION, FEEDBACK_DOWN_ACTION}
    assert M.parse_feedback_value(ask_actions[FEEDBACK_DOWN_ACTION]["value"]) == (inv_id, sess_id)


def test_feedback_modal_view_builder():
    inv_id = "11111111-1111-4111-8111-111111111111"
    sess_id = "22222222-2222-4222-8222-222222222222"
    view = feedback_modal_view(
        inv_id,
        session_id=sess_id,
        channel_id="C123",
        message_ts="1700000000.000200",
        initial_description="Prior note",
    )
    assert view["type"] == "modal"
    assert view["callback_id"] == FEEDBACK_MODAL_CALLBACK
    meta = json.loads(view["private_metadata"])
    assert meta == {
        "investigation_id": inv_id,
        "session_id": sess_id,
        "channel_id": "C123",
        "message_ts": "1700000000.000200",
    }
    inputs = [b for b in view["blocks"] if b.get("type") == "input"]
    assert len(inputs) == 1
    assert inputs[0]["block_id"] == FEEDBACK_DESC_BLOCK
    assert inputs[0]["optional"] is False
    assert inputs[0]["element"]["action_id"] == FEEDBACK_DESC_ACTION
    assert inputs[0]["element"]["initial_value"] == "Prior note"


def test_slack_feedback_flow_up_down_validation_and_replace(tmp_path):
    flow, store, client = _make_flow(tmp_path)
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"])
    val = M.feedback_value(inv["id"], sess["id"])

    # 1. Thumbs up records immediately.
    flow.feedback.on_click(
        {
            "channel": {"id": "C1"},
            "user": {"id": "U1"},
            "actions": [{"action_id": FEEDBACK_UP_ACTION, "value": val}],
            "container": {"channel_id": "C1", "message_ts": "1700.1"},
        },
        "up",
    )
    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"])
    assert len(rows) == 1
    assert rows[0]["direction"] == "up"
    assert rows[0]["user_id"] == "U1"
    assert rows[0]["source"] == "slack_button"
    assert rows[0]["session_id"] == sess["id"]

    # 2. Thumbs down opens feedback_modal.
    flow.feedback.on_click(
        {
            "channel": {"id": "C1"},
            "user": {"id": "U1"},
            "trigger_id": "trig-123",
            "actions": [{"action_id": FEEDBACK_DOWN_ACTION, "value": val}],
            "container": {"channel_id": "C1", "message_ts": "1700.1"},
        },
        "down",
    )
    assert client.views_open.call_count == 1
    opened_view = client.views_open.call_args.kwargs["view"]
    assert opened_view["callback_id"] == FEEDBACK_MODAL_CALLBACK

    # 3. Submitting feedback_modal with empty description returns modal error and writes nothing.
    ack_empty = MagicMock()
    flow.feedback.on_submit(
        ack_empty,
        {"user": {"id": "U1"}},
        {
            "private_metadata": opened_view["private_metadata"],
            "state": {"values": {FEEDBACK_DESC_BLOCK: {FEEDBACK_DESC_ACTION: {"value": "   "}}}},
        },
    )
    assert ack_empty.call_count == 1
    assert ack_empty.call_args.kwargs["response_action"] == "errors"
    assert FEEDBACK_DESC_BLOCK in ack_empty.call_args.kwargs["errors"]
    assert feedback.get_user_feedback(store, DEFAULT_ORG_ID, inv["id"], "U1")["direction"] == "up"

    # 4. Submitting feedback_modal with description supersedes the up vote and keeps history.
    ack_ok = MagicMock()
    flow.feedback.on_submit(
        ack_ok,
        {"user": {"id": "U1"}},
        {
            "private_metadata": opened_view["private_metadata"],
            "state": {
                "values": {
                    FEEDBACK_DESC_BLOCK: {
                        FEEDBACK_DESC_ACTION: {"value": "Root cause missed the retry storm."}
                    }
                }
            },
        },
    )
    ack_ok.assert_called_once_with()
    cur = feedback.get_user_feedback(store, DEFAULT_ORG_ID, inv["id"], "U1")
    assert cur is not None
    assert cur["direction"] == "down"
    assert cur["description"] == "Root cause missed the retry storm."
    hist = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=True)
    assert len(hist) == 2
    assert hist[0]["direction"] == "up"
    assert hist[0]["superseded_by"] == cur["id"]

    # 5. Bot clicks are ignored.
    flow.feedback.on_click(
        {
            "channel": {"id": "C1"},
            "user": {"id": "BBOT"},
            "actions": [{"action_id": FEEDBACK_UP_ACTION, "value": val}],
        },
        "up",
    )
    assert feedback.get_user_feedback(store, DEFAULT_ORG_ID, inv["id"], "BBOT") is None


def test_feedback_records_on_finished_and_reset_investigation_while_proposal_stays_closed(tmp_path):
    flow, store, client = _make_flow(tmp_path)
    inv = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="C9", status="closed"
    )
    prop_id = "prop-ended123"
    proposals.create_proposal(
        store,
        DEFAULT_ORG_ID,
        proposal_id=prop_id,
        investigation_id=inv["id"],
        slack_channel_id="C9",
        slack_ts="1700.9",
        action="rebuild_price_cache",
        target="orders-sync",
        params={},
        reason="stale cache",
    )

    # Judge incident resets/ends the channel: fix proposal stops working.
    flow.on_judge_end("C9", reset=True)
    flow.on_click(
        {
            "channel": {"id": "C9"},
            "user": {"id": "U1"},
            "actions": [{"action_id": "approve_fix", "value": prop_id}],
        },
        approve=True,
    )
    # The ended proposal click posts the existing RESET_TEXT notice.
    posted_texts = [call.kwargs.get("text", "") for call in client.chat_postMessage.call_args_list]
    assert any(M.RESET_TEXT in t for t in posted_texts)

    # Feedback on the finished and reset investigation STILL records.
    flow.feedback.on_click(
        {
            "channel": {"id": "C9"},
            "user": {"id": "U1"},
            "actions": [{"action_id": FEEDBACK_UP_ACTION, "value": M.feedback_value(inv["id"])}],
        },
        "up",
    )
    rows = feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"])
    assert len(rows) == 1
    assert rows[0]["direction"] == "up"
    assert rows[0]["investigation_id"] == inv["id"]


def test_feedback_does_not_mutate_memory_kb_or_agent_state(tmp_path):
    # Even when actor_client reports a non-approver human member, D15 allows any channel member to vote.
    actor_client = MagicMock()
    actor_client.resolve.return_value = ActorResult(
        mapped=False, is_bot=False, role=None, can_approve=False, reason="not_linked"
    )
    flow, store, _ = _make_flow(tmp_path, actor_client=actor_client)
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C5")

    drafts_before = dict(flow.runbooks.store.drafts)
    sessions_before = dict(flow.sessions)
    ledger_before = list(store.db.ledger_entries)
    hyps_before = dict(store.db.hypotheses)

    flow.feedback.on_click(
        {
            "channel": {"id": "C5"},
            "user": {"id": "U77"},
            "actions": [{"action_id": FEEDBACK_UP_ACTION, "value": M.feedback_value(inv["id"])}],
        },
        "up",
    )
    ack = MagicMock()
    flow.feedback.on_submit(
        ack,
        {"user": {"id": "U77"}},
        {
            "private_metadata": json.dumps({"investigation_id": inv["id"], "channel_id": "C5"}),
            "state": {
                "values": {
                    FEEDBACK_DESC_BLOCK: {
                        FEEDBACK_DESC_ACTION: {"value": "Evidence did not match the alert window."}
                    }
                }
            },
        },
    )
    ack.assert_called_once_with()

    assert len(feedback.list_feedback(store, DEFAULT_ORG_ID, inv["id"], include_history=True)) == 2
    assert flow.runbooks.store.drafts == drafts_before
    assert flow.sessions == sessions_before
    assert store.db.ledger_entries == ledger_before
    assert store.db.hypotheses == hyps_before


def test_feedback_comment_is_redacted_and_length_capped():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    token = "xoxb-synthetic-feedback-token"
    row = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="down",
        source="slack_button",
        description=f"Wrong cause. Leaked {token} in the answer. " + ("x" * 2500),
    )
    assert token not in (row["description"] or "")
    assert "[redacted]" in (row["description"] or "")
    assert len(row["description"] or "") <= feedback.FEEDBACK_COMMENT_MAX


def test_later_vote_records_previous_vote_in_feedback_events():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    first = feedback.record_feedback(
        store, DEFAULT_ORG_ID, inv["id"], user_id="U1", direction="up", source="slack_button"
    )
    second = feedback.record_feedback(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        user_id="U1",
        direction="down",
        description="Missed the retry storm.",
        source="slack_button",
    )
    events = feedback.list_feedback_events(store, DEFAULT_ORG_ID, inv["id"])
    assert len(events) == 2
    assert events[0]["vote"] == "up"
    assert events[0]["previous_vote"] is None
    assert events[1]["vote"] == "down"
    assert events[1]["previous_vote"] == "up"
    assert events[1]["previous_comment"] is None
    assert events[1]["feedback_id"] == second["id"]
    current = feedback.get_user_feedback(store, DEFAULT_ORG_ID, inv["id"], "U1")
    assert current is not None
    assert current["id"] == second["id"]
    assert first["id"] != second["id"]


def test_vote_does_not_change_investigation_status_or_run_a_fix(tmp_path):
    flow, store, client = _make_flow(tmp_path)
    inv = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="C7", status="open"
    )
    proposals_before = dict(store.db.proposals)
    flow.feedback.on_click(
        {
            "channel": {"id": "C7"},
            "user": {"id": "U1"},
            "actions": [{"action_id": FEEDBACK_UP_ACTION, "value": M.feedback_value(inv["id"])}],
        },
        "up",
    )
    after = investigations.get_investigation(store, DEFAULT_ORG_ID, inv["id"])
    assert after is not None
    assert after["status"] == "open"
    assert store.db.proposals == proposals_before
    client.chat_postMessage.assert_not_called()


def test_slack_modal_comment_is_redacted_before_storage(tmp_path):
    flow, store, _client = _make_flow(tmp_path)
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    token = "xoxb-synthetic-feedback-token"
    ack = MagicMock()
    flow.feedback.on_submit(
        ack,
        {"user": {"id": "U1"}},
        {
            "private_metadata": json.dumps({"investigation_id": inv["id"], "channel_id": "C1"}),
            "state": {
                "values": {
                    FEEDBACK_DESC_BLOCK: {
                        FEEDBACK_DESC_ACTION: {"value": f"The report leaked {token}."}
                    }
                }
            },
        },
    )
    ack.assert_called_once_with()
    row = feedback.get_user_feedback(store, DEFAULT_ORG_ID, inv["id"], "U1")
    assert row is not None
    assert row["direction"] == "down"
    assert token not in (row["description"] or "")
    assert "[redacted]" in (row["description"] or "")
