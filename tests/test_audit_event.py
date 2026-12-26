"""M06-01: audit event shape, type mapping, append-only store and the import of the old events.jsonl."""

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from app import audit
from app.actions import EVENT_TYPES
from app.eventlog import EventLog
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, investigations, migrate, proposals
from app.store import audit as store_audit
from conftest import ROOT

ACTION_EVENTS = (
    "fix_proposed", "fix_approved", "approval_rejected", "fix_executed", "fix_click_after_end", "proposal_after_end",
)
FIXTURE = ROOT / "tests" / "fixtures" / "events_legacy.jsonl"
FIXTURE_READABLE_LINES = 6


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    """(store, org_id) on the memory store, and on Postgres when DATABASE_URL is set."""
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m06-01-{uuid.uuid4()}")["org_id"]


def seed_proposal(store, org_id: str, **kwargs) -> str:
    inv = investigations.create_investigation(store, org_id, **kwargs)
    proposal_id = f"prop-{uuid.uuid4().hex[:12]}"
    proposals.create_proposal(
        store, org_id, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id="C1", slack_ts="1.1",
        action="rebuild_price_cache", target="orders-sync", params={}, reason="r",
    )
    return proposal_id


def test_every_row_has_identity_and_utc_time(world):
    store, org_id = world
    log = EventLog(store=store, org_id=org_id)
    before = datetime.now(timezone.utc) - timedelta(seconds=1)
    for type_ in (*audit.EVENT_MAP, "a_type_nobody_mapped"):
        log.add("C1", type_, {})
    rows = store_audit.list_audit_events(store, org_id)

    assert len(rows) == len(audit.EVENT_MAP) + 1
    assert len({uuid.UUID(r["event_id"]) for r in rows}) == len(rows)
    for r in rows:
        assert set(r) == set(store_audit.COLUMNS + store_audit.GENERATED_COLUMNS)
        assert r["org_id"] == org_id
        assert r["category"] and r["activity_type"]
        time = datetime.fromisoformat(r["time"])
        assert time.utcoffset() == timedelta(0) and time >= before
    [unmapped] = store_audit.list_audit_events(store, org_id, activity_type="a_type_nobody_mapped")
    assert unmapped["category"] == "system"


def test_action_id_is_the_proposal_id_and_action_fields_come_from_the_proposal(world):
    store, org_id = world
    proposal_id = seed_proposal(store, org_id)
    log = EventLog(store=store, org_id=org_id)
    for type_ in ACTION_EVENTS:
        log.add("C1", type_, {"proposal_id": proposal_id, "user_id": "U1", "http_status": 200})

    rows = store_audit.list_audit_events(store, org_id, action_id=proposal_id)
    assert {r["payload"]["type"] for r in rows} == set(ACTION_EVENTS)
    for r in rows:
        assert r["category"] == "action"
        assert (r["tool"], r["integration_key"]) == ("rebuild_price_cache", "orders-sync")
        assert (r["source_kind"], r["source_id"]) == ("alert", "C1")
        assert (r["actor_id"], r["actor_surface"]) == (("U1", "slack") if r["actor_type"] == "user" else (None, None))


def test_action_started_from_chat_has_a_chat_source():
    store = MemoryStore()
    proposal_id = seed_proposal(store, DEFAULT_ORG_ID, trigger_class="human", trigger_source="slack_mention")
    EventLog(store=store).add("C1", "fix_approved", {"proposal_id": proposal_id, "user_id": "U1"})
    [row] = store_audit.list_audit_events(store, DEFAULT_ORG_ID)
    assert row["source_kind"] == "chat"


@pytest.mark.parametrize(("status", "outcome"), [
    (200, "applied"), (204, "applied"), (400, "not_applied"), (409, "not_applied"), (500, "unknown"), (None, "unknown"),
])
def test_fix_executed_outcome(status, outcome):
    assert audit.from_legacy(DEFAULT_ORG_ID, "C1", "fix_executed", {"http_status": status}).outcome == outcome


def test_every_event_type_in_the_connector_is_mapped():
    source = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "connector" / "app").glob("*.py"))
    used = set(re.findall(r'events\.add\(\s*[^"]*?,\s*"([a-z_]+)"', source))
    used |= set(re.findall(r'self\._log\("([a-z_]+)"', source))
    used.update(EVENT_TYPES.values())
    assert {*ACTION_EVENTS, "ask_rejected", "root_cause_posted", "judge_press", "runbook_saved"} <= used
    assert used <= set(audit.EVENT_MAP)


