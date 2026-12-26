"""Unit tests for M12-03 usage ledger, live token capture, jq filter, and run usage endpoint."""

import json
import os
import shutil
import subprocess
from unittest.mock import MagicMock, patch

import pytest
from app import flow as flow_mod
from app import main as main_mod
from app import metering
from app.eventlog import EventLog
from app.store import DEFAULT_ORG_ID, MemoryStore, create_org, investigations, migrate
from conftest import ROOT
from fastapi.testclient import TestClient

FIXTURES = ROOT / "tests" / "fixtures"
AGENT_SCRIPT = ROOT / "agent" / "bin" / "cinipal-agent"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_parse_reported_claude_result_fixture():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C100", thread_ts="")
    sample = _load_fixture("claude_result_reported.json")

    row = metering.record_result_usage(
        store,
        DEFAULT_ORG_ID,
        sample,
        turn="investigate",
        investigation_id=inv["id"],
        incident_id="C100",
    )

    assert row["org_id"] == DEFAULT_ORG_ID
    assert row["investigation_id"] == inv["id"]
    assert row["turn"] == "investigate"
    assert row["billable_action"] == "investigation"
    assert row["status"] == "ok"
    assert row["input_tokens"] == 3200
    assert row["output_tokens"] == 840
    assert row["cache_read_tokens"] == 12500
    assert row["cache_write_tokens"] == 1900
    assert row["num_turns"] == 5
    assert row["duration_ms"] == 18450
    assert row["model"] == "claude-sonnet-4-6"
    assert row["cost_usd"] == pytest.approx(0.0425)
    assert row["cost_basis"] == "reported"


def test_parse_subscription_claude_result_fixture_missing_cost_is_null():
    store = MemoryStore()
    sample = _load_fixture("claude_result_subscription.json")
    assert "total_cost_usd" not in sample

    row = metering.record_result_usage(
        store,
        DEFAULT_ORG_ID,
        sample,
        turn="ask",
        incident_id="C200",
    )

    assert row["billable_action"] == "chat"
    assert row["status"] == "ok"
    assert row["input_tokens"] == 2100
    assert row["output_tokens"] == 410
    assert row["cache_read_tokens"] == 6400
    assert row["cache_write_tokens"] == 500
    assert row["num_turns"] == 4
    assert row["duration_ms"] == 12300
    assert row["cost_usd"] is None
    assert row["cost_basis"] == "subscription"


def test_subscription_zero_cost_is_unavailable_not_zero():
    store = MemoryStore()
    cinipal_res = {
        "type": "cinipal_result",
        "ok": True,
        "turn": "investigate",
        "auth": "subscription",
        "usage": {"input_tokens": 1000, "output_tokens": 250},
        "total_cost_usd": 0.0,
        "num_turns": 3,
        "duration_ms": 5000,
        "model": "claude-sonnet-4-6",
        "result": {},
    }
    row = metering.record_result_usage(store, DEFAULT_ORG_ID, cinipal_res, turn="investigate", incident_id="C201")
    assert row["cost_usd"] is None
    assert row["cost_basis"] == "subscription"

    summary = metering.get_run_usage(store, DEFAULT_ORG_ID, incident_id="C201")
    assert summary["cost_usd"] is None
    assert summary["cost_available"] is False
    assert summary["cost_display"] == "unavailable"
    assert summary["total_tokens"] == 1250
    assert summary["num_turns"] == 3


def test_all_five_billable_actions_recorded_and_unknown_turn_rejected():
    store = MemoryStore()
    turns = [
        ("ask", "chat"),
        ("runbook", "task"),
        ("investigate", "investigation"),
        ("verify", "incident"),
        ("triage", "triage"),
    ]
    for turn, expected_action in turns:
        row = metering.create_usage_event(store, DEFAULT_ORG_ID, turn=turn, incident_id="C300", status="ok")
        assert row["billable_action"] == expected_action

    summary = metering.get_run_usage(store, DEFAULT_ORG_ID, incident_id="C300")
    assert summary["billable_actions"] == {
        "chat": 1,
        "task": 1,
        "investigation": 1,
        "incident": 1,
        "triage": 1,
    }

    with pytest.raises(ValueError, match="unknown turn"):
        metering.billable_action_for_turn("not-a-turn")


