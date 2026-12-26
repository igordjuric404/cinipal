"""M10-14: the feedback view query and the Reinvestigate action."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app import messages as M
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.skills import SkillStore
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore
from app.store import events as store_events
from app.store import feedback as store_feedback
from app.store import instructions as store_instructions
from app.store import investigations as store_investigations
from app.store import sessions as store_sessions

CID = "C-DEMO"
CHANNEL = "inc-0001-staleprices"
ALERT_TEXT = ":rotating_light: *Alert firing: StalePrices*\nLabels: service=orders-sync\n"


def make_flow(store=None):
    store = store or MemoryStore(MemoryDatabase())
    client = MagicMock()
    count = {"posts": 0}

    def post_message(**_kwargs):
        count["posts"] += 1
        return {"ts": f"1700000000.{count['posts']:06d}"}

    client.chat_postMessage.side_effect = post_message
    client.conversations_history.return_value = {"messages": [{"user": "USTANDIN", "text": ALERT_TEXT, "ts": "1"}]}
    client.conversations_info.return_value = {"channel": {"name": CHANNEL}}
    client.users_info.return_value = {"user": {"id": "U1", "name": "u1", "profile": {"real_name": "User One"}}}
    flow = Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=store), store=store)
    flow.start = lambda fn, *args: fn(*args)
    flow.inputs = []

    def agent_turn(cid, turn, status_ts, input_obj, **kwargs):
        flow.inputs.append(input_obj)
        return {"ok": True, "result": {
            "root_cause": {"summary": "test cause", "component": "orders-api", "trigger_component": "orders-api"},
            "confidence": "low",
            "evidence": [],
            "ruled_out": [],
            "fix": {"action": "none", "target": "?", "reason": "test"},
            "seen_before": {"source": "none"},
        }}

    flow.agent_turn = agent_turn
    return flow, store, client


def first_run(flow) -> str:
    flow.run_incident(CID, CHANNEL)
    return flow.investigations[(CID, "")]


def click(flow, inv_id, click_id="T1", cid=CID):
    flow.reinvestigator.on_click({
        "type": "block_actions",
        "trigger_id": click_id,
        "channel": {"id": cid},
        "user": {"id": "U1"},
        "actions": [{"action_id": M.REINVESTIGATE_ACTION, "value": inv_id}],
    })


def investigations(store):
    return store_investigations.list_investigations(store, DEFAULT_ORG_ID, slack_channel_id=CID)


def ephemerals(client):
    return [call.kwargs["text"] for call in client.chat_postEphemeral.call_args_list]


def root_cause_posts(flow, cid=CID):
    return store_events.list_events(flow.store, DEFAULT_ORG_ID, incident_id=cid, event_type="root_cause_posted")


def record(store, inv_id, direction, user_id, description="", at=None):
    row = store_feedback.record_feedback(
        store, DEFAULT_ORG_ID, investigation_id=inv_id, direction=direction,
        user_id=user_id, description=description, source="slack_button",
    )
    if at:
        store.db.feedback[row["id"]]["created_at"] = at
    return row


def test_view_lists_all_investigations_newest_first_with_lineage():
    flow, store, _ = make_flow()
    parent = first_run(flow)
    click(flow, parent)
    child = flow.investigations[(CID, "")]
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    record(store, parent, "down", "U1", "wrong component", at=base)
    record(store, child, "up", "U2", at=base + timedelta(hours=1))

    rows = store_feedback.list_feedback_signals(store, DEFAULT_ORG_ID)

    assert [r["investigation_id"] for r in rows] == [child, parent]
    assert [r["parent_investigation_id"] for r in rows] == [parent, None]
    assert rows[1]["description"] == "wrong component"
    assert rows[1]["user_id"] == "U1"
    assert rows[1]["created_at"] == base.isoformat(timespec="milliseconds")
    assert {r["alert_name"] for r in rows} == {"StalePrices"}
    assert rows[0]["investigation_status"] == "open"


def test_view_filters_by_direction_and_date_range_and_drops_superseded_signals():
    flow, store, _ = make_flow()
    inv_id = first_run(flow)
    base = datetime(2026, 12, 1, tzinfo=timezone.utc)
    record(store, inv_id, "up", "U1")
    record(store, inv_id, "down", "U1", "changed my mind", at=base)
    record(store, inv_id, "up", "U2", at=base + timedelta(days=2))

    def users(**kwargs):
        return [(r["user_id"], r["direction"]) for r in
                store_feedback.list_feedback_signals(store, DEFAULT_ORG_ID, **kwargs)]

    assert users() == [("U2", "up"), ("U1", "down")]
    assert users(direction="down") == [("U1", "down")]
    assert users(direction="up") == [("U2", "up")]
    assert users(since=base + timedelta(days=1)) == [("U2", "up")]
    assert users(until=datetime(2026, 12, 1)) == [("U1", "down")]
    with pytest.raises(store_feedback.FeedbackValidationError):
        users(direction="sideways")


def test_reinvestigate_starts_one_new_investigation_and_double_click_is_ignored():
    flow, store, client = make_flow()
    parent = first_run(flow)
    record(store, parent, "down", "U1", "wrong")
    client.conversations_history.return_value = {"messages": []}

    click(flow, parent)
    click(flow, parent)

    assert len(investigations(store)) == 2
    child = flow.investigations[(CID, "")]
    row = store_investigations.get_investigation(store, DEFAULT_ORG_ID, child)
    assert row["parent_investigation_id"] == parent
    assert row["thread_ts"] is None
    assert [e["investigation_id"] for e in root_cause_posts(flow)] == [parent, child]
    assert flow.inputs[1]["alert_text"] == ALERT_TEXT
    assert store_sessions.get_latest_session(store, DEFAULT_ORG_ID, child)["status"] == "idle"
    assert store_feedback.get_investigation_lineage(store, DEFAULT_ORG_ID, child)["all_ids"] == [parent, child]
    assert [r["direction"] for r in store_feedback.list_feedback(store, DEFAULT_ORG_ID, parent)] == ["down"]
    assert not ephemerals(client)


def test_reinvestigate_reads_current_guidance_and_published_skills():
    flow, store, _ = make_flow()
    parent = first_run(flow)
    SkillStore(store).create(
        b"---\nname: stale-price-triage\ndescription: Use for StalePrices alerts.\n---\n\n1. Read the logs.\n"
    )
    store_instructions.save(store, DEFAULT_ORG_ID, "org_guidance", "Check the price import first.")

    click(flow, parent)

    first, second = flow.inputs
    assert "stale-price-triage" not in str(first["available_skills"])
    assert "stale-price-triage" in str(second["available_skills"])
    assert "Check the price import first." not in str(first["instruction_layers"])
    assert "Check the price import first." in str(second["instruction_layers"])


@pytest.mark.parametrize("end", ["judge_end", "judge_reset", "judge_end_then_restart"])
def test_reinvestigate_on_an_ended_incident_starts_nothing(end):
    flow, store, client = make_flow()
    parent = first_run(flow)
    flow.on_judge_end(CID, reset=end == "judge_reset")
    if end == "judge_end_then_restart":
        flow.ended_channels.clear()

    click(flow, parent)

    assert len(investigations(store)) == 1
    assert ephemerals(client) == ["This incident has ended."]


@pytest.mark.parametrize("status", ["running", "follow_up_running"])
def test_reinvestigate_is_refused_while_the_channel_has_a_run(status):
    flow, store, client = make_flow()
    parent = first_run(flow)
    store_sessions.create_session(store, DEFAULT_ORG_ID, parent, status=status, started_by="alert")

    click(flow, parent)

    assert len(investigations(store)) == 1
    assert "already running" in ephemerals(client)[0]


def test_click_during_a_reinvestigation_is_refused():
    flow, store, client = make_flow()
    parent = first_run(flow)
    fake_run = MagicMock(side_effect=lambda *a, **k: click(flow, parent, "T2"))
    flow.run_incident = fake_run

    click(flow, parent)

    fake_run.assert_called_once()
    assert fake_run.call_args.kwargs["rerun"]["alert_text"] == ALERT_TEXT
    assert "already running" in ephemerals(client)[0]


def test_reinvestigate_rejects_an_investigation_of_another_channel():
    flow, store, client = make_flow()
    parent = first_run(flow)

    click(flow, parent, cid="C-OTHER")

    assert len(investigations(store)) == 1
    assert "could not find the alert" in ephemerals(client)[0]


def test_reinvestigate_needs_a_mapped_person_when_access_control_is_on():
    flow, store, client = make_flow()
    parent = first_run(flow)
    flow.resolve_slack_actor = lambda user_id, **_: (
        {"name": "x"}, ActorResult(mapped=False, is_bot=False), ""
    )

    click(flow, parent)

    assert len(investigations(store)) == 1
    assert len(ephemerals(client)) == 1


def test_restart_keeps_the_reinvestigation_as_the_channel_investigation():
    flow, store, _ = make_flow()
    parent = first_run(flow)
    click(flow, parent)
    child = flow.investigations[(CID, "")]

    restarted, _, _ = make_flow(store)
    restarted.restore()

    assert restarted.investigations[(CID, "")] == child
