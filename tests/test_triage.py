"""M05-04: triage verdicts, root-cause reuse, and Continue Investigation."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from app import messages as M
from app import triage
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore
from app.store import alerts as store_alerts
from app.store import events as store_events
from app.store import investigations as store_investigations
from app.store import ledger as store_ledger

ROOT = Path(__file__).resolve().parent.parent
CID = "C-ALERTS"
CHANNEL = "ops-alerts"
THREAD_TS = "1700000000.000100"
ALERT_TEXT = ":rotating_light: *Alert firing: StalePrices*\nLabels: service=orders-sync\nStarted at: 2026-12-25T16:00:00Z"


def triage_result(**overrides):
    result = {
        "outcome": "silence",
        "reason": "Telemetry shows active customer impact.",
        "evidence": ["metric-1"],
        "impact_reason": "Checkout uses the affected price cache.",
        "runbook_used": None,
        "verdict_basis": ["telemetry"],
        "verdict": "address_now",
        "impact": "Checkout prices can be stale for customers.",
        "fixes": [{
            "action": "rebuild_price_cache",
            "target": "price-cache",
            "reason": "The price cache is stale.",
        }],
        "matched_finding": None,
        "root_cause_key": "price-cache:rebuild_price_cache",
        "confidence": "medium",
        "summary": "The price cache is likely stale.",
    }
    result.update(overrides)
    return result


def deep_result(**overrides):
    result = {
        "root_cause": {
            "summary": "The price cache was not rebuilt.",
            "component": "price-cache",
            "trigger_component": "price-cache",
        },
        "evidence": [],
        "ruled_out": [],
        "seen_before": {"count": 0, "source": "none"},
        "fix": {"action": "none", "target": "price-cache", "reason": "A person decides."},
        "confidence": "medium",
        "scope": {"affected_components": ["price-cache"], "time_range": "unknown"},
        "impact": {"description": "Prices can be stale.", "evidence_refs": []},
        "anomalies": [],
        "timeline": [],
        "missing_or_contradictory": [],
        "root_cause_key": "price-cache:rebuild_price_cache",
    }
    result.update(overrides)
    return result


class FakeSlack:
    def __init__(self, alert_text=ALERT_TEXT):
        self.posted = []
        self.updated = []
        self.ephemeral_posts = []
        self.joined = []
        self.alert_text = alert_text
        self._post_count = 0

    def conversations_join(self, channel):
        self.joined.append(channel)
        return {"ok": True, "channel": {"id": channel}}

    def conversations_history(self, channel, limit=50):
        return {"messages": [{
            "user": "USTANDIN",
            "text": self.alert_text,
            "ts": THREAD_TS,
            "blocks": [{"type": "section", "block_id": "alert_text"}],
        }]}

    def conversations_info(self, channel):
        return {"channel": {"id": channel, "name": CHANNEL}}

    def users_info(self, user):
        return {"user": {"id": user, "is_bot": False, "profile": {"real_name": "User One"}}}

    def chat_postMessage(self, **kwargs):
        self._post_count += 1
        ts = f"1700000100.{self._post_count:06d}"
        row = {**kwargs, "ts": ts}
        self.posted.append(row)
        return {"ok": True, "ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True, "ts": kwargs.get("ts")}

    def chat_postEphemeral(self, **kwargs):
        self.ephemeral_posts.append(kwargs)
        return {"ok": True}


def make_flow(tmp_path, *, slack=None):
    store = MemoryStore(MemoryDatabase())
    slack = slack or FakeSlack()
    flow = Flow(
        slack,
        "UBOT",
        "BBOT",
        EventLog(str(tmp_path / "events.jsonl"), store=store),
        store=store,
        sleep=lambda _seconds: None,
    )
    flow.start = lambda fn, *args: fn(*args)
    flow.turn_calls = []

    def agent_turn(cid, turn, status_ts, input_obj, **kwargs):
        flow.turn_calls.append({"cid": cid, "turn": turn, "input": input_obj, "status_ts": status_ts})
        body = flow.deep_body if turn == "investigate" else flow.triage_body
        return {"ok": True, "result": dict(body), "turn_id": f"turn-{turn}-1"}

    flow.triage_body = triage_result()
    flow.deep_body = deep_result()
    flow.agent_turn = agent_turn
    return flow, slack, store


def run_triage(flow):
    flow.run_triage_incident(CID, CHANNEL)
    return flow.investigations[(CID, THREAD_TS)]


def test_triage_schema_accepts_a_valid_result_and_rejects_bad_verdicts():
    schema = json.loads((ROOT / "agent" / "schema-triage.json").read_text())
    jsonschema.validate(instance=triage_result(), schema=schema)
    jsonschema.validate(instance=triage_result(fixes=[], impact="Unknown impact."), schema=schema)
    for verdict in ("urgent", "", "address-later"):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(instance=triage_result(verdict=verdict), schema=schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=triage_result(verdict_basis=["frequency"]), schema=schema)
    assert schema["properties"]["verdict"]["enum"] == [
        "address_now", "address_soon", "alert_needs_update",
    ]
    for missing in ("verdict", "impact", "fixes", "matched_finding", "root_cause_key"):
        bad = triage_result()
        del bad[missing]
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(instance=bad, schema=schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=triage_result(root_cause_key=""), schema=schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=triage_result(impact={"description": "wrong type"}), schema=schema)


def test_investigate_schema_carries_the_shared_triage_fields_once():
    schema = json.loads((ROOT / "agent" / "schema-investigate.json").read_text())
    props = schema["properties"]
    assert props["verdict"]["enum"] == ["address_now", "address_soon", "alert_needs_update"]
    assert set(props["matched_finding"]["type"]) == {"string", "null"}
    assert props["root_cause_key"]["type"] == "string"
    for field in ("verdict", "matched_finding", "root_cause_key"):
        assert field not in schema["required"]


def test_root_cause_key_derivation_never_uses_only_an_action_or_component():
    result = {
        "root_cause": {"component": "Price Cache"},
        "fix": {"action": "rebuild_price_cache"},
    }
    assert triage.root_cause_key(result) == "price-cache:rebuild_price_cache"
    assert triage.root_cause_key({"fix": {"action": "rebuild_price_cache"}}) == ""
    assert triage.root_cause_key({"root_cause": {"component": "price-cache"}}) == ""
    assert triage.root_cause_key({
        "root_cause": {"component": "price-cache"},
        "fix": {"action": "none"},
    }) == ""


def test_reuse_decision_uses_stored_keys_not_the_model_claim():
    older = {"id": "inv-old", "root_cause_key": "price-cache:rebuild_price_cache", "created_at": "2026-01-01T00:00:00Z"}
    newer = {"id": "inv-new", "root_cause_key": "price-cache:rebuild_price_cache", "created_at": "2026-01-02T00:00:00Z"}
    other = {"id": "inv-other", "root_cause_key": "worker:restart_worker_pool", "created_at": "2026-01-03T00:00:00Z"}

    chosen = triage.find_reuse([older, other, newer], "price-cache:rebuild_price_cache", None)
    assert chosen is newer
    assert triage.find_reuse([older, newer], "Price-Cache:Rebuild_Price_Cache", newer["id"]) is newer
    assert triage.find_reuse([other], "price-cache:rebuild_price_cache", "inv-other") is None
    assert triage.find_reuse([older], "unknown", None) is None
    assert triage.find_reuse([older], "unknown", "inv-old") is None
    assert triage.find_reuse([older], "", "inv-old") is None
    assert triage.find_reuse([older], "price-cache:rebuild_price_cache", None, exclude_id=older["id"]) is None


def test_reuse_decision_accepts_an_exact_kb_entry_bridge():
    row = {
        "id": "inv-kb",
        "root_cause_key": "other:key",
        "kb_entry_id": "stale-prices",
        "created_at": "2026-01-01T00:00:00Z",
    }
    assert triage.find_reuse([row], "new:key", "stale-prices") is row
    assert triage.find_reuse([row], "new:key", "other-runbook") is None


def test_triage_message_has_verdict_impact_fixes_button_and_escape():
    result = triage_result(outcome="deeper", impact="Customer impact <!channel> xoxb-secret")
    text, blocks = M.triage_message(result, "inv-1")
    assert "*Verdict:* Address Now" in text
    assert "Customer impact &lt;!channel&gt; [redacted]" in text
    assert "xoxb-secret" not in str((text, blocks))
    assert "rebuild_price_cache" in text
    actions = [block for block in blocks if block.get("type") == "actions"]
    assert len(actions) == 1
    [button] = actions[0]["elements"]
    assert (button["action_id"], button["text"]["text"], button["value"]) == (
        "escalate_investigation", "Continue Investigation", "inv-1"
    )


def test_triage_message_reuse_line_and_reused_fix_list():
    reused = {
        "investigation_id": "inv-old",
        "label": "ops incident",
        "created_at": "2026-01-02T10:00:00Z",
        "link": "https://app.slack.com/archives/C-OLD/p1700000000000100",
        "fixes": [{"action": "restart_service", "target": "price-cache", "reason": "Earlier fix"}],
    }
    text, _blocks = M.triage_message(triage_result(), "inv-new", reused_finding=reused)
    assert "Same root cause as <https://app.slack.com/archives/C-OLD/p1700000000000100|ops incident> (2026-01-02)" in text
    assert "Earlier fix" in text
    assert "The price cache is stale" not in text


def test_watched_channels_route_to_triage_and_legacy_prefix_stays_deep(tmp_path):
    flow, _slack, store = make_flow(tmp_path)
    assert flow.uses_triage_for_channel(CHANNEL) is True
    assert flow.uses_triage_for_channel("inc-0001-staleprices") is False

    store_alerts.put_memory_filter(store, {
        "org_id": DEFAULT_ORG_ID,
        "slack_channel_pattern": "inc-*",
        "auto_investigate": True,
        "level": "investigate",
    })
    assert flow.uses_triage_for_channel("inc-0001-staleprices") is True
    store_alerts.put_memory_filter(store, {
        "org_id": DEFAULT_ORG_ID,
        "slack_channel_pattern": "ops-*",
        "auto_investigate": True,
        "level": "handle_pages",
    })
    assert flow.uses_triage_for_channel(CHANNEL) is False


def test_triage_input_lists_recommendable_actions_and_marks_the_ledger_alert(tmp_path):
    flow, _slack, _store = make_flow(tmp_path)
    inv_id = run_triage(flow)

    [call] = flow.turn_calls
    assert "rebuild_price_cache" in call["input"]["available_actions"]
    entries = store_ledger.list_ledger_entries(flow.store, DEFAULT_ORG_ID, inv_id, kind="message")
    assert entries[0]["payload"]["text"] == ALERT_TEXT
    assert entries[0]["payload"]["alert_message_ts"] == THREAD_TS


def test_alert_gets_exactly_one_threaded_verdict_and_no_investigate_turn(tmp_path):
    flow, slack, store = make_flow(tmp_path)
    inv_id = run_triage(flow)
    run_triage(flow)  # a duplicate intake/retry does not post a second verdict

    verdict_posts = [row for row in slack.posted if row.get("thread_ts") == THREAD_TS and "Verdict:" in row.get("text", "")]
    assert len(verdict_posts) == 1
    assert "Address Now" in verdict_posts[0]["text"]
    assert "Same root cause as" not in verdict_posts[0]["text"]
    assert [call["turn"] for call in flow.turn_calls] == ["triage"]
    assert flow.turn_calls[0]["input"]["alert_text"] == ALERT_TEXT
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["root_cause_key"] == "price-cache:rebuild_price_cache"
    posted = store_events.list_events(store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="triage_posted")
    assert len(posted) == 1
    assert not store_events.list_events(store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="agent_started")


def test_repeat_root_cause_reuses_the_earlier_finding_without_a_deep_turn(tmp_path):
    flow, slack, store = make_flow(tmp_path)
    old = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-OLD",
        thread_ts="1700000000.000001",
        name="old alert",
        root_cause_key="price-cache:rebuild_price_cache",
    )
    store_ledger.append_ledger_entry(store, DEFAULT_ORG_ID, old["id"], "analysis", {
        "turn": "investigate",
        "result": deep_result(fix={
            "action": "restart_service",
            "target": "price-cache",
            "reason": "The earlier incident used this fix.",
        }),
    })

    flow.triage_body = triage_result(matched_finding=old["id"])
    inv_id = run_triage(flow)

    assert [call["turn"] for call in flow.turn_calls] == ["triage"]
    assert flow.turn_calls[0]["input"]["earlier_findings"][0]["investigation_id"] == old["id"]
    verdict_posts = [row for row in slack.posted if row.get("thread_ts") == THREAD_TS and "Verdict:" in row.get("text", "")]
    assert len(verdict_posts) == 1
    text = verdict_posts[0]["text"]
    assert "Same root cause as" in text
    assert old["id"] in text or "old alert" in text
    assert "The earlier incident used this fix" in text
    assert not store_events.list_events(store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="agent_started")
    triaged = store_events.list_events(store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="triage_posted")
    assert triaged[0]["data"]["reused_investigation_id"] == old["id"]


def test_kb_only_earlier_finding_is_offered_to_triage(tmp_path):
    flow, _slack, store = make_flow(tmp_path)
    old = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-OLD",
        thread_ts="1700000000.000001",
        name="old kb finding",
    )
    store_ledger.append_ledger_entry(store, DEFAULT_ORG_ID, old["id"], "analysis", {
        "turn": "investigate",
        "result": {"seen_before": {"count": 2, "source": "runbooks/stale-prices.md"}},
    })

    findings = flow.earlier_findings()

    assert [finding["investigation_id"] for finding in findings] == [old["id"]]
    assert findings[0]["kb_entry_id"] == "stale-prices"
    assert findings[0]["root_cause_key"] == ""


def test_legacy_investigation_reuse_link_uses_its_root_cause_post(tmp_path):
    flow, _slack, store = make_flow(tmp_path)
    old = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-LEGACY",
        thread_ts="",
        name="legacy incident",
        root_cause_key="price-cache:rebuild_price_cache",
    )
    flow.events.add(
        "C-LEGACY",
        "root_cause_posted",
        {"message_ts": "1700000000.000200"},
        investigation_id=old["id"],
    )

    [finding] = flow.earlier_findings()

    assert finding["link"] == "https://app.slack.com/archives/C-LEGACY/p1700000000000200"


def test_no_reuse_line_when_no_earlier_key_matches(tmp_path):
    flow, slack, store = make_flow(tmp_path)
    store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-OLD",
        thread_ts="1700000000.000001",
        root_cause_key="worker:restart_worker_pool",
    )
    run_triage(flow)
    verdict_posts = [row for row in slack.posted if row.get("thread_ts") == THREAD_TS and "Verdict:" in row.get("text", "")]
    assert len(verdict_posts) == 1
    assert "Same root cause as" not in verdict_posts[0]["text"]


def test_continue_investigation_posts_one_full_report_in_the_same_thread(tmp_path):
    flow, slack, store = make_flow(tmp_path)
    inv_id = run_triage(flow)
    before = len(flow.turn_calls)

    def click(click_id):
        flow.on_triage_escalate_click({
            "type": "block_actions",
            "trigger_id": click_id,
            "channel": {"id": CID},
            "user": {"id": "U-HUMAN"},
            "actions": [{"action_id": M.TRIAGE_ESCALATE_ACTION, "value": inv_id}],
        })

    click("click-1")
    click("click-1")  # duplicate delivery
    click("click-2")  # double click with a new trigger id

    investigate_calls = [call for call in flow.turn_calls if call["turn"] == "investigate"]
    assert len(flow.turn_calls) == before + 1
    assert len(investigate_calls) == 1
    root_events = store_events.list_events(store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="root_cause_posted")
    assert len(root_events) == 1
    root_posts = [
        row for row in slack.posted
        if row.get("thread_ts") == THREAD_TS
        and any((block.get("block_id") or "").startswith("cinipal_root_cause") for block in row.get("blocks") or [])
    ]
    assert len(root_posts) == 1
    started = store_events.list_events(
        store, DEFAULT_ORG_ID, investigation_id=inv_id, event_type="triage_escalation_started"
    )
    assert len(started) == 1
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["root_cause_key"] == "price-cache:rebuild_price_cache"


def test_escalate_action_is_registered_in_main():
    source = (ROOT / "connector" / "app" / "main.py").read_text()
    assert "@app.action(TRIAGE_ESCALATE_ACTION)" in source
    assert "flow.on_triage_escalate_click" in source
