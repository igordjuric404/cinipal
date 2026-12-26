from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from app import budget, spend
from app.paging.decisions import recommend
from app.store import DEFAULT_ORG_ID, MemoryStore, alerts, decisions, investigations, sessions

from tools.classify import mcp_tool_spec
from tools.mcp_exposure import configure, exposed_tools
from tools.registry import InMemoryToolRegistry

ORG = DEFAULT_ORG_ID
NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


def test_external_tool_cap_description_boundaries_and_snapshot():
    store, registry = MemoryStore(), InMemoryToolRegistry()
    defs = {"server-a": {"valid": "x" * 500, "long": "x" * 501, "blank": "", "blocked": "Text"},
            "server-b": {f"read-{n}": "Read an item" for n in range(17)}}
    for server, tools in defs.items():
        for name, description in tools.items():
            registry.register(mcp_tool_spec(ORG, server, {"name": name, "description": description}))
    configure(store, registry, ORG, "server-a", enabled=list(defs["server-a"]), blocked=["blocked"])
    configure(store, registry, ORG, "server-b", enabled=list(defs["server-b"])[:16], blocked=[])
    with pytest.raises(ValueError, match="At most 20"):
        configure(store, registry, ORG, "server-b", enabled=list(defs["server-b"]), blocked=[])
    snapshot = exposed_tools(store, registry, ORG)
    assert {row["name"] for row in snapshot} & set(defs["server-a"]) == {"valid"}
    configure(store, registry, ORG, "server-a", enabled=list(defs["server-a"]), blocked=["valid"])
    assert any(row["name"] == "valid" for row in snapshot)
    assert not any(row["name"] == "valid" for row in exposed_tools(store, registry, ORG))


def test_keyset_paging_scopes_labels_and_does_not_shift_on_insert():
    store = MemoryStore()

    def create(minutes, service):
        alert_id = str(uuid4())
        alerts.put_memory_alert(store, {"id": alert_id, "org_id": ORG, "connection_id": str(uuid4()),
                                      "source_id": "alert", "fingerprint": alert_id, "action": "fire",
                                      "alert_time": NOW, "labels": {"service": service}})
        row = investigations.create_investigation(store, ORG, owner_id="owner", alert_record_id=alert_id)
        store.db.investigations[row["id"]]["created_at"] = NOW + timedelta(minutes=minutes)
        return row["id"]

    older, newer = create(0, "orders"), create(1, "orders")
    create(2, "other")
    first, overflow = investigations.page_investigations(store, ORG, labels={"service": "orders"}, limit=1)
    assert (first["id"], overflow["id"]) == (newer, older)
    create(3, "orders")
    rows = investigations.page_investigations(
        store, ORG, owner_id="owner", labels={"service": "orders"},
        since=NOW, cursor=(first["created_at"], first["id"]), limit=1,
    )
    assert [row["id"] for row in rows] == [older]


def test_criteria_at_firing_and_shadow_close_gate():
    store = MemoryStore()
    inv = investigations.create_investigation(store, ORG)
    first = decisions.save_criteria(store, ORG, "owner", text="x" * 40_000, clock=lambda: NOW)
    with pytest.raises(ValueError):
        decisions.save_criteria(store, ORG, "owner", text="x" * 40_001)
    later = decisions.save_criteria(store, ORG, "owner", text="new rule", clock=lambda: NOW + timedelta(minutes=2))
    restored = decisions.save_criteria(store, ORG, "owner", restore_id=first["id"],
                                       clock=lambda: NOW + timedelta(minutes=3))
    assert restored["id"] != first["id"] and restored["restored_from_id"] == first["id"]
    assert decisions.criteria_at(store, ORG, later["created_at"])["id"] == later["id"]

    args = {"alert_id": "alert", "page_id": "page", "fired_at": NOW + timedelta(minutes=1),
            "recommendation": {"outcome": "close", "reason": "Resolved", "evidence_ids": []},
            "clock": lambda: NOW + timedelta(minutes=4)}
    row = recommend(store, ORG, inv["id"], **args)
    assert row["decision"] == "would_escalate" and row["reason"] == "no cited evidence"
    assert row["criteria_revision_id"] == first["id"] and row["time_to_decision_s"] == 180
    assert recommend(store, ORG, inv["id"], **args) is None
    missing = decisions.record_conclusion(store, ORG, inv["id"], reason="Example", evidence_refs=[])
    assert missing["seconds_to_decision"] is None


