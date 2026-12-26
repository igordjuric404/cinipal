"""M01-05: event and proposal ids on audit rows, and the split of audit rows from action history."""

import json
import os
import re
import shutil
import urllib.error
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import psycopg
import pytest
from app import audit, outbound
from app import flow as flow_mod
from app import messages as M
from app.eventlog import EventLog
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    action_history,
    create_org,
    investigations,
    ledger,
    migrate,
    proposals,
)
from app.store import audit as store_audit
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from conftest import enable_alert_writes, enable_fix_writes
from secrets_store import SecretStore
from tools.registry import InMemoryToolRegistry, seed_builtin_tools
from test_outbound_audit import FakeResponse, FakeTransport, http_error

pytestmark = pytest.mark.usefixtures("approvers")

MIGRATIONS = Path(__file__).resolve().parents[1] / "db" / "migrations"
TOKEN = "xoxb-1111111111-2222222222-SyntheticHistoryToken"
FORBIDDEN = {"params", "result", "reason", "content", "headers"}


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m01-05-{uuid.uuid4()}")["org_id"]


def approve(world, response, tmp_path):
    """Approve a pending fix whose parameters and reason hold TOKEN. Returns (flow, proposal id, investigation id)."""
    store, org_id = world
    enable_fix_writes(store, org_id)
    channel, proposal_id = f"C{uuid.uuid4().hex[:8]}", f"prop-{uuid.uuid4().hex[:12]}"
    inv = investigations.create_investigation(store, org_id, slack_channel_id=channel)
    fix = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {"k": TOKEN}, "reason": f"because {TOKEN}"}
    proposals.create_proposal(
        store, org_id, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id=channel, slack_ts="1.1",
        action=fix["action"], target=fix["target"], params=fix["params"], reason=fix["reason"],
    )
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}
    secrets = None if store.is_memory else SecretStore(
        EnvelopeCrypto(LocalFileKekProvider(tmp_path / "demo.kek"), store), store,
    )
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", EventLog(store=store, org_id=org_id), store=store, org_id=org_id,
                         secret_store=secrets)
    if secrets is not None:
        connection = flow.connection_store.get_by_name(org_id, "orders-sync")
        flow.connection_store.set_access_level(org_id, connection.id, "read_write")
        flow.connection_store.record_health(org_id, connection.id, ok=True, status="healthy",
                                            detail_redacted="fixture ready", latency_ms=0)
        secrets.put(org_id, connection.id, "write", b"synthetic-connector-token")
    flow.outbound = outbound.OutboundClient(store, org_id, transport=FakeTransport(response))
    flow.agent_turn = MagicMock(return_value=None)
    message = json.dumps(M.fix_proposal_message(fix, proposal_id))
    assert f'"value": "{proposal_id}"' in message
    flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": "U1"}}, approve=True)
    return flow, proposal_id, inv["id"]


def test_approved_fix_content_is_in_history_only_and_joins_on_the_proposal_id(world, tmp_path):
    store, org_id = world
    _, proposal_id, inv_id = approve(world, FakeResponse(200, f'{{"result":"no_op","out":"{TOKEN}"}}'.encode()), tmp_path)

    rows = [r for r in store_audit.list_audit_events(store, org_id) if r["proposal_id"] == proposal_id]
    assert {r["activity_type"] for r in rows} >= {"action_approved", "integration_call", "action_result"}
    assert all(r["investigation_id"] == inv_id for r in rows)
    assert TOKEN not in json.dumps(rows)
    assert all(not FORBIDDEN & (set(r) | set(r["payload"])) for r in rows)

    [entry] = action_history.list_action_history(store, org_id, proposal_id=proposal_id)
    assert entry["investigation_id"] == inv_id
    assert entry["content"] == {"action": "rebuild_price_cache", "target": "orders-sync", "params": {"k": TOKEN}}
    assert entry["reason"] == f"because {TOKEN}"
    assert entry["result"] == {"http_status": 200, "body": f'{{"result":"no_op","out":"{TOKEN}"}}'}
    assert entry["requested_by_person"] is None
    assert entry["requested_by_agent"]["agent_name"] == "Cinipal"
    assert entry["outcome"] == "executed"


def test_failed_calls_are_in_history_too(world, tmp_path):
    store, org_id = world
    _, refused, _ = approve(world, urllib.error.URLError("refused"), tmp_path)
    _, rejected, _ = approve(world, http_error(500), tmp_path)
    [entry] = action_history.list_action_history(store, org_id, proposal_id=refused)
    assert entry["result"]["http_status"] is None and "refused" in entry["result"]["error"]
    assert entry["outcome"] == "unknown"
    [entry] = action_history.list_action_history(store, org_id, proposal_id=rejected)
    assert entry["result"]["http_status"] == 500
    assert entry["outcome"] == "unknown"


