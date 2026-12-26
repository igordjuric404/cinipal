"""Reasoning and evidence trail tests with fake processes and read connectors."""

import hashlib
import io
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app import agent, verify
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, create_org, investigations, sessions
from app.store.audit import list_audit_events
from app.store.ledger import list_tool_calls
from app.store.trail import get_investigation_trail, record_investigation_trail
from control.app import create_app
from control.settings import Settings
from control.store import MemoryAuthStore
from tools.registry import InMemoryToolRegistry
from tools.server import ConnectorReadOutput, ToolServer, register_builtin_read_tools
from tools.tokens import mint_turn_token, verify_turn_token

ORG = DEFAULT_ORG_ID
INCIDENT = "C_TRAIL"
END = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
RESULT_BODY = "one returned telemetry line: café"
ACTION_ID = "action-example"


@pytest.mark.parametrize("ok", [True, False])
def test_worker_audit_links_turn_evidence_and_redacted_reasoning(monkeypatch, ok):
    monkeypatch.setenv("AGENT_MODE", "real")
    monkeypatch.setenv("AGENT_BACKEND", "claude")
    monkeypatch.setenv("TOOLS_TOKEN_SECRET", "synthetic-test-secret")
    store = MemoryStore()
    inv_id = investigations.create_investigation(store, ORG, slack_channel_id=INCIDENT)["id"]
    session_id = sessions.create_session(store, ORG, inv_id)["id"]
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "2.0"}
    flow = Flow(slack, "U_BOT", "B_BOT", EventLog(store=store), store=store)

    def connector(ctx):
        return ConnectorReadOutput(text=RESULT_BODY, row_count=1, query_text=ctx.arguments["query"])

    registry = InMemoryToolRegistry()
    register_builtin_read_tools(registry, ORG)
    server = ToolServer(tool_registry=registry, evidence_store=store, clock=lambda: END,
                        connectors={"loki_query_range": connector, "prom_query_range": connector})
    reads = []
    planted_tokens = []

    def fake_process(*_args, env, **_kwargs):
        token = env["CINIPAL_TOOLS_TOKEN"]
        planted_tokens.append(token)
        claims = verify_turn_token(token)
        assert claims.turn == "investigate"
        query = '{service_name="orders-sync", marker="' + token + '"}'
        for connection, tool, expression in (
            ("loki", "loki_query_range", query),
            ("prometheus", "prom_query_range", "up" + query),
        ):
            reads.append(server.read(token=token, connection=connection, tool=tool,
                                     arguments={"query": expression, "since": "10m"}))
        result = {
            "type": "cinipal_result", "session_id": "test-agent-session", "ok": ok,
            "error": None if ok else "mock failure",
            "result": {
                "hypotheses": [{
                    "component": "price-cache", "status": "confirmed",
                    "statement": "The cache failed", "reason": f"Reason with {token}", "evidence_refs": ["ev-1"],
                }],
                "evidence": [{
                    "id": "ev-1", "kind": "log", "query": query,
                    "ts": END.isoformat(), "excerpt": "one returned telemetry line",
                }],
                "ruled_out": [{"component": "database", "why": "Database is healthy", "evidence_refs": ["ev-1"]}],
                "root_cause": {"summary": "The cache stopped looking up prices", "component": "price-cache",
                               "trigger_component": "price-cache"},
                "confidence": "high",
            },
        }
        init = {"type": "system", "subtype": "init", "session_id": "test-agent-session"}
        return MagicMock(stdin=io.StringIO(), stdout=io.StringIO(json.dumps(init) + "\n" + json.dumps(result)),
                         stderr=io.StringIO())

    monkeypatch.setattr(agent, "subprocess", SimpleNamespace(
        PIPE=agent.subprocess.PIPE, run=lambda *_args, **_kwargs: None, Popen=fake_process,
    ))
    result = flow.agent_turn(INCIDENT, "investigate", "", {"incident_id": INCIDENT}, investigation_id=inv_id)
    audit = {row["activity_type"]: row["payload"] for row in list_audit_events(store, ORG)}
    assert "agent_started" in audit, flow.events.get(INCIDENT)
    turn_id = audit["agent_started"]["turn_id"]
    assert audit["agent_finished"]["turn_id"] == turn_id
    assert audit["agent_finished"]["ok"] is ok
    assert [row["turn_id"] for row in store.db.evidence.values()] == [turn_id, turn_id]
    assert planted_tokens[0] not in str(store.db.evidence)
    assert RESULT_BODY not in str(store.db.evidence)
    tool_calls = list_tool_calls(store, ORG, inv_id, turn="investigate")
    assert [row["tool"] for row in tool_calls] == ["loki_query_range", "prom_query_range"]
    assert [row["result_hash"] for row in tool_calls] == [read.result_sha256 for read in reads]
    assert planted_tokens[0] not in str(tool_calls)
    if not ok:
        assert result is None
        assert get_investigation_trail(store, ORG, INCIDENT) == {"trail": [], "evidence": []}
        return

    assert result["turn_id"] == turn_id

    def gate(_store, _org, _inv, body, _recorded, _rerun, **_kwargs):
        return {**body, "verification": {"verified": True}}, {
            "verified": True,
            "evidence": [{"evidence_id": reads[0].evidence_id, "kind": "log", "reproduced": True}],
        }

    monkeypatch.setattr(verify, "gate", gate)
    posted = flow._run_post_root_cause_step(INCIDENT, inv_id, result["result"], session_id, {}, turn_id=turn_id)
    assert posted["ok"], posted
    report = get_investigation_trail(store, ORG, INCIDENT)
    hypothesis, citation, uncited, ruled_out, diagnosis = report["trail"]
    root = list_audit_events(store, ORG, activity_type="root_cause_posted")[0]["payload"]
    assert root["trail_id"] == diagnosis["trail_id"]
    assert root["turn_id"] == turn_id
    assert set(root["evidence_ids"]) == {read.evidence_id for read in reads}
    assert set(root) <= {"type", "message_ts", "seen_before", "fix_action", "evidence_refs",
                         "turn_id", "trail_id", "evidence_ids"}
    assert RESULT_BODY not in str(report)
    assert RESULT_BODY not in str(store.db.evidence)
    assert planted_tokens[0] not in str(report)
    assert {row["turn_id"] for row in report["trail"]} == {turn_id}
    assert hypothesis["kind"] == "hypothesis"
    assert hypothesis["status"] == "confirmed"
    assert hypothesis["reason"] == "Reason with [redacted]"
    assert hypothesis["payload"]["evidence_refs"] == ["ev-1"]
    assert citation["payload"]["evidence_id"] == reads[0].evidence_id
    assert citation["payload"]["reference"] == "ev-1"
    assert uncited["payload"]["evidence_id"] == reads[1].evidence_id
    assert ruled_out["kind"] == "ruled_out"
    assert ruled_out["reason"] == "Database is healthy"
    assert diagnosis["kind"] == "diagnosis"
    assert diagnosis["status"] == "high"
    assert diagnosis["reason"] == "The cache stopped looking up prices"
    for metadata in report["evidence"]:
        assert metadata["turn_id"] == turn_id
        assert "[redacted]" in metadata["query"]
        assert metadata["range_start"] == END - timedelta(minutes=10)
        assert metadata["range_end"] == END
        assert metadata["result_sha256"] == hashlib.sha256(RESULT_BODY.encode()).hexdigest()
        assert metadata["result_bytes"] == len(RESULT_BODY.encode())
        assert metadata["time"] is not None


