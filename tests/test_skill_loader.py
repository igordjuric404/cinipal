"""M10-07: progressive skill discovery, activation loading and invocation telemetry."""

import json
import os
import subprocess
import uuid
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from slack_sdk import WebClient

import app.flow as flow_module
from app.eventlog import EventLog
from app.flow import Flow
from app.skills import BODY_READ_LIMIT, TRUNCATION_MARKER, SkillStore
from app.store import MemoryStore
from conftest import ROOT

ALERT_TEXT = ":rotating_light: *Alert firing: StalePrices*\nLabels: service=orders-sync\nValue: A=0.7\n"


def md(name: str, description: str, body: str = "1. Read the import logs.\n") -> bytes:
    return f"---\nname: {name}\ndescription: {description}\n---\n\n{body}".encode()


def make_flow(store: MemoryStore) -> Flow:
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000000.000100"}
    return Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=store), store=store)


def run_investigate_input(flow: Flow, cid: str) -> dict:
    inputs = []

    def fake_agent_turn(_cid, _turn, _status_ts, input_obj, **_kwargs):
        inputs.append(input_obj)
        return {"ok": True, "result": {}}

    flow.agent_turn = fake_agent_turn
    flow._run_investigate_step(cid, "inc-0001-staleprices", ALERT_TEXT, "1700000000.000100", str(uuid.uuid4()), {})
    assert inputs
    return inputs[0]


def test_migration_tracks_last_skill_use():
    sql = (ROOT / "db" / "migrations" / "1007_skill_discovery.sql").read_text(encoding="utf-8")
    assert "ALTER TABLE skills" in sql
    assert "last_used_at" in sql


def test_investigate_input_discovery_block_has_only_names_and_descriptions():
    store = MemoryStore()
    skills = SkillStore(store)
    secret = "FULL-SKILL-BODY-THAT-MUST-NOT-BE-IN-DISCOVERY"
    skills.create(md("stale-price-triage", "Use for StalePrices and stale price cache alerts.", secret))
    skills.create(md("queue-triage", "Use for order queue backlog alerts."))

    input_obj = run_investigate_input(make_flow(store), "C-DISCOVERY")
    block = input_obj["available_skills"]

    assert block["title"] == "Available skills"
    assert len(block["skills"]) == 2
    assert all(set(item) == {"name", "description"} for item in block["skills"])
    assert {item["name"] for item in block["skills"]} == {"stale-price-triage", "queue-triage"}
    assert secret not in json.dumps(block)
    assert input_obj["alert_name"] == "StalePrices"


def test_skill_saved_after_a_turn_input_is_built_waits_for_the_next_turn_without_restart():
    store = MemoryStore()
    flow = make_flow(store)
    first = run_investigate_input(flow, "C-SNAPSHOT-1")
    assert first["available_skills"]["skills"] == []

    SkillStore(store).create(md("stale-price-triage", "Use for StalePrices alerts."))

    assert first["available_skills"]["skills"] == []  # the in-flight input keeps its snapshot
    second = run_investigate_input(flow, "C-SNAPSHOT-2")
    assert second["available_skills"]["skills"] == [
        {"name": "stale-price-triage", "description": "Use for StalePrices alerts."}
    ]


def test_ask_input_gets_the_same_names_and_descriptions_only():
    store = MemoryStore()
    secret = "ASK-DISCOVERY-BODY-SECRET"
    SkillStore(store).create(md("stale-price-triage", "Use for StalePrices questions.", secret))
    flow = make_flow(store)
    cid = "C-ASK-DISCOVERY"
    flow.sessions[cid] = "5b0c2f8e-6a1d-4c3b-9e7f-2d4a8c1e0b93"
    captured = []

    def fake_run_agent(_cid, _turn, make_input, *_args, **kwargs):
        captured.append((make_input(), kwargs))
        return {"ok": True, "result": {"answer": "It is recovering.", "evidence": []}, "session_id": flow.sessions[cid]}

    flow.run_agent = fake_run_agent
    flow.answer_question(cid, "1.1", "1.2", "Is it recovering?", "U1", 1.0, str(uuid.uuid4()))

    assert captured
    block = captured[0][0]["available_skills"]
    assert block["title"] == "Available skills"
    assert block["skills"] == [{"name": "stale-price-triage", "description": "Use for StalePrices questions."}]
    assert secret not in json.dumps(block)


def run_helper(args, env):
    return subprocess.run(
        [str(ROOT / "agent" / "bin" / "cinipal-knowledge"), *args],
        text=True,
        capture_output=True,
        env=env,
        timeout=10,
    )


