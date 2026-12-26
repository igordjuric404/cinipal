"""Unit tests for M01-01: SQL migrations, session transitions, store repositories, and Flow restore."""

import re
from unittest.mock import MagicMock

import pytest
from app import messages as M
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    ALLOWED_TRANSITIONS,
    DEFAULT_ORG_ID,
    SESSION_STATUSES,
    InvalidSessionTransitionError,
    MemoryDatabase,
    MemoryStore,
    create_org,
    events,
    investigations,
    ledger,
    migrate,
    proposals,
    sessions,
)
from conftest import ROOT, enable_fix_writes

pytestmark = pytest.mark.usefixtures("approvers")

CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*?)\);",
    re.IGNORECASE | re.DOTALL,
)
CREATE_ENUM_RE = re.compile(
    r"CREATE\s+TYPE\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s+ENUM\s*\((.*?)\)",
    re.IGNORECASE | re.DOTALL,
)


def _all_migration_sql() -> str:
    files = migrate.list_migration_files(ROOT / "db" / "migrations")
    assert files, "expected at least one migration file under db/migrations"
    return "\n".join(path.read_text(encoding="utf-8") for _, _, path in files)


def test_migrations_every_table_except_schema_migrations_has_org_id_not_null():
    sql = _all_migration_sql()
    tables = dict(CREATE_TABLE_RE.findall(sql))
    expected_tables = {
        "orgs",
        "investigations",
        "sessions",
        "proposals",
        "events",
        "ledger_entries",
        "evidence",
        "sandboxes",
    }
    assert expected_tables <= set(tables), f"missing tables: {expected_tables - set(tables)}"

    for table_name, body in tables.items():
        if table_name == "schema_migrations":
            continue
        assert re.search(r"\borg_id\s+uuid\s+(?:NOT\s+NULL|PRIMARY\s+KEY)\b", body, re.IGNORECASE), (
            f"table {table_name!r} must require a UUID org_id"
        )


def test_migrations_enum_definitions_match_spec():
    sql = _all_migration_sql()
    enums = {}
    for name, body in CREATE_ENUM_RE.findall(sql):
        enums[name.lower()] = tuple(re.findall(r"'([^']+)'", body))

    assert enums["session_status"] == ("running", "idle", "follow_up_running", "failed", "cancelled")
    assert enums["ledger_kind"] == ("message", "evidence", "analysis", "sandbox")


def test_postgres_compose_binds_localhost_only_and_uses_pg16():
    compose = (ROOT / "db" / "compose.yml").read_text(encoding="utf-8")
    assert "postgres:16" in compose
    assert "127.0.0.1:5432:5432" in compose
    assert "cinipal-pg" in compose
    assert "pg_isready" in compose


def test_session_status_enum_and_transition_table():
    assert SESSION_STATUSES == ("running", "idle", "follow_up_running", "failed", "cancelled")

    for src in SESSION_STATUSES:
        for dst in SESSION_STATUSES:
            if dst in ALLOWED_TRANSITIONS[src]:
                sessions.validate_transition(src, dst)
            else:
                with pytest.raises(InvalidSessionTransitionError):
                    sessions.validate_transition(src, dst)

    with pytest.raises(InvalidSessionTransitionError):
        sessions.validate_transition("running", "unknown_status")


def test_session_transitions_enforced_in_repository():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID)
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], status="running")

    sess = sessions.transition_session(store, DEFAULT_ORG_ID, sess["id"], "idle")
    assert sess["status"] == "idle"

    sess = sessions.transition_session(store, DEFAULT_ORG_ID, sess["id"], "follow_up_running")
    assert sess["status"] == "follow_up_running"

    sess = sessions.transition_session(store, DEFAULT_ORG_ID, sess["id"], "failed")
    assert sess["status"] == "failed"

    # Terminal states cannot transition to follow-up or running.
    with pytest.raises(InvalidSessionTransitionError):
        sessions.transition_session(store, DEFAULT_ORG_ID, sess["id"], "follow_up_running")
    with pytest.raises(InvalidSessionTransitionError):
        sessions.transition_session(store, DEFAULT_ORG_ID, sess["id"], "running")

    sess2 = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], status="running")
    sess2 = sessions.transition_session(store, DEFAULT_ORG_ID, sess2["id"], "cancelled")
    with pytest.raises(InvalidSessionTransitionError):
        sessions.transition_session(store, DEFAULT_ORG_ID, sess2["id"], "idle")


