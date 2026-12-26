"""Unit tests for M05-03 alert filters, wildcard channel matching, and `/rca`."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID
from app.eventlog import EventLog
from app.flow import Flow, parse_rca_command
from app.store import MemoryStore
from app.store import alerts as connector_alerts
from app.store import events as store_events
from app.store import investigations as store_investigations
from common.alert_filters import channel_pattern_matches, filter_matches, wildcard_to_regex
from control.app import create_app
from control.ingest.filters import evaluate_alert_filters
from control.ingest.store import MemoryAlertStore, generate_ingest_token, hash_ingest_token
from control.settings import Settings
from control.store import MemoryAuthStore

ROOT = Path(__file__).resolve().parent.parent


def test_migration_0503_schema() -> None:
    sql = (ROOT / "db" / "migrations" / "0503_alert_filters.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    assert "create table if not exists alert_filters" in lowered
    assert "position integer not null" in lowered
    assert "match jsonb not null" in lowered
    assert "auto_investigate boolean not null" in lowered
    assert "slack_channel_pattern text not null" in lowered
    assert "add column if not exists investigable boolean not null default false" in lowered


def test_wildcard_channel_patterns_escape_regex_characters() -> None:
    assert channel_pattern_matches("inc-*", "inc-0001-stalePrices")
    assert channel_pattern_matches("ops-?-alerts", "ops-a-alerts")
    assert not channel_pattern_matches("ops-?-alerts", "ops-ab-alerts")
    assert channel_pattern_matches("inc-+.x*", "inc-+.x-prod")
    assert not channel_pattern_matches("inc-+.x*", "inc-aaax-prod")
    assert wildcard_to_regex("a+b") == "^a\\+b$"


def test_filter_match_labels_name_severity_and_source() -> None:
    labels = {"alertname": "StalePrices", "service": "orders-sync", "severity": "critical"}
    assert filter_matches(
        {"labels": {"service": "orders-sync"}, "name": "StalePrices", "severity": "critical", "source": "grafana"},
        labels=labels,
        source="grafana",
    )
    assert not filter_matches({"labels": {"service": "other"}}, labels=labels, source="grafana")
    assert filter_matches({"severity": ["warning", "critical"]}, labels=labels, source="grafana")
    assert filter_matches({}, labels=labels, source="grafana")

    store = MemoryAlertStore()
    conn = store.create_connection(
        DEFAULT_ORG_ID,
        name="source-fallback",
        kind="grafana",
        token_hash=hash_ingest_token("tok"),
    )
    filt = store.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn.id,
        match={"source": "grafana"},
        auto_investigate=True,
    )
    decision = evaluate_alert_filters([filt], conn, labels=labels)
    assert decision.filter is not None and decision.filter.id == filt.id


def test_filter_order_default_and_investigable_rules() -> None:
    store = MemoryAlertStore()
    conn = store.create_connection(DEFAULT_ORG_ID, name="rules", token_hash=hash_ingest_token("tok"))
    labels = {"alertname": "StalePrices", "service": "orders-sync", "severity": "critical"}

    default_decision = evaluate_alert_filters([], conn, labels=labels)
    assert default_decision.defaulted is True
    assert default_decision.auto_investigate is True
    assert default_decision.investigable is False

    off = store.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn.id,
        position=10,
        match={"labels": {"service": "orders-sync"}},
        auto_investigate=False,
    )
    on = store.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn.id,
        position=20,
        match={},
        auto_investigate=True,
    )
    decision = evaluate_alert_filters(store.list_filters(DEFAULT_ORG_ID, conn.id), conn, labels=labels)
    assert decision.filter is not None and decision.filter.id == off.id
    assert decision.auto_investigate is False
    assert decision.investigable is True

    other = evaluate_alert_filters(
        store.list_filters(DEFAULT_ORG_ID, conn.id),
        conn,
        labels={"alertname": "Other", "service": "other"},
    )
    assert other.filter is not None and other.filter.id == on.id
    assert other.auto_investigate is True
    assert other.investigable is False

    store2 = MemoryAlertStore()
    conn2 = store2.create_connection(DEFAULT_ORG_ID, name="no-match", token_hash=hash_ingest_token("tok"))
    store2.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn2.id,
        match={"labels": {"service": "orders-sync"}},
        auto_investigate=True,
    )
    no_match = evaluate_alert_filters(
        store2.list_filters(DEFAULT_ORG_ID, conn2.id),
        conn2,
        labels={"alertname": "Other", "service": "other"},
    )
    assert no_match.matched is False
    assert no_match.auto_investigate is False
    assert no_match.investigable is True


def _make_control_client(tmp_path: Path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    auth_store = MemoryAuthStore()
    alert_store = MemoryAlertStore()
    app = create_app(settings, auth_store, DEFAULT_ORG_ID, alert_store=alert_store)
    return TestClient(app, base_url=settings.public_url), alert_store


def _post_fire(client: TestClient, conn_id: str, token: str, fingerprint: str, service: str):
    return client.post(
        f"/hooks/alerts/{conn_id}",
        json={
            "id": fingerprint,
            "fingerprint": fingerprint,
            "time": "2026-12-26T10:00:00Z",
            "action": "fire",
            "labels": {"alertname": "FilteredAlert", "service": service, "severity": "critical"},
        },
        headers={"Authorization": f"Bearer {token}"},
    )


def test_ingestion_filter_off_and_no_match_are_stored_investigable(tmp_path: Path) -> None:
    client, store = _make_control_client(tmp_path)
    token = generate_ingest_token()
    conn = store.create_connection(DEFAULT_ORG_ID, name="filtered", token_hash=hash_ingest_token(token))
    store.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn.id,
        match={"labels": {"service": "orders-sync"}},
        auto_investigate=False,
    )

    off_resp = _post_fire(client, conn.id, token, "fp-off", "orders-sync")
    assert off_resp.status_code == 200
    off_row = off_resp.json()["alerts"][0]
    assert off_row["auto_investigate"] is False
    assert off_row["filter_matched"] is True
    assert off_row["investigable"] is True
    assert off_row["investigation_id"] is None

    no_match_resp = _post_fire(client, conn.id, token, "fp-none", "other-service")
    no_match_row = no_match_resp.json()["alerts"][0]
    assert no_match_row["auto_investigate"] is False
    assert no_match_row["filter_matched"] is False
    assert no_match_row["investigable"] is True
    assert no_match_row["investigation_id"] is None

    stored = {row.fingerprint: row for row in store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)}
    assert stored["fp-off"].investigable is True
    assert stored["fp-none"].investigable is True


def test_ingestion_matching_auto_filter_creates_investigation(tmp_path: Path) -> None:
    client, store = _make_control_client(tmp_path)
    token = generate_ingest_token()
    conn = store.create_connection(DEFAULT_ORG_ID, name="auto-filtered", token_hash=hash_ingest_token(token))
    store.create_filter(
        DEFAULT_ORG_ID,
        connection_id=conn.id,
        match={"labels": {"service": "orders-sync"}},
        auto_investigate=True,
    )

    resp = _post_fire(client, conn.id, token, "fp-auto", "orders-sync")
    row = resp.json()["alerts"][0]
    assert row["auto_investigate"] is True
    assert row["filter_matched"] is True
    assert row["investigable"] is False
    assert row["investigation_id"] is not None


def test_parse_rca_command() -> None:
    assert parse_rca_command("/rca fp-1") == "fp-1"
    assert parse_rca_command("/rca") == ""
    assert parse_rca_command("why is it down?") is None
    assert parse_rca_command("") is None


def _make_flow():
    store = MemoryStore()
    events = EventLog(store=store, org_id=DEFAULT_ORG_ID)
    client = Mock()
    client.chat_postMessage.return_value = {"ts": "20.000100"}
    client.conversations_info.return_value = {"channel": {"name": "general"}}
    flow = Flow(client, "UBOT", "BBOT", events, store=store, org_id=DEFAULT_ORG_ID)
    flow.start = Mock()
    return flow, store, events, client


def test_on_channel_created_nonmatching_records_channel_seen_without_turn() -> None:
    flow, _store, events, _client = _make_flow()
    flow.on_channel_created({"id": "C-NO", "name": "general", "creator": "U1"})
    flow.start.assert_not_called()
    rows = [ev for ev in events.get("C-NO") if ev["type"] == "channel_seen"]
    assert len(rows) == 1
    assert rows[0]["data"]["matched_pattern"] == ""


def test_on_channel_created_wildcard_pattern_starts_turn() -> None:
    flow, store, _events, _client = _make_flow()
    connector_alerts.put_memory_filter(
        store,
        {
            "org_id": DEFAULT_ORG_ID,
            "connection_id": str(uuid.uuid4()),
            "position": 1,
            "slack_channel_pattern": "ops-?-alerts",
        },
    )
    flow.on_channel_created({"id": "C-OPS", "name": "ops-a-alerts", "creator": "U1"})
    flow.start.assert_called_once()
    flow.start.reset_mock()
    flow.on_channel_created({"id": "C-OPS2", "name": "ops-ab-alerts", "creator": "U1"})
    flow.start.assert_not_called()


def test_on_channel_created_auto_join_webhook_starts_turn() -> None:
    flow, store, _events, _client = _make_flow()
    store_events.append_event(
        store,
        DEFAULT_ORG_ID,
        incident_id="C-JOIN",
        type_="channel_seen",
        data={"source": "auto_join_webhook", "channel_id": "C-JOIN"},
    )
    flow.on_channel_created({"id": "C-JOIN", "name": "general", "creator": "U1"})
    flow.start.assert_called_once()


def _seed_investigable_alert(store: MemoryStore, fingerprint: str = "fp-rca") -> dict:
    return connector_alerts.put_memory_alert(
        store,
        {
            "id": str(uuid.uuid4()),
            "org_id": DEFAULT_ORG_ID,
            "connection_id": str(uuid.uuid4()),
            "source_id": fingerprint,
            "fingerprint": fingerprint,
            "action": "fire",
            "alert_time": datetime(2026, 12, 26, 10, tzinfo=timezone.utc),
            "labels": {"alertname": "FilteredAlert", "service": "orders-sync", "severity": "critical"},
            "annotations": {"summary": "synthetic"},
            "raw": {},
            "investigable": True,
        },
    )


def _mention_event(ts: str, fingerprint: str) -> dict:
    return {
        "channel": "C-ASK",
        "ts": ts,
        "user": "U-USER",
        "text": f"<@UBOT> /rca {fingerprint}",
    }


def test_rca_non_investigable_alert_is_refused_without_a_job() -> None:
    flow, store, events, client = _make_flow()
    alert = _seed_investigable_alert(store, fingerprint="fp-auto")
    store.db.alerts[alert["id"]]["investigable"] = False

    flow.on_mention(_mention_event("101.1", alert["fingerprint"]), "test")

    flow.start.assert_not_called()
    reply = client.chat_postMessage.call_args.kwargs
    assert reply["thread_ts"] == "101.1"
    assert "no filter match" in reply["text"]
    assert any(ev["type"] == "rca_rejected" for ev in events.get("C-ASK"))


def test_post_for_investigation_reuses_the_rca_thread() -> None:
    flow, store, _events, client = _make_flow()
    alert = _seed_investigable_alert(store)
    inv = store_investigations.get_or_create_by_alert(
        store,
        DEFAULT_ORG_ID,
        alert["id"],
        slack_channel_id="C-ASK",
        thread_ts="100.1",
        origin="slack",
    )

    flow.post_for_investigation("C-ASK", inv["id"], ("root cause", []))

    posted = client.chat_postMessage.call_args.kwargs
    assert posted["channel"] == "C-ASK"
    assert posted["thread_ts"] == "100.1"
    assert posted["text"] == "root cause"


def test_rca_in_any_channel_starts_exactly_one_investigate_job() -> None:
    flow, store, _events, client = _make_flow()
    alert = _seed_investigable_alert(store)

    flow.on_mention(_mention_event("100.1", alert["fingerprint"]), "test")
    flow.on_mention(_mention_event("100.2", alert["fingerprint"]), "test")

    assert flow.start.call_count == 1
    assert flow.start.call_args.args[0] == flow.run_rca_investigation
    first_reply = client.chat_postMessage.call_args_list[0].kwargs
    assert first_reply["channel"] == "C-ASK"
    assert first_reply["thread_ts"] == "100.1"
    investigations = [row for row in store.db.investigations.values() if row["alert_record_id"] == alert["id"]]
    assert len(investigations) == 1
    assert investigations[0]["slack_channel_id"] == "C-ASK"
    assert investigations[0]["thread_ts"] == "100.1"
    assert len(store.db.sessions) == 1
    assert store.db.alerts[alert["id"]]["investigation_id"] == investigations[0]["id"]


def test_rca_non_investigable_alert_replies_no_filter_match() -> None:
    flow, store, _events, client = _make_flow()
    alert = _seed_investigable_alert(store)
    store.db.alerts[alert["id"]]["investigable"] = False

    flow.on_mention(_mention_event("100.1", alert["fingerprint"]), "test")

    flow.start.assert_not_called()
    text = client.chat_postMessage.call_args.kwargs["text"]
    assert "no filter match" in text


def test_standin_channel_decision_uses_ingest_filter_response() -> None:
    import standin.app as standin_app

    alert = {"fingerprint": "fp-1"}
    assert standin_app.should_open_incident(alert, None) is True
    assert standin_app.should_open_incident(
        alert,
        {"alerts": [{"fingerprint": "fp-1", "auto_investigate": True}]},
    ) is True
    assert standin_app.should_open_incident(
        alert,
        {"alerts": [{"fingerprint": "fp-1", "auto_investigate": False}]},
    ) is False
    assert standin_app.should_open_incident(alert, {"alerts": []}) is True