def test_live_updates_while_running_and_final_totals_replace_running():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C400", thread_ts="")
    meter = metering.TurnMeter(
        store, DEFAULT_ORG_ID, "investigate", investigation_id=inv["id"], incident_id="C400"
    )
    started = meter.start()
    assert started["status"] == "running"
    assert started["input_tokens"] == 0

    meter.on_line({"type": "system", "subtype": "init", "model": "claude-sonnet-4-6"})
    meter.on_line({
        "type": "assistant",
        "message": {
            "id": "msg_1",
            "model": "claude-sonnet-4-6",
            "usage": {"input_tokens": 500, "output_tokens": 100, "cache_read_input_tokens": 200},
        },
    })
    # Duplicate message id replaces rather than double-counting.
    meter.on_line({
        "type": "assistant",
        "message": {
            "id": "msg_1",
            "model": "claude-sonnet-4-6",
            "usage": {"input_tokens": 500, "output_tokens": 180, "cache_read_input_tokens": 200},
        },
    })
    meter.on_line({
        "type": "assistant",
        "message": {
            "id": "msg_2",
            "model": "claude-sonnet-4-6",
            "usage": {"input_tokens": 700, "output_tokens": 220, "cache_creation_input_tokens": 300},
        },
    })

    # While still running, live totals are already visible.
    live = metering.get_run_usage(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert live["status"] == "running"
    assert live["input_tokens"] == 1200
    assert live["output_tokens"] == 400
    assert live["cache_read_tokens"] == 200
    assert live["cache_write_tokens"] == 300
    assert live["total_tokens"] == 2100
    assert live["num_turns"] == 2
    assert live["cost_usd"] is None
    assert live["cost_available"] is False

    # Final authoritative result replaces running totals.
    final = meter.finish({
        "type": "cinipal_result",
        "ok": True,
        "turn": "investigate",
        "usage": {
            "input_tokens": 1500,
            "output_tokens": 500,
            "cache_read_input_tokens": 250,
            "cache_creation_input_tokens": 350,
        },
        "total_cost_usd": 0.0312,
        "num_turns": 3,
        "duration_ms": 9100,
        "model": "claude-sonnet-4-6",
        "result": {},
    })
    assert final["status"] == "ok"
    assert final["input_tokens"] == 1500
    assert final["output_tokens"] == 500
    assert final["num_turns"] == 3
    assert final["duration_ms"] == 9100
    assert final["cost_usd"] == pytest.approx(0.0312)
    assert final["cost_basis"] == "reported"

    done = metering.get_run_usage(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert done["status"] == "ok"
    assert done["cost_available"] is True
    assert done["cost_usd"] == pytest.approx(0.0312)
    assert done["cost_display"] == "$0.0312"


def test_flow_timeout_and_failure_write_usage_rows_with_seen_tokens(tmp_path):
    store = MemoryStore()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    flow = flow_mod.Flow(
        MagicMock(), "U_BOT", "B_BOT", events, store=store, org_id=DEFAULT_ORG_ID, sleep=lambda _: None
    )
    inv_id = flow.ensure_investigation("C500", "")

    def fake_timeout(cid, turn, input_obj, on_line, name, timeout):
        on_line({"type": "system", "subtype": "init", "model": "claude-sonnet-4-6"})
        on_line({
            "type": "assistant",
            "message": {
                "id": "msg_t1",
                "usage": {"input_tokens": 900, "output_tokens": 120},
            },
        })
        return {
            "type": "cinipal_result",
            "ok": False,
            "timed_out": True,
            "error": f"the agent turn took longer than {timeout} seconds",
        }

    with patch.object(flow_mod, "run_turn", side_effect=fake_timeout):
        res = flow.run_agent("C500", "investigate", lambda: {"incident_id": "C500"}, lambda obj, n: None,
                             investigation_id=inv_id)
    assert res["ok"] is False

    # M01-03: model_turn retries a timeout once, so both attempts write a timeout usage row.
    rows = metering.list_usage_events(store, DEFAULT_ORG_ID, investigation_id=inv_id)
    assert len(rows) == 2
    assert all(r["status"] == "timeout" for r in rows)
    assert rows[0]["billable_action"] == "investigation"
    assert rows[0]["input_tokens"] == 900
    assert rows[0]["output_tokens"] == 120
    assert rows[0]["num_turns"] == 1
    assert rows[0]["cost_usd"] is None
    assert rows[0]["cost_basis"] == "subscription"

    def fake_fail(cid, turn, input_obj, on_line, name, timeout):
        on_line({
            "type": "assistant",
            "message": {"id": "msg_f1", "usage": {"input_tokens": 400, "output_tokens": 50}},
        })
        return {"type": "cinipal_result", "ok": False, "error": "claude gave no structured_output"}

    with patch.object(flow_mod, "run_turn", side_effect=fake_fail):
        res2 = flow.run_agent("C500", "verify", lambda: {"incident_id": "C500"}, lambda obj, n: None,
                              investigation_id=inv_id)
    assert res2["ok"] is False

    rows2 = metering.list_usage_events(store, DEFAULT_ORG_ID, investigation_id=inv_id)
    assert len(rows2) == 3
    assert rows2[-1]["status"] == "failed"
    assert rows2[-1]["billable_action"] == "incident"
    assert rows2[-1]["input_tokens"] == 400
    assert rows2[-1]["output_tokens"] == 50


def test_org_isolation_on_usage_events():
    store = MemoryStore()
    org_b = create_org(store, "other-org")["org_id"]
    metering.create_usage_event(store, DEFAULT_ORG_ID, turn="investigate", incident_id="C600", input_tokens=100)
    metering.create_usage_event(store, org_b, turn="investigate", incident_id="C600", input_tokens=999)

    summary_a = metering.get_run_usage(store, DEFAULT_ORG_ID, incident_id="C600")
    summary_b = metering.get_run_usage(store, org_b, incident_id="C600")
    assert summary_a["input_tokens"] == 100
    assert summary_b["input_tokens"] == 999


def test_connector_run_usage_endpoint(tmp_path, monkeypatch):
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C700", thread_ts="")
    metering.record_result_usage(
        store,
        DEFAULT_ORG_ID,
        _load_fixture("claude_result_reported.json"),
        turn="investigate",
        investigation_id=inv["id"],
        incident_id="C700",
    )

    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test-token")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))
    monkeypatch.setenv("CINIPAL_CONNECTOR_SERVICE_KEY", "test-service-key")
    with patch.object(main_mod, "App") as mock_app, patch.object(main_mod, "SocketModeHandler"):
        mock_app.return_value.client = MagicMock()
        _handler, api, _judge = main_mod.build({"user_id": "U_BOT", "bot_id": "B_BOT"}, store=store)

    client = TestClient(api)
    assert client.get(f"/runs/{inv['id']}/usage").status_code == 401
    client.headers["Authorization"] = "Bearer test-service-key"
    resp = client.get(f"/runs/{inv['id']}/usage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["investigation_id"] == inv["id"]
    assert body["input_tokens"] == 3200
    assert body["output_tokens"] == 840
    assert body["cache_read_tokens"] == 12500
    assert body["cache_write_tokens"] == 1900
    assert body["num_turns"] == 5
    assert body["duration_ms"] == 18450
    assert body["cost_usd"] == pytest.approx(0.0425)
    assert body["cost_available"] is True
    assert body["cost_basis"] == "reported"

    by_channel = client.get("/runs/C700/usage")
    assert by_channel.status_code == 200
    assert by_channel.json()["total_tokens"] == body["total_tokens"]

    missing = client.get("/runs/00000000-0000-4000-8000-999999999999/usage")
    assert missing.status_code == 404


def test_cinipal_agent_jq_output_emits_usage_and_keeps_result_unchanged(tmp_path):
    assert shutil.which("jq") is not None, "jq must be installed in the unit test image"

    # Build a temporary APP directory so we can run cinipal-agent in replay mode with no sleeps.
    app_dir = tmp_path / "app"
    fixtures_dir = app_dir / "fixtures"
    fixtures_dir.mkdir(parents=True)

    init_line = json.dumps({
        "type": "system",
        "subtype": "init",
        "session_id": "aaaa1111-2222-4333-8444-555555555555",
        "apiKeySource": "none",
        "model": "claude-sonnet-4-6",
    })

    script_text = AGENT_SCRIPT.read_text(encoding="utf-8")
    patched_script = (
        script_text
        .replace("APP=/opt/cinipal", f"APP={app_dir}")
        .replace("sleep 0.5", ":")
    )
    runner = tmp_path / "cinipal-agent"
    runner.write_text(patched_script, encoding="utf-8")
    runner.chmod(0o755)

    # Case 1: reported total_cost_usd present
    reported = _load_fixture("claude_result_reported.json")
    (fixtures_dir / "replay-investigate.jsonl").write_text(
        init_line + "\n" + json.dumps(reported) + "\n", encoding="utf-8"
    )
    env = {**os.environ, "AGENT_MODE": "replay"}
    proc = subprocess.run(
        [str(runner), "investigate"],
        input='{"incident_id":"C1"}\n',
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    final = lines[-1]
    assert final["type"] == "cinipal_result"
    assert final["ok"] is True
    assert final["turn"] == "investigate"
    assert final["result"] == reported["structured_output"]
    assert final["usage"] == {
        "input_tokens": 3200,
        "output_tokens": 840,
        "cache_read_input_tokens": 12500,
        "cache_creation_input_tokens": 1900,
    }
    assert final["total_cost_usd"] == pytest.approx(0.0425)
    assert final["duration_ms"] == 18450
    assert final["num_turns"] == 5
    assert final["model"] == "claude-sonnet-4-6"

    # Case 2: subscription result without total_cost_usd omits total_cost_usd
    sub = _load_fixture("claude_result_subscription.json")
    (fixtures_dir / "replay-ask.jsonl").write_text(
        init_line + "\n" + json.dumps(sub) + "\n", encoding="utf-8"
    )
    proc2 = subprocess.run(
        [str(runner), "ask"],
        input='{"incident_id":"C1","question":"why?"}\n',
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    final2 = [json.loads(line) for line in proc2.stdout.strip().splitlines() if line.strip()][-1]
    assert final2["type"] == "cinipal_result"
    assert final2["ok"] is True
    assert final2["result"] == sub["structured_output"]
    assert "total_cost_usd" not in final2
    assert final2["usage"]["input_tokens"] == 2100
    assert final2["usage"]["output_tokens"] == 410
    assert final2["num_turns"] == 4
    assert final2["duration_ms"] == 12300
    assert final2["model"] == "claude-sonnet-4-6"

    # Case 3: locked replay-investigate.jsonl stays compatible and keeps result unchanged
    locked_replay = (ROOT / "agent" / "fixtures" / "replay-investigate.jsonl").read_text(encoding="utf-8")
    (fixtures_dir / "replay-investigate.jsonl").write_text(locked_replay, encoding="utf-8")
    proc3 = subprocess.run(
        [str(runner), "investigate"],
        input='{"incident_id":"C1"}\n',
        text=True,
        capture_output=True,
        env=env,
        check=True,
    )
    final3 = [json.loads(line) for line in proc3.stdout.strip().splitlines() if line.strip()][-1]
    expected_structured = json.loads(locked_replay.strip().splitlines()[-1])["structured_output"]
    assert final3["ok"] is True
    assert final3["result"] == expected_structured
    assert final3["model"] == "claude-sonnet-4-6"


def test_migration_1203_usage_events_is_registered_and_org_scoped():
    versions = {ver: path for ver, _name, path in migrate.list_migration_files()}
    assert "1203" in versions
    sql = versions["1203"].read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS usage_events" in sql
    assert "org_id uuid NOT NULL REFERENCES orgs(id)" in sql
    assert "cost_usd" in sql
    assert "cost_basis" in sql
