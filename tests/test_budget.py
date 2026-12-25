"""Unit tests for M02-11: investigation budgets, usage settings and pre-start refusal."""

import os
import threading
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.flow as flow_module
from app import budget
from app.eventlog import EventLog
from app.flow import Flow
from app.settings import register_usage_settings_routes
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, migrate
from app.store import usage as store_usage
from conftest import ROOT

T0 = datetime(2026, 1, 5, 10, 20, tzinfo=timezone.utc)
TEST_DATABASE_URL = os.environ.get("CINIPAL_TEST_DATABASE_URL", "")


def test_migration_declares_usage_tables_and_counter_identity():
    sql = (ROOT / "db" / "migrations" / "0211_usage_budgets.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.lower().split())

    assert "create table if not exists org_settings" in compact
    assert "usage_limits jsonb not null" in compact
    assert "create table if not exists usage_budget_counters" in compact
    assert "check (\"class\" in ('triage', 'deep'))" in compact
    assert "check (\"window\" in ('hour', 'day'))" in compact
    assert "unique (org_id, \"class\", \"window\", window_start)" in compact


def test_turn_classes_match_the_ticket():
    assert budget.class_for_turn("triage") == "triage"
    for turn in ("investigate", "verify", "ask", "runbook"):
        assert budget.class_for_turn(turn) == "deep"


def test_triage_and_deep_counters_are_separate():
    store = MemoryStore()
    for _ in range(30):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", T0).allowed

    # Thirty deep investigations used the whole deep hour, but none of the triage hour.
    for _ in range(250):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "triage", T0).allowed

    counts = store_usage.counter_counts(store, DEFAULT_ORG_ID, "triage", T0)
    assert counts == {"hour": 250, "day": 250}


def test_31st_deep_investigation_in_one_hour_is_refused():
    store = MemoryStore()
    for _ in range(30):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", T0).allowed

    decision = budget.check_and_take(store, DEFAULT_ORG_ID, "deep", T0)

    assert decision.refused
    assert decision.window == "hour"
    assert decision.limit == 30
    assert decision.usage_class == "deep"
    assert store_usage.counter_counts(store, DEFAULT_ORG_ID, "deep", T0)["hour"] == 30


def test_751st_triage_investigation_in_one_day_is_refused():
    store = MemoryStore()
    # Use three full hourly windows inside one UTC day. The day limit is reached
    # before the fourth hour's per-hour limit matters.
    for hour in range(3):
        at = datetime(2026, 1, 5, hour, 15, tzinfo=timezone.utc)
        for _ in range(250):
            assert budget.check_and_take(store, DEFAULT_ORG_ID, "triage", at).allowed

    at = datetime(2026, 1, 5, 3, 15, tzinfo=timezone.utc)
    decision = budget.check_and_take(store, DEFAULT_ORG_ID, "triage", at)

    assert decision.refused
    assert decision.window == "day"
    assert decision.limit == 750
    assert store_usage.counter_counts(store, DEFAULT_ORG_ID, "triage", at)["day"] == 750


def test_new_hour_and_new_day_windows_start_empty():
    store = MemoryStore()
    for _ in range(30):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", T0).allowed

    next_hour = datetime(2026, 1, 5, 11, 0, tzinfo=timezone.utc)
    assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", next_hour).allowed
    assert store_usage.counter_counts(store, DEFAULT_ORG_ID, "deep", next_hour)["hour"] == 1

    # Fill the rest of the same UTC day deterministically: 31 used, then 30 + 30 + 9.
    for hour, count in ((12, 30), (13, 30), (14, 9)):
        at = datetime(2026, 1, 5, hour, 30, tzinfo=timezone.utc)
        for _ in range(count):
            assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", at).allowed
    decision = budget.check_and_take(store, DEFAULT_ORG_ID, "deep", datetime(2026, 1, 5, 23, 59, tzinfo=timezone.utc))
    assert decision.refused
    assert decision.window == "day"

    next_day = datetime(2026, 1, 6, 0, 0, tzinfo=timezone.utc)
    assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", next_day).allowed
    assert store_usage.counter_counts(store, DEFAULT_ORG_ID, "deep", next_day) == {"hour": 1, "day": 1}


def settings_client(store, admins=("UADMIN",)):
    api = FastAPI()
    register_usage_settings_routes(api, store, DEFAULT_ORG_ID, admin_ids=admins)
    return TestClient(api)


def test_usage_settings_get_returns_the_default_limits_for_an_admin():
    client = settings_client(MemoryStore())
    resp = client.get("/settings/usage", headers={"X-Cinipal-User-Id": "UADMIN"})

    assert resp.status_code == 200
    assert resp.json() == {
        "org_id": DEFAULT_ORG_ID,
        "triage": {"hour": 250, "day": 750},
        "deep": {"hour": 30, "day": 100},
    }


def test_non_admin_put_usage_settings_returns_403():
    store = MemoryStore()
    client = settings_client(store)
    payload = {"deep": {"hour": 1}}

    resp = client.put("/settings/usage", json=payload, headers={"X-Cinipal-User-Id": "UMEMBER"})

    assert resp.status_code == 403
    assert store_usage.get_usage_limits(store, DEFAULT_ORG_ID)["deep"]["hour"] == 30