@pytest.mark.parametrize(("decision", "event_type"), [
    ("approved", "fix_approved"),
    ("rejected", "fix_denied"),
    ("expired", "action_expired"),
    ("dismissed", "action_dismissed"),
])
def test_action_history_records_one_row_from_request_to_decision(world, decision, event_type):
    store, org_id = world
    enable_fix_writes(store, org_id)
    enable_alert_writes(store, org_id, "alert-1")
    channel = "C_ACTION_HISTORY"
    inv = investigations.create_investigation(
        store, org_id, slack_channel_id=channel, trigger_class="human",
        trigger_source="slack_mention", starter_id="U_REQUESTER", alert_record_id="alert-1",
    )
    evidence = ledger.add_evidence(
        store, org_id, inv["id"], source="logs", query_text="stale prices", result_hash="test-hash",
    )
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}
    log = EventLog(store=store, org_id=org_id)
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, org_id)
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", log, store=store, org_id=org_id, tool_registry=registry)
    flow.connection_store = None
    flow.outbound = outbound.OutboundClient(store, org_id, transport=FakeTransport(FakeResponse(200, b'{"result":"no_op"}')))
    flow.agent_turn = MagicMock(return_value=None)
    root_cause = f"Prices are stale ({TOKEN})"
    requested = flow._run_propose_fix_step(channel, inv["id"], {
        "root_cause": {"summary": root_cause},
        "fix": {"action": "rebuild_price_cache", "target": "orders-sync", "params": {}, "reason": "refresh prices"},
    }, "1.1", {"ok": True, "turn_id": "turn-1", "session_id": "session-1"}, {})
    proposal_id = requested["proposal_id"]
    [pending] = action_history.list_action_history(store, org_id, proposal_id=proposal_id)
    assert (pending["outcome"], pending["decision"], pending["decided_at"]) == ("requested", None, None)

    if decision in ("approved", "rejected"):
        flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": "U1"}}, approve=decision == "approved")
    elif decision == "dismissed":
        flow.dismiss_action({"actions": [{"selected_option": {"value": proposal_id}}], "user": {"id": "U1"}})
    else:
        flow.on_judge_end(channel, reset=False)

    [history] = action_history.list_action_history(store, org_id, proposal_id=proposal_id)
    assert history["id"] == pending["id"]
    assert history["created_at"] == pending["created_at"]
    assert history["decision"] == decision and history["decided_at"]
    assert history["outcome"] == ("executed" if decision == "approved" else "not_applied")
    assert bool(history["executed_at"]) == (decision == "approved")
    assert history["approver"] == ("U1" if decision in ("approved", "rejected") else None)
    assert history["requested_by_person"] == "U_REQUESTER"
    assert history["requested_by_agent"] == {
        "turn_id": "turn-1", "session_id": "session-1", "agent_name": history["proposing_agent"],
    }
    assert history["proposing_agent"] == "Cinipal"
    assert history["permission_applied"] == "needs_approval"
    assert history["identity"] == "user"
    assert "Prices are stale" in history["reasoning"] and TOKEN not in history["reasoning"]
    assert history["evidence_refs"] == [evidence["id"]]
    assert history["source"] == {"incident_id": inv["id"], "channel_id": channel, "alert_id": "alert-1"}
    assert history["org_id"] == org_id
    assert action_history.get_action_history_entry(store, org_id, proposal_id)["status"] == (
        "executed" if decision == "approved" else decision
    )

    events = {ev["type"]: ev for ev in log.get(channel) if ev["data"].get("proposal_id") == proposal_id}
    assert event_type in events
    joined = store_audit.list_audit_events(store, org_id, action_id=history["action_id"])
    audit_type = "approval_rejected" if decision == "rejected" else event_type
    assert {ev["event_id"] for ev in joined} >= {events[name]["id"] for name in ("fix_proposed", audit_type)}
    assert all(ev["action_id"] == history["action_id"] == proposal_id for ev in joined)
    if decision == "approved":
        audit_by_id = {ev["event_id"]: ev for ev in joined}
        for name in ("fix_approved", "fix_executed"):
            event = events[name]
            for field in ("approver", "proposing_agent"):
                assert event["data"][field] == audit_by_id[event["id"]]["payload"][field] == history[field]
    if not store.is_memory:
        with store.connection() as conn:
            [joined_row] = conn.execute(
                "SELECT h.action_id FROM action_history h JOIN audit_events a USING (org_id, action_id) "
                "WHERE h.org_id = %s AND a.event_id = %s",
                (org_id, events[audit_type]["id"]),
            ).fetchall()
        assert joined_row["action_id"] == proposal_id


def test_unreadable_response_body_leaves_the_fix_outcome_unknown(world, tmp_path):
    store, org_id = world
    response = FakeResponse(200)
    response.read = MagicMock(side_effect=TimeoutError("slow"))
    flow, proposal_id, _ = approve(world, response, tmp_path)
    assert proposals.get_proposal(store, org_id, proposal_id)["outcome"] == "unknown"
    [entry] = action_history.list_action_history(store, org_id, proposal_id=proposal_id)
    assert entry["result"] == {"http_status": 200, "body": ""}