def test_two_clients_ledger_read_all_four_kinds():
    shared = MemoryDatabase()
    client_a = MemoryStore(shared)
    client_b = MemoryStore(shared)

    inv = investigations.create_investigation(client_a, DEFAULT_ORG_ID)
    for kind in ("message", "evidence", "analysis", "sandbox"):
        ledger.append_ledger_entry(
            client_a, DEFAULT_ORG_ID, inv["id"], kind, {"kind_marker": kind}
        )

    rows = ledger.list_ledger_entries(client_b, DEFAULT_ORG_ID, inv["id"])
    assert [r["kind"] for r in rows] == ["message", "evidence", "analysis", "sandbox"]
    assert [r["payload"]["kind_marker"] for r in rows] == ["message", "evidence", "analysis", "sandbox"]

    # Another org cannot read these ledger rows.
    other_org = create_org(client_a, "other-org")["org_id"]
    assert ledger.list_ledger_entries(client_b, other_org, inv["id"]) == []


def test_evidence_readable_by_investigation_and_source_with_org_isolation():
    shared = MemoryDatabase()
    store = MemoryStore(shared)
    org_a = DEFAULT_ORG_ID
    org_b = create_org(store, "org-b")["org_id"]

    inv_a1 = investigations.create_investigation(store, org_a)
    inv_a2 = investigations.create_investigation(store, org_a)
    inv_b1 = investigations.create_investigation(store, org_b)

    ledger.add_evidence(store, org_a, inv_a1["id"], source="loki", query_text="{app='a1'}", result={"lines": 3})
    ledger.add_evidence(store, org_a, inv_a2["id"], source="loki", query_text="{app='a2'}", result={"lines": 5})
    ledger.add_evidence(store, org_a, inv_a1["id"], source="prom", query_text="up", result={"val": 1})
    ledger.add_evidence(store, org_b, inv_b1["id"], source="loki", query_text="{app='b1'}", result={"lines": 9})

    # By investigation_id within org A
    a1_ev = ledger.list_evidence_by_investigation(store, org_a, inv_a1["id"])
    assert len(a1_ev) == 2
    assert {e["source"] for e in a1_ev} == {"loki", "prom"}

    # By source across investigations within org A (never includes org B)
    a_loki = ledger.list_evidence_by_source(store, org_a, "loki")
    assert len(a_loki) == 2
    assert all(e["org_id"] == org_a for e in a_loki)
    assert {e["investigation_id"] for e in a_loki} == {inv_a1["id"], inv_a2["id"]}

    # Org B only sees its own evidence
    b_loki = ledger.list_evidence_by_source(store, org_b, "loki")
    assert len(b_loki) == 1
    assert b_loki[0]["investigation_id"] == inv_b1["id"]
    assert ledger.list_evidence_by_investigation(store, org_b, inv_a1["id"]) == []