def test_skill_read_command_outputs_only_the_body_and_rejects_supporting_file_paths(tmp_path):
    body = "1. Compare import reset and first stale lookup.\n2. Prove the current incident window.\n"
    (tmp_path / "stale-price-triage.md").write_text(body)
    env = dict(os.environ)
    env["CINIPAL_KNOWLEDGE_FAKE_SKILLS"] = str(tmp_path)

    ok = run_helper(["skill", "stale-price-triage"], env)
    assert (ok.returncode, ok.stdout) == (0, body)

    bad = run_helper(["skill", "stale-price-triage/scripts/x.sh"], env)
    assert bad.returncode == 2
    assert "refused" in bad.stderr
    assert body not in bad.stdout


def test_read_body_is_capped_with_a_marker_and_the_tail_is_not_loaded():
    store = MemoryStore()
    tail = "TAIL-THAT-MUST-NOT-LOAD"
    skills = SkillStore(store)
    skills.create(md("long-skill", "A long synthetic skill.", "x" * (BODY_READ_LIMIT + 100) + tail))

    loaded = skills.read_body("long-skill")

    assert loaded is not None
    assert len(loaded) == BODY_READ_LIMIT
    assert loaded.endswith(TRUNCATION_MARKER)
    assert tail not in loaded


def test_discovery_is_capped_at_200_and_orders_by_last_use():
    store = MemoryStore()
    skills = SkillStore(store)
    for i in range(205):
        skills.create(md(f"s{i:03}", f"Skill {i}."))
    skills.mark_used("s204")

    found = skills.discovery()

    assert len(found) == 200
    assert found[0] == ("s204", "Skill 204.")
    assert "s204" in {name for name, _ in found}


def test_replay_skill_activation_writes_skill_invoked_event_and_marks_last_use(monkeypatch):
    store = MemoryStore()
    SkillStore(store).create(md("stale-price-triage", "Use for StalePrices alerts."))
    flow = make_flow(store)
    fixture = ROOT / "tests" / "fixtures" / "replay-skill-investigate.jsonl"
    inv_id = str(uuid.uuid4())
    input_obj = {"incident_id": "C-REPLAY", "alert_name": "StalePrices", "available_skills": flow.skill_discovery_block()}

    def fake_run_turn(_cid, _turn, _input, on_line, _name, _timeout):
        for line in fixture.read_text().splitlines():
            on_line(json.loads(line))
        return {"type": "cinipal_result", "ok": True, "session_id": "5b0c2f8e-6a1d-4c3b-9e7f-2d4a8c1e0b93"}

    monkeypatch.setattr(flow_module, "run_turn", fake_run_turn)
    result = flow._execute_turn_once(
        cid="C-REPLAY",
        turn="investigate",
        make_input=lambda: input_obj,
        on_line=lambda _obj, _name: None,
        timeout=1,
        name="cinipal-agent-test",
        investigation_id=inv_id,
    )

    assert result["ok"] is True
    assert result["invoked_skills"] == ["stale-price-triage"]
    events = [ev for ev in flow.events.get("C-REPLAY") if ev["type"] == "skill_invoked"]
    assert len(events) == 1
    data = events[0]["data"]
    assert set(data) == {"skill_name", "investigation_id", "alert_name", "turn", "at"}
    assert data["skill_name"] == "stale-price-triage"
    assert data["investigation_id"] == inv_id
    assert data["alert_name"] == "StalePrices"
    assert data["turn"] == "investigate"
    assert data["at"]
    assert SkillStore(store).discovery()[0][0] == "stale-price-triage"


def test_internal_skill_read_endpoint_returns_only_body_and_never_supporting_files(monkeypatch):
    from app.main import build

    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setenv("KNOWLEDGE_SEARCH_TOKEN", "unit-search-token")
    monkeypatch.setattr(WebClient, "auth_test", lambda self, token=None: {"ok": True, "user_id": "UBOT"})
    store = MemoryStore()
    body = "1. Compare the import reset with the first stale price.\n"
    skills = SkillStore(store)
    skills.create(md("stale-price-triage", "Use for StalePrices alerts.", body))
    skills.add_file("stale-price-triage", "scripts/x.sh", b"echo must-not-be-readable\n")
    _handler, api, _judge = build({"user_id": "UBOT", "bot_id": "BBOT"}, store=store)
    client = TestClient(api)
    headers = {"Authorization": "Bearer unit-search-token"}

    assert client.get("/internal/knowledge/skills/stale-price-triage").status_code == 401
    response = client.get("/internal/knowledge/skills/stale-price-triage", headers=headers)
    assert response.status_code == 200
    assert response.text == body
    assert "must-not-be-readable" not in response.text
    assert client.get("/internal/knowledge/skills/stale-price-triage/scripts/x.sh", headers=headers).status_code == 404