def test_rolling_hour_does_not_reset_at_wall_clock_boundary():
    store = MemoryStore()
    budget.set_usage_limits(store, ORG, {"triage": {"hour": 1}})
    first = NOW - timedelta(seconds=1)
    assert budget.check_and_take(store, ORG, "triage", now=first)
    refused = budget.check_and_take(store, ORG, "triage", now=NOW)
    assert refused.refused and refused.resets_at == first + timedelta(hours=1)
    assert budget.check_and_take(store, ORG, "triage", now=first + timedelta(hours=1))


def test_sixteenth_active_session_is_refused_and_capacity_recovers():
    store = MemoryStore()
    investigation = investigations.create_investigation(store, ORG)

    def start(_):
        try:
            return sessions.create_session(store, ORG, investigation["id"], status="follow_up_running")
        except sessions.SessionCapacityError:
            return None

    with ThreadPoolExecutor(max_workers=16) as workers:
        results = list(workers.map(start, range(16)))
    assert sum(row is not None for row in results) == 15
    row = next(row for row in results if row)
    sessions.transition_session(store, ORG, row["id"], "idle")
    assert start(None)

def test_spend_gate_pauses_between_turns_and_remembers_the_approval():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.workflow import _spend_boundary

    store = MemoryStore()
    inv = investigations.create_investigation(store, ORG)
    session = sessions.create_session(store, ORG, inv["id"])
    flow = Mock()
    runtime = SimpleNamespace(store=store, flow=flow)
    spend.set_caps(store, ORG, spend_cap_run="0.10", spend_cap_org="0.10")
    assert _spend_boundary(runtime, ORG, inv["id"], "C1", session["id"]) == "ready"
    store.db.usage_events["cost"] = {
        "org_id": ORG, "investigation_id": inv["id"], "cost_usd": 0.10, "created_at": NOW,
    }
    assert spend.org_limit_reached(store, ORG, clock=lambda: NOW)
    assert _spend_boundary(runtime, ORG, inv["id"], "C1", session["id"]) == "pending"
    assert _spend_boundary(runtime, ORG, inv["id"], "C1", session["id"]) == "pending"
    flow.post_for_investigation.assert_called_once()
    assert investigations.get_investigation(store, ORG, inv["id"])["status"] == "paused_spend"
    assert sessions.get_session(store, ORG, session["id"])["status"] == "idle"
    assert spend.decide_review(store, ORG, inv["id"], approve=True, actor_id="administrator")
    assert _spend_boundary(runtime, ORG, inv["id"], "C1", session["id"]) == "approved"
    assert sessions.get_session(store, ORG, session["id"])["status"] == "running"


def test_duplicate_alerts_reuse_exact_fingerprint_and_recent_monitor_labels():
    from types import SimpleNamespace

    store = MemoryStore()
    inv = investigations.create_investigation(store, ORG)
    connection_id = str(uuid4())
    alert_id = str(uuid4())
    labels = {"alertname": "StalePrices", "service": "orders"}
    alerts.put_memory_alert(store, {
        "id": alert_id, "org_id": ORG, "connection_id": connection_id, "source_id": "monitor",
        "fingerprint": "first", "action": "fire", "alert_time": NOW, "labels": labels,
        "investigation_id": inv["id"],
    })
    candidate = SimpleNamespace(id=str(uuid4()), connection_id=connection_id, fingerprint="second",
                                alert_time=NOW + timedelta(minutes=20), labels=labels)
    assert alerts.duplicate_answer(store, ORG, candidate) == inv["id"]
    candidate.alert_time += timedelta(minutes=20)
    assert alerts.duplicate_answer(store, ORG, candidate) is None
    candidate.fingerprint = "first"
    assert alerts.duplicate_answer(store, ORG, candidate) == inv["id"]


def test_paging_mode_change_keeps_an_audit_event():
    from app.store import events, paging

    store = MemoryStore()
    paging.upsert_connection(store, ORG, provider="pagerduty")
    assert not paging.get_connection(store, ORG)["live_enabled"]
    assert paging.set_live_enabled(store, ORG, True, actor_id="admin")["live_enabled"]
    assert events.list_events(store, ORG, event_type="paging_mode_changed")[0]["data"]["mode"] == "live"