def test_two_simultaneous_threads_in_one_slack_channel_are_isolated():
    store = MemoryStore()
    t1 = investigations.get_or_create_by_slack_thread(
        store, DEFAULT_ORG_ID, "C-SHARED", "1700000001.000100", owner_id="U-ALICE"
    )
    t2 = investigations.get_or_create_by_slack_thread(
        store, DEFAULT_ORG_ID, "C-SHARED", "1700000002.000200", owner_id="U-BOB"
    )
    assert t1["id"] != t2["id"]
    assert t1["owner_id"] == "U-ALICE"
    assert t2["owner_id"] == "U-BOB"

    # Distinct evidence per thread
    ledger.add_evidence(store, DEFAULT_ORG_ID, t1["id"], source="loki", result={"thread": 1})
    ledger.add_evidence(store, DEFAULT_ORG_ID, t2["id"], source="loki", result={"thread": 2})
    assert [e["result"]["thread"] for e in ledger.list_evidence_by_investigation(store, DEFAULT_ORG_ID, t1["id"])] == [1]
    assert [e["result"]["thread"] for e in ledger.list_evidence_by_investigation(store, DEFAULT_ORG_ID, t2["id"])] == [2]

    # Distinct sessions: cancelling thread 1 does not affect thread 2's resume.
    s1 = sessions.create_session(store, DEFAULT_ORG_ID, t1["id"], agent_session_id="sess-1", status="running")
    s2 = sessions.create_session(store, DEFAULT_ORG_ID, t2["id"], agent_session_id="sess-2", status="running")

    sessions.transition_session(store, DEFAULT_ORG_ID, s1["id"], "cancelled")
    sessions.transition_session(store, DEFAULT_ORG_ID, s2["id"], "idle")
    s2_resumed = sessions.transition_session(store, DEFAULT_ORG_ID, s2["id"], "follow_up_running")
    assert s2_resumed["status"] == "follow_up_running"
    assert sessions.get_session(store, DEFAULT_ORG_ID, s1["id"])["status"] == "cancelled"

    # Alert-scoped investigations map independently of Slack channels.
    alert_inv = investigations.get_or_create_by_alert(store, DEFAULT_ORG_ID, "alert-rec-42")
    assert alert_inv["slack_channel_id"] is None
    assert investigations.get_by_alert(store, DEFAULT_ORG_ID, "alert-rec-42")["id"] == alert_inv["id"]


def test_eventlog_keeps_get_events_shape_and_writes_to_store():
    store = MemoryStore()
    evlog = EventLog("/tmp/unused-events.jsonl", store=store)
    written = evlog.add("C999", "channel_seen", {"name": "inc-0001-test"})
    assert set(written.keys()) == {"id", "ts", "incident_id", "type", "data"}

    got = evlog.get("C999")
    assert len(got) == 1
    assert set(got[0].keys()) == {"id", "ts", "incident_id", "type", "data"}
    assert got[0]["incident_id"] == "C999"
    assert got[0]["type"] == "channel_seen"
    assert got[0]["data"] == {"name": "inc-0001-test"}

    # Underlying store row has uuid id and org_id.
    raw = events.list_events(store, DEFAULT_ORG_ID, incident_id="C999")
    assert len(raw) == 1
    assert raw[0]["org_id"] == DEFAULT_ORG_ID
    assert raw[0]["id"]


def test_pending_proposal_survives_flow_restart_and_approve_reaches_executor():
    shared = MemoryDatabase()
    store1 = MemoryStore(shared)
    enable_fix_writes(store1)
    client = MagicMock()
    client.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}

    inv = investigations.create_investigation(
        store1, DEFAULT_ORG_ID, slack_channel_id="C-INC-1", thread_ts=""
    )
    proposals.create_proposal(
        store1,
        DEFAULT_ORG_ID,
        proposal_id="prop-deadbeef1234",
        investigation_id=inv["id"],
        slack_channel_id="C-INC-1",
        slack_ts="1700000000.123456",
        action="rebuild_price_cache",
        target="orders-sync",
        params={},
        reason="stale price cache",
    )

    # Simulate connector restart: brand new EventLog and Flow on a second store client.
    store2 = MemoryStore(shared)
    evlog2 = EventLog("/tmp/unused-events.jsonl", store=store2)
    flow2 = Flow(client, "UBOT", "BBOT", evlog2, store=store2)

    row = proposals.get_proposal(flow2.store, DEFAULT_ORG_ID, "prop-deadbeef1234")
    assert row is not None
    assert row["state"] == "needs_approval"
    assert flow2._proposal_entry(row)["plan"] == M.fix_plan({"action": "rebuild_price_cache", "params": {}})

    executed_calls = []
    flow2.execute = lambda cid, p, pid, uid: executed_calls.append((cid, pid, uid, p["plan"]["path"]))

    flow2.on_click(
        {
            "actions": [{"value": "prop-deadbeef1234"}],
            "user": {"id": "U-ALICE"},
            "_cinipal_click_source": "test-hook",
        },
        approve=True,
    )

    assert executed_calls == [("C-INC-1", "prop-deadbeef1234", "U-ALICE", "rebuild-price-cache")]
    persisted = proposals.get_proposal(store2, DEFAULT_ORG_ID, "prop-deadbeef1234")
    assert persisted["state"] == "running"
    assert persisted["decided_by"] == "U-ALICE"