def test_payload_keeps_references_and_drops_content():
    event = audit.from_legacy(DEFAULT_ORG_ID, "C1", "fix_proposed", {
        "proposal_id": "prop-1", "message_ts": "1.2", "params": {"token": "SECRET"}, "result": {"x": "SECRET"},
        "detail": "SECRET", "user_name": "SECRET", "reason": "SECRET", "session_id": {"nested": "SECRET"},
    })
    assert event.payload == {"type": "fix_proposed", "message_ts": "1.2"}
    assert "SECRET" not in repr(event)


def test_investigation_audit_filters_include_alert_and_spend_activity():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID)
    log = EventLog(store=store)
    log.add("C1", "alert_correction", {"user_id": "U123", "context": "private"}, investigation_id=inv["id"])
    log.add("C1", "alert_verdict", {"verdict": "address_now"}, investigation_id=inv["id"])
    log.add("C1", "spend_review_requested", {}, investigation_id=inv["id"])
    rows = {row["activity_type"]: row for row in store_audit.list_audit_events(store, DEFAULT_ORG_ID, category="investigation")}
    assert rows["alert_correction"]["actor_id"] == "U123"
    assert "context" not in rows["alert_correction"]["payload"]
    assert rows["alert_verdict"]["payload"]["verdict"] == "address_now"
    assert rows["spend_review_requested"]["actor_type"] == "system"
    assert all(row["investigation_id"] == inv["id"] for row in rows.values())


def test_event_log_keeps_its_shape_and_old_type_names(world):
    store, org_id = world
    log = EventLog(store=store, org_id=org_id)
    types = ["agent_started", "root_cause_posted", "fix_proposed", "fix_approved", "fix_executed"]
    for type_ in types:
        assert set(log.add("C1", type_, {"k": "v"})) == {"id", "ts", "incident_id", "type", "data"}
    assert [e["type"] for e in log.get("C1")] == types
    assert [e["ts"] for e in log.get("C1")] == [r["time"] for r in store_audit.list_audit_events(store, org_id)]


@pytest.mark.parametrize("bad", [
    {"actor_type": "robot"}, {"actor_type": None}, {"actor_surface": "email"}, {"source_kind": "email"},
    {"outcome": "ok"}, {"category": ""}, {"event_id": "not-a-uuid"}, {"time": datetime(2026, 1, 1)},
])
def test_invalid_audit_event_is_refused(bad):
    fields = {"org_id": DEFAULT_ORG_ID, "category": "action", "activity_type": "x", "actor_type": "user"}
    with pytest.raises(ValueError):
        audit.AuditEvent(**(fields | bad))


def test_importing_the_same_file_twice_adds_nothing(world):
    store, org_id = world
    audit.import_legacy_file(store, org_id, FIXTURE)
    first = store_audit.list_audit_events(store, org_id)
    audit.import_legacy_file(store, org_id, FIXTURE)
    assert store_audit.list_audit_events(store, org_id) == first
    # Two identical lines are two events.
    assert len(first) == FIXTURE_READABLE_LINES
    assert first[0]["time"] == "2026-12-04T10:00:00.000+00:00"
    assert [r["action_id"] for r in first if r["category"] == "action"] == ["prop-0123456789ab"] * 3


def test_first_start_import_runs_once(world, tmp_path):
    store, org_id = world
    path = tmp_path / "events.jsonl"
    assert audit.import_legacy_on_first_start(store, org_id, path) is False
    path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    assert audit.import_legacy_on_first_start(store, org_id, path) is True

    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": "2026-12-05T00:00:00+00:00", "incident_id": "C9", "type": "error", "data": {}}) + "\n")
    assert audit.import_legacy_on_first_start(store, org_id, path) is False
    assert len(store_audit.list_audit_events(store, org_id)) == FIXTURE_READABLE_LINES


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
@pytest.mark.parametrize("role", ["cinipal_app", None])
@pytest.mark.parametrize("statement", [
    "UPDATE audit_events SET outcome = 'applied'", "DELETE FROM audit_events", "TRUNCATE audit_events",
])
def test_postgres_refuses_changes_to_audit_rows(role, statement):
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    EventLog(store=PostgresStore(url)).add("C1", "error", {})
    with psycopg.connect(url) as conn:
        if role:
            conn.execute(f"SET ROLE {role}")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(statement)


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_event_and_audit_row_are_stored_together_or_not_at_all(monkeypatch):
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    org_id = create_org(store, f"m06-01-{uuid.uuid4()}")["org_id"]
    log = EventLog(store=store, org_id=org_id)
    monkeypatch.setattr(store_audit, "_INSERT_SQL", "INSERT INTO no_such_table VALUES (%s)")
    with pytest.raises(psycopg.Error):
        log.add("C1", "error", {})
    assert log.get("C1") == []