def test_admin_put_usage_settings_merges_and_persists_limits():
    store = MemoryStore()
    client = settings_client(store)

    resp = client.put(
        "/settings/usage",
        json={"deep": {"hour": 2}, "triage": {"day": 700}},
        headers={"X-Cinipal-User-Id": "UADMIN"},
    )

    assert resp.status_code == 200
    assert resp.json()["deep"] == {"hour": 2, "day": 100}
    assert resp.json()["triage"] == {"hour": 250, "day": 700}
    assert store_usage.get_usage_limits(store, DEFAULT_ORG_ID)["deep"]["hour"] == 2

    again = client.get("/settings/usage", headers={"X-Cinipal-User-Id": "UADMIN"})
    assert again.json()["deep"]["hour"] == 2

    roundtrip = client.put("/settings/usage", json=again.json(), headers={"X-Cinipal-User-Id": "UADMIN"})
    assert roundtrip.status_code == 200
    assert roundtrip.json()["deep"]["hour"] == 2


def test_usage_settings_reject_unknown_and_non_integer_limits():
    client = settings_client(MemoryStore())
    headers = {"X-Cinipal-User-Id": "UADMIN"}

    assert client.put("/settings/usage", json={"other": {"hour": 1}}, headers=headers).status_code == 400
    assert client.put("/settings/usage", json={"deep": {"hour": 1.5}}, headers=headers).status_code == 400
    assert client.put("/settings/usage", json={"deep": {"hour": -1}}, headers=headers).status_code == 400


def make_flow(store):
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000000.000001"}
    return Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused-events.jsonl", store=store), store=store, clock=lambda: T0)


def fill_deep_hour(store, at=T0):
    for _ in range(30):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", at).allowed


def test_initial_investigate_reservation_is_not_counted_twice():
    store = MemoryStore()
    flow = make_flow(store)
    flow.wait_for_alert = lambda cid: "alert text"
    calls = []

    def fake_agent_turn(*args, **kwargs):
        calls.append((args, kwargs))
        return None

    flow.agent_turn = fake_agent_turn
    flow.run_incident("C-NORMAL", "inc-0100-test")

    assert len(calls) == 1
    assert calls[0][1]["budget_taken"] is True
    assert store_usage.counter_counts(store, DEFAULT_ORG_ID, "deep", T0)["hour"] == 1


def test_refused_investigation_does_not_call_agent_turn_and_names_hour_in_event():
    store = MemoryStore()
    fill_deep_hour(store)
    flow = make_flow(store)
    calls = []
    flow.agent_turn = lambda *args, **kwargs: calls.append((args, kwargs))

    flow.run_incident("C-REFUSED", "inc-0099-test")

    assert calls == []
    refusals = [ev for ev in flow.events.get("C-REFUSED") if ev["type"] == "investigation_refused"]
    assert len(refusals) == 1
    assert refusals[0]["data"]["window"] == "hour"
    assert refusals[0]["data"]["limit"] == 30
    assert refusals[0]["data"]["class"] == "deep"
    assert refusals[0]["data"]["turn"] == "investigate"

    posted_texts = [call.kwargs.get("text", "") for call in flow.client.chat_postMessage.call_args_list]
    assert any("Usage limit reached" in text for text in posted_texts)
    assert not any("I am on it" in text for text in posted_texts)


def test_refused_queued_turn_does_not_call_the_agent_runner(monkeypatch):
    store = MemoryStore()
    fill_deep_hour(store)
    flow = make_flow(store)
    runner = MagicMock(return_value={"type": "cinipal_result", "ok": True})
    monkeypatch.setattr(flow_module, "run_turn", runner)

    res = flow.run_agent("C-ASK", "ask", lambda: {"question": "why?"}, lambda obj, name: None)

    assert res["budget_refused"] is True
    assert res["window"] == "hour"
    runner.assert_not_called()
    refusals = [ev for ev in flow.events.get("C-ASK") if ev["type"] == "investigation_refused"]
    assert len(refusals) == 1
    assert refusals[0]["data"]["turn"] == "ask"


@pytest.mark.skipif(not TEST_DATABASE_URL, reason="set CINIPAL_TEST_DATABASE_URL for the Postgres concurrency test")
def test_postgres_check_and_take_at_the_limit_allows_exactly_one_of_two_concurrent_requests():
    migrate.apply_migrations(TEST_DATABASE_URL)
    store = PostgresStore(TEST_DATABASE_URL)
    org_id = create_org(store, f"budget-test-{uuid.uuid4().hex}")["org_id"]
    store_usage.put_usage_limits(store, org_id, {"deep": {"hour": 1, "day": 100}})

    barrier = threading.Barrier(2)
    results = []
    errors = []

    def take():
        try:
            barrier.wait(timeout=5)
            results.append(budget.check_and_take(store, org_id, "deep", T0))
        except Exception as e:  # noqa: BLE001 - the assertion below reports the original text
            errors.append(e)

    threads = [threading.Thread(target=take) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert errors == []
    assert len(results) == 2
    assert sum(1 for result in results if result.allowed) == 1
    assert sum(1 for result in results if result.refused) == 1
    refusal = next(result for result in results if result.refused)
    assert refusal.window == "hour"
    assert refusal.limit == 1
    assert store_usage.counter_counts(store, org_id, "deep", T0)["hour"] == 1
