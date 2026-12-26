"""Unit tests for M15-03: incident posting controls (proactive switch, pinned summary, mentions always answered)."""

import time

import pytest
from findings_fakes import findings_turn, record_investigation_reads
from app import flow as flow_mod
from app import judge as judge_mod
from app import messages as M
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    MemoryDatabase,
    MemoryStore,
    channel_settings as store_channel_settings,
    events as store_events,
)
from conftest import ROOT


class FakeWebClient:
    """Fake Slack WebClient counting chat_postMessage, chat_update, pins_list, pins_add, pins_remove."""

    def __init__(self, channels: dict[str, str] | None = None, alert_text: str = "Alert: StalePrices firing"):
        self.channels = channels or {"CINC1": "inc-0001-staleprices", "CINC2": "inc-0002-orders"}
        self.alert_text = alert_text
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.joined: list[str] = []
        self.pins_list_calls: list[str] = []
        self.pins_add_calls: list[tuple[str, str]] = []
        self.pins_remove_calls: list[tuple[str, str]] = []
        self._pinned: dict[str, set[str]] = {}
        self._ts = 0

    def conversations_join(self, *, channel: str):
        self.joined.append(channel)
        return {"ok": True}

    def conversations_info(self, *, channel: str):
        return {"channel": {"id": channel, "name": self.channels.get(channel, "")}}

    def conversations_history(self, *, channel: str, limit: int = 50):
        return {
            "messages": [
                {"ts": "1699999.0001", "user": "U_ALERT", "text": self.alert_text},
            ]
        }

    def chat_postMessage(self, **kwargs):
        self._ts += 1
        ts = f"1700000.{self._ts:04d}"
        entry = {**kwargs, "ts": ts}
        self.posted.append(entry)
        return {"ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(dict(kwargs))
        return {"ok": True}

    def pins_list(self, *, channel: str):
        self.pins_list_calls.append(channel)
        items = [{"message": {"ts": ts}} for ts in sorted(self._pinned.get(channel, set()))]
        return {"ok": True, "items": items}

    def pins_add(self, *, channel: str, timestamp: str):
        self.pins_add_calls.append((channel, timestamp))
        self._pinned.setdefault(channel, set()).add(timestamp)
        return {"ok": True}

    def pins_remove(self, *, channel: str, timestamp: str):
        self.pins_remove_calls.append((channel, timestamp))
        self._pinned.setdefault(channel, set()).discard(timestamp)
        return {"ok": True}


def _make_flow(tmp_path, *, db=None, channels=None):
    db = db if db is not None else MemoryDatabase()
    store = MemoryStore(db)
    evlog = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    client = FakeWebClient(channels=channels)
    flow = Flow(client, "UBOT", "BBOT", evlog, store=store, org_id=DEFAULT_ORG_ID)
    return flow, client, store, db


def _fake_investigate_result(session_id: str = "sess-1"):
    return {
        "type": "cinipal_result",
        "ok": True,
        "session_id": session_id,
        "result": {
            "root_cause": {
                "summary": "Price cache is stale.",
                "component": "orders-sync",
                "trigger_component": "orders-sync",
            },
            "confidence": "high",
            "evidence": [],
            "ruled_out": [],
            "seen_before": {},
            "fix": {
                "action": "rebuild_price_cache",
                "target": "orders-sync",
                "params": {},
                "reason": "Rebuild clears stale prices.",
            },
        },
    }


def _run_incident_stubbed(monkeypatch, flow: Flow, cid: str, name: str, *, session_id: str = "sess-1"):
    def fake_run_turn(channel_id, turn, input_obj, on_line, container, timeout):
        if turn == "verify-findings":
            return findings_turn(flow, cid, input_obj)
        on_line({"type": "system", "subtype": "init", "session_id": session_id, "apiKeySource": ""}, container)
        on_line(
            {
                "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "cinipal-logs"}}]},
            },
            container,
        )
        result = _fake_investigate_result(session_id=session_id)
        result["result"] = record_investigation_reads(flow, cid, result["result"])
        return result

    monkeypatch.setattr(flow_mod, "run_turn", fake_run_turn)
    monkeypatch.setattr(flow_mod, "STATUS_MIN_GAP", 0.0)
    flow.run_incident(cid, name)


def _wait_until(pred, timeout: float = 3.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return
        time.sleep(0.02)
    assert pred()


def test_proactive_off_posts_only_summary_and_mention_replies(tmp_path, monkeypatch):
    """REQ-WF-047: with proactive posting off, an incident produces only the summary message
    (created once, then updated) and any mention replies."""
    flow, client, store, _ = _make_flow(tmp_path)
    flow.set_channel_setting("CINC1", "proactive_posting", False, user_id="U_ALICE")

    _run_incident_stubbed(monkeypatch, flow, "CINC1", "inc-0001-staleprices", session_id="sess-quiet")

    # Only ONE top-level message was posted: the summary message.
    top_level = [m for m in client.posted if not m.get("thread_ts")]
    assert len(top_level) == 1
    summary_ts = top_level[0]["ts"]
    block_ids = [b.get("block_id") for b in top_level[0]["blocks"]]
    assert "cinipal_status" in block_ids
    assert "cinipal_summary_controls" in block_ids

    # Progress and completion milestones updated that single summary message in place.
    summary_updates = [u for u in client.updated if u["ts"] == summary_ts]
    assert len(summary_updates) >= 2
    assert "Price cache is stale." in summary_updates[-1]["text"]

    # Skipped proactive milestones were logged as post_skipped.
    skipped = [e for e in flow.events.get("CINC1") if e["type"] == "post_skipped"]
    assert len(skipped) >= 3  # ack, root_cause, fix_proposal

    # A mention in this channel is still answered in its thread.
    def fake_ask_turn(channel_id, turn, input_obj, on_line, container, timeout):
        assert turn == "ask"
        assert input_obj["session_id"] == "sess-quiet"
        return {
            "type": "cinipal_result",
            "ok": True,
            "session_id": "sess-quiet",
            "result": {"answer": "The cache expired 10 minutes ago.", "evidence": []},
        }

    monkeypatch.setattr(flow_mod, "run_turn", fake_ask_turn)
    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0001", "user": "U_BOB", "text": "<@UBOT> why is it stale?"},
        "slack",
    )
    _wait_until(lambda: any(e["type"] == "ask_answered" for e in flow.events.get("CINC1")))

    # Still only one top-level message (the summary); mention reply went to the thread.
    assert len([m for m in client.posted if not m.get("thread_ts")]) == 1
    thread_replies = [m for m in client.posted if m.get("thread_ts") == "1700001.0001"]
    assert len(thread_replies) == 1
    reply_updates = [u for u in client.updated if u["ts"] == thread_replies[0]["ts"]]
    assert any("The cache expired 10 minutes ago." in u["text"] for u in reply_updates)


def test_proactive_on_posts_all_milestones(tmp_path, monkeypatch):
    """Default proactive_posting=True preserves ack, summary, root cause, and fix proposal posts."""
    flow, client, _, _ = _make_flow(tmp_path)
    _run_incident_stubbed(monkeypatch, flow, "CINC1", "inc-0001-staleprices")

    top_level = [m for m in client.posted if not m.get("thread_ts")]
    assert len(top_level) == 5  # ack, summary, root_cause, fix_proposal, issue proposal
    assert not [e for e in flow.events.get("CINC1") if e["type"] == "post_skipped"]


@pytest.mark.parametrize("proactive", [True, False])
def test_mention_without_session_always_gets_no_session_reply(tmp_path, proactive):
    """REQ-WF-046: a mention in an inc- channel without a session gets the 'no session' reply
    with proactive_posting on or off."""
    flow, client, _, _ = _make_flow(tmp_path)
    flow.set_channel_setting("CINC1", "proactive_posting", proactive, user_id="U_ALICE")

    flow.on_mention(
        {"channel": "CINC1", "ts": "1700002.0001", "user": "U_BOB", "text": "<@UBOT> what happened?"},
        "slack",
    )
    _wait_until(lambda: any(e["type"] == "ask_failed" for e in flow.events.get("CINC1")))

    replies = [m for m in client.posted if m.get("thread_ts") == "1700002.0001"]
    assert len(replies) == 1
    updates = [u for u in client.updated if u["ts"] == replies[0]["ts"]]
    assert any("no investigation in this channel" in u["text"] for u in updates)


def test_single_summary_message_updated_in_place_across_milestones(tmp_path, monkeypatch):
    """REQ-WF-048: exactly one summary message exists per incident; later milestones use chat_update on it."""
    flow, client, _, _ = _make_flow(tmp_path)
    flow.set_channel_setting("CINC1", "proactive_posting", False, user_id="U_ALICE")

    ts1 = flow.ensure_summary("CINC1", "Starting the investigation...")
    ts2 = flow.ensure_summary("CINC1", "Reading logs...")
    flow.update_summary("CINC1", ts1, "Investigation done.")

    assert ts1 == ts2
    assert len(client.posted) == 1
    assert len(client.updated) == 2
    assert all(u["ts"] == ts1 for u in client.updated)


def test_pin_summary_pins_once_checks_pins_list_and_unpins_when_turned_off(tmp_path, monkeypatch):
    """REQ-WF-048: with pin_summary on, summary is pinned once; a second run does not pin again
    (pins_list check); turning it off unpins it."""
    flow, client, _, _ = _make_flow(tmp_path)
    flow.set_channel_setting("CINC1", "pin_summary", True, user_id="U_ALICE")

    _run_incident_stubbed(monkeypatch, flow, "CINC1", "inc-0001-staleprices")
    summary_ts = flow.summary_ts["CINC1"]
    assert len(client.pins_list_calls) >= 1
    assert client.pins_add_calls == [("CINC1", summary_ts)]
    assert client.pins_remove_calls == []

    # A second run in the same channel checks pins_list and does NOT call pins_add again.
    _run_incident_stubbed(monkeypatch, flow, "CINC1", "inc-0001-staleprices")
    assert len(client.pins_list_calls) >= 2
    assert client.pins_add_calls == [("CINC1", summary_ts)]

    # Turning pin_summary off via button click unpins it.
    flow.on_setting_click(
        {
            "channel": {"id": "CINC1"},
            "container": {"message_ts": summary_ts, "channel_id": "CINC1"},
            "user": {"id": "U_BOB"},
            "actions": [{"action_id": M.SETTING_PIN_ACTION, "value": "off"}],
        },
        "pin_summary",
    )
    assert flow.is_pin_summary("CINC1") is False
    assert client.pins_remove_calls == [("CINC1", summary_ts)]

    # Turning it back on pins it again.
    flow.on_setting_click(
        {
            "channel": {"id": "CINC1"},
            "container": {"message_ts": summary_ts, "channel_id": "CINC1"},
            "user": {"id": "U_CAROL"},
            "actions": [{"action_id": M.SETTING_PIN_ACTION, "value": "on"}],
        },
        "pin_summary",
    )
    assert flow.is_pin_summary("CINC1") is True
    assert client.pins_add_calls == [("CINC1", summary_ts), ("CINC1", summary_ts)]


def test_settings_are_per_channel_survive_restart_and_log_user_id(tmp_path):
    """Both settings are per channel, survive connector restart, and log each change with user_id."""
    db = MemoryDatabase()
    flow1, client1, store1, _ = _make_flow(tmp_path, db=db)

    ts1 = flow1.ensure_summary("CINC1", "Incident 1")
    flow1.ensure_summary("CINC2", "Incident 2")

    # Toggle both settings on CINC1 only; CINC2 stays at defaults.
    flow1.on_setting_click(
        {
            "channel": {"id": "CINC1"},
            "container": {"message_ts": ts1, "channel_id": "CINC1"},
            "user": {"id": "U_ALICE"},
            "actions": [{"action_id": M.SETTING_PROACTIVE_ACTION, "value": "off"}],
        },
        "proactive_posting",
    )
    flow1.on_setting_click(
        {
            "channel": {"id": "CINC1"},
            "container": {"message_ts": ts1, "channel_id": "CINC1"},
            "user": {"id": "U_BOB"},
            "actions": [{"action_id": M.SETTING_PIN_ACTION, "value": "on"}],
        },
        "pin_summary",
    )

    assert flow1.is_proactive_posting("CINC1") is False
    assert flow1.is_pin_summary("CINC1") is True
    assert flow1.is_proactive_posting("CINC2") is True
    assert flow1.is_pin_summary("CINC2") is False

    # Each setting change was written as a channel_setting event with the user id.
    setting_events = [e for e in flow1.events.get("CINC1") if e["type"] == "channel_setting"]
    assert len(setting_events) == 2
    assert setting_events[0]["data"]["setting"] == "proactive_posting"
    assert setting_events[0]["data"]["value"] is False
    assert setting_events[0]["data"]["user_id"] == "U_ALICE"
    assert setting_events[1]["data"]["setting"] == "pin_summary"
    assert setting_events[1]["data"]["value"] is True
    assert setting_events[1]["data"]["user_id"] == "U_BOB"

    # Simulate connector restart with a fresh Flow on the same database.
    flow2, _, _, _ = _make_flow(tmp_path, db=db)
    assert flow2.is_proactive_posting("CINC1") is False
    assert flow2.is_pin_summary("CINC1") is True
    assert flow2.is_proactive_posting("CINC2") is True
    assert flow2.is_pin_summary("CINC2") is False
    assert flow2.summary_ts.get("CINC1") == ts1

    # Also verify event-only restore fallback when no channel_settings table row exists.
    db_ev = MemoryDatabase()
    store_ev = MemoryStore(db_ev)
    store_events.append_event(
        store_ev,
        DEFAULT_ORG_ID,
        incident_id="CINC9",
        type_="channel_setting",
        data={"setting": "proactive_posting", "value": False, "proactive_posting": False, "pin_summary": True, "user_id": "U_ZOE"},
    )
    flow3, _, _, _ = _make_flow(tmp_path, db=db_ev)
    assert flow3.is_proactive_posting("CINC9") is False
    assert flow3.is_pin_summary("CINC9") is True


def test_settings_buttons_redacted_by_redact_all():
    """Settings buttons and summary text pass through messages.redact_all cleanly."""
    secret = "xoxb-1234567890-secret-token-value"
    msg = M.summary_message(f"Checking {secret}", proactive_posting=False, pin_summary=True)
    text, blocks = M.redact_all(msg)
    assert secret not in text
    assert "[redacted]" in text
    controls = next(b for b in blocks if b.get("block_id") == "cinipal_summary_controls")
    action_ids = [el["action_id"] for el in controls["elements"]]
    labels = [el["text"]["text"] for el in controls["elements"]]
    assert action_ids == [M.SETTING_PROACTIVE_ACTION, M.SETTING_PIN_ACTION, M.STOP_INVESTIGATION_ACTION]
    assert labels == ["Proactive posting: off", "Pin summary: on", "Stop"]


def test_judge_hub_pin_is_unaffected(tmp_path):
    """The judge hub pin in #incidents uses its own code path and is unaffected by channel_settings."""
    client = FakeWebClient(channels={"CHUB": "incidents"})
    client.conversations_history = lambda *, channel, limit=200: {"messages": []}
    store = MemoryStore()
    evlog = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    # Even if channel_settings has pin_summary=False for CHUB, judge still pins its own start message.
    store_channel_settings.upsert_channel_settings(
        store, DEFAULT_ORG_ID, "CHUB", proactive_posting=False, pin_summary=False, updated_by="U_ALICE"
    )
    judge = judge_mod.JudgeButton(
        client, "UBOT", "BBOT", evlog, state_path=str(tmp_path / "judge-state.json")
    )
    judge.hub = "CHUB"
    judge.ensure_start_message()

    assert len(client.pins_add_calls) == 1
    assert client.pins_add_calls[0][0] == "CHUB"
    assert judge.start_ts == client.pins_add_calls[0][1]


def test_migration_and_main_action_handlers():
    """Verify migration 1503_channel_settings.sql and main.py action handlers exist."""
    mig = (ROOT / "db" / "migrations" / "1503_channel_settings.sql").read_text(encoding="utf-8")
    assert "channel_settings" in mig
    assert "org_id uuid NOT NULL" in mig
    assert "proactive_posting boolean NOT NULL DEFAULT true" in mig
    assert "pin_summary boolean NOT NULL DEFAULT false" in mig

    main_src = (ROOT / "connector" / "app" / "main.py").read_text(encoding="utf-8")
    assert '@app.action("setting_proactive")' in main_src
    assert '@app.action("setting_pin")' in main_src