def test_nul_is_removed_and_orgs_are_separate(world):
    store, org_id = world
    action_history.insert(store, action_history.new_row(org_id, proposal_id="p", content={"a": ["x\x00"]}, reason="\x00r"))
    [entry] = action_history.list_action_history(store, org_id)
    assert (entry["content"], entry["reason"]) == ({"a": ["x"]}, "r")
    assert action_history.list_action_history(store, str(uuid.uuid4())) == []


def test_ids_are_unique_in_the_same_second_and_shared_with_the_event(world, monkeypatch):
    store, org_id = world
    fixed = datetime(2026, 12, 25, tzinfo=timezone.utc)
    real = audit.AuditEvent
    monkeypatch.setattr(audit, "AuditEvent", lambda **kw: real(**{**kw, "time": fixed}))
    log = EventLog(store=store, org_id=org_id)
    ids = {log.add("C1", "channel_seen", {})["id"] for _ in range(2)}
    rows = store_audit.list_audit_events(store, org_id)
    assert len(ids) == 2 and {r["time"] for r in rows} == {rows[0]["time"]}
    assert ids == {r["event_id"] for r in rows} == {r["dedupe_key"] for r in rows} == {e["id"] for e in log.get("C1")}


def test_header_and_url_tokens_are_not_stored(world):
    store, org_id = world
    event = audit.AuditEvent(
        org_id=org_id, category="system", activity_type="api_request", actor_type="system",
        payload={
            "url": "http://x.test/a?token=plain-url-token&b=1",
            "headers": {"Authorization": "Bearer plain-bearer", "X-Vault-Token": "plain-header"},
            "SLACK_BOT_TOKEN": "plain-key-value",
        },
    )
    store_audit.insert_audit_events(store, [event.to_row()])
    [row] = store_audit.list_audit_events(store, org_id)
    assert "plain-" not in json.dumps(row)
    assert "b=1" in row["payload"]["url"]


def test_root_cause_event_keeps_its_content(world):
    store, org_id = world
    log = EventLog(store=store, org_id=org_id)
    log.add("C1", "root_cause_posted", {"result": {"root_cause": "full text"}})
    assert log.get("C1")[0]["data"] == {"result": {"root_cause": "full text"}}
    assert "full text" not in json.dumps(store_audit.list_audit_events(store, org_id))


def test_audit_table_has_no_content_columns():
    for name in ("0601_audit_events.sql", "0607_audit_retention.sql"):
        sql = (MIGRATIONS / name).read_text(encoding="utf-8")
        body = re.search(r"CREATE TABLE (?:IF NOT EXISTS )?(?:public\.)?audit_events \((.*?)\n\s*\)", sql, re.DOTALL).group(1)
        columns = {line.split()[0] for line in body.splitlines() if line.strip()}
        assert "event_id" in columns and not columns & FORBIDDEN
    for name in ("0105_action_history.sql", "0607_audit_retention.sql"):
        added = set(re.findall(r"ADD COLUMN IF NOT EXISTS (\w+)", (MIGRATIONS / name).read_text(encoding="utf-8")))
        assert added == {"investigation_id", "proposal_id", "dedupe_key"}


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_upgrade_of_a_database_that_already_has_audit_rows(tmp_path):
    """0105 runs after 0601 and 0607 there. The old 0607 had no M01-05 block."""
    url = os.environ["DATABASE_URL"]
    name = f"m0105_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    try:
        migrations = sorted(MIGRATIONS.glob("*.sql"))
        for path in migrations:
            version = path.name.split("_", 1)[0]
            if version > "0607" or version in {"0105", "0309"}:
                continue
            if version == "0607":
                text = path.read_text(encoding="utf-8").split("-- M01-05:", 1)[0]
                (tmp_path / path.name).write_text(text, encoding="utf-8")
            else:
                shutil.copyfile(path, tmp_path / path.name)
        event_id = str(uuid.uuid4())
        with psycopg.connect(url, dbname=name) as conn:
            migrate.apply_migrations(conn, tmp_path)
            conn.execute("SELECT audit_events_ensure_partition('2026-12-01')")
            conn.execute(
                "INSERT INTO audit_events (event_id, org_id, time, category, activity_type, actor_type, action_id) "
                "VALUES (%s, %s, '2026-12-01T10:00Z', 'action', 'action_approved', 'user', 'prop-old')",
                (event_id, DEFAULT_ORG_ID),
            )
            conn.commit()
            for path in migrations:
                shutil.copyfile(path, tmp_path / path.name)
            assert migrate.apply_migrations(conn, tmp_path)[:2] == ["0105", "0309"]
            row = conn.execute("SELECT proposal_id, dedupe_key::text, investigation_id FROM audit_events").fetchone()
            assert row == ("prop-old", event_id, None)
            assert migrate.apply_migrations(conn, tmp_path) == []
            conn.commit()
    finally:
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(f"DROP DATABASE {name} WITH (FORCE)")