def test_trail_endpoint_requires_admin_and_returns_only_incident_evidence(tmp_path):
    store = MemoryStore()
    auth = MemoryAuthStore()
    auth.set_org_sign_in(ORG, local_sign_in_enabled=True, oidc_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth, ORG, audit_store=store)
    admin = auth.create_local_user(ORG, "admin@example.test", "unused", role="admin")
    member = auth.create_local_user(ORG, "member@example.test", "unused", role="member")
    other_org = create_org(store, "other-org")["id"]
    for org_id, confidence in ((ORG, "medium"), (other_org, "high")):
        inv_id = investigations.create_investigation(store, org_id, slack_channel_id=INCIDENT)["id"]
        registry = InMemoryToolRegistry()
        register_builtin_read_tools(registry, org_id)
        server = ToolServer(tool_registry=registry, evidence_store=store, connectors={
            "prom_query_range": lambda _ctx: ConnectorReadOutput(text=RESULT_BODY, row_count=1),
        })
        token = mint_turn_token(org_id, inv_id, turn_id="turn-example", action_id=ACTION_ID)
        server.read(token=token, connection="prometheus", tool="prom_query_range", arguments={"query": "up"})
        record_investigation_trail(
            store, org_id, "turn-example", INCIDENT, inv_id, {"confidence": confidence},
            citation_ids=[], verified=False,
        )
    client = TestClient(app, base_url=settings.public_url)
    path = f"/api/v1/events/trails/{INCIDENT}"
    assert client.get(path).status_code == 401
    client.cookies.set("cinipal_session", app.state.sessions.start(member, auth_method="local"))
    assert client.get(path).status_code == 403
    client.cookies.set("cinipal_session", app.state.sessions.start(admin, auth_method="local"))
    response = client.get(path)
    assert response.status_code == 200
    assert RESULT_BODY not in response.text
    data = response.json()
    assert [row["status"] for row in data["trail"] if row["kind"] == "diagnosis"] == ["medium"]
    assert len(data["evidence"]) == 1
    assert data["evidence"][0]["action_id"] == ACTION_ID
    assert client.get("/api/v1/events/trails/unknown").json() == {"trail": [], "evidence": []}
