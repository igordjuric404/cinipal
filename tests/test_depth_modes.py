"""M08-04: depth modes per filter level, turn dispatch, and metering."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import depth
from app.store import DEFAULT_ORG_ID
from app.store import alerts as store_alerts
from app.store import investigations as store_investigations
from common.alert_filters import effective_filter_mode
from control.app import create_app
from control.ingest import store as alert_repo
from control.ingest.store import FilterConflict
from control.settings import Settings
from control.store import MemoryAuthStore
from test_triage import CID, CHANNEL, make_flow, run_triage, triage_result
from test_triage_alert_filters import FILTERS, _create

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def world(tmp_path):
    now = datetime(2027, 1, 5, tzinfo=timezone.utc)
    auth = MemoryAuthStore()
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth, DEFAULT_ORG_ID, clock=lambda: now)
    store = app.state.alert_store
    token = "test-ingest"
    conn = store.create_connection(
        DEFAULT_ORG_ID, name="Grafana", kind="grafana", token_hash=alert_repo.hash_ingest_token(token),
    )

    def browser(role):
        user = auth.create_local_user(DEFAULT_ORG_ID, f"{role}@example.test", "unused", role=role)
        session = app.state.sessions.start(user, auth_method="local")
        client = TestClient(app, base_url=settings.public_url, headers={"X-CSRF-Token": "csrf-test"})
        client.cookies.set("cinipal_session", session)
        client.cookies.set("cinipal_csrf", "csrf-test")
        return client, user

    client, admin = browser("admin")
    return app, store, conn, client, admin, browser, {"Authorization": f"Bearer {token}"}, now


def test_migration_adds_mode_and_metering_columns():
    sql = (ROOT / "db" / "migrations" / "0804_alert_filter_depth_modes.sql").read_text(encoding="utf-8").lower()
    assert "add column if not exists mode text" in sql
    assert "investigation_mode" in sql
    assert "metered_as" in sql


def test_investigate_filter_defaults_to_adaptive(world):
    _, _, conn, client, _, _, _, _ = world
    row = _create(client, conn, "investigate")
    assert row["mode"] == "adaptive"
    listed = client.get(FILTERS, params={"connection_id": conn.id}).json()["filters"]
    assert listed[0]["mode"] == "adaptive"


@pytest.mark.parametrize("mode", ["triage", "adaptive", "always_deep"])
def test_investigate_filter_accepts_each_depth_mode(world, mode):
    _, _, conn, client, _, _, _, _ = world
    row = _create(client, conn, "investigate")
    patched = client.patch(f"{FILTERS}/{row['id']}", json={"mode": mode})
    assert patched.status_code == 200, patched.text
    assert patched.json()["mode"] == mode
    created = _create(client, conn, "investigate", mode=mode, name=f"Mode {mode}")
    assert created["mode"] == mode


def test_handle_pages_stores_always_deep_and_rejects_mode_changes(world):
    app, store, conn, client, admin, _, _, _ = world
    refused = client.post(FILTERS, json={
        "connection_id": conn.id, "name": "Pages", "level": "handle_pages",
        "conditions": {"name": "StalePrices"}, "mode": "triage",
    })
    assert refused.status_code == 409
    row = _create(client, conn, "handle_pages")
    assert row["mode"] == "always_deep"
    path = f"{FILTERS}/{row['id']}"
    pending = client.patch(path, json={"mode": "adaptive"})
    assert pending.status_code == 409

    from app.store import write_access
    from control.api.alert_filters import APPLY_ACTION

    audit_store = app.state.audit_store
    write_access.set_write_access(audit_store, DEFAULT_ORG_ID, True, actor_id=admin.id)
    write_access.set_alert_write_enabled(audit_store, DEFAULT_ORG_ID, conn.id, True, actor_id=admin.id)
    write_access.set_action_allowed(audit_store, DEFAULT_ORG_ID, APPLY_ACTION, True, actor_id=admin.id)
    revision = client.get(f"{path}/review").json()["revision"]
    applied = client.post(f"{path}/apply", json={"revision": revision})
    assert applied.status_code == 200, applied.text
    assert applied.json()["level"] == "handle_pages"
    assert applied.json()["mode"] == "always_deep"
    locked = client.patch(path, json={"mode": "always_deep"})
    assert locked.status_code == 409
    stored = store.get_filter(DEFAULT_ORG_ID, row["id"])
    assert stored.mode == "always_deep"


def test_store_rejects_unknown_mode(world):
    _, store, conn, _, _, _, _, _ = world
    with pytest.raises(ValueError, match="Invalid alert filter mode"):
        store.create_filter(
            DEFAULT_ORG_ID, connection_id=conn.id, name="Bad", conditions={"name": "StalePrices"},
            mode="lightning",
        )
    with pytest.raises(FilterConflict, match="no mode choice"):
        store.create_filter(
            DEFAULT_ORG_ID, connection_id=conn.id, name="Pages", conditions={"name": "StalePrices"},
            level="handle_pages", mode="adaptive",
        )


def test_dispatch_picks_prompt_and_schema_for_each_mode():
    assert depth.dispatch_for_mode("triage") == {
        "mode": "triage",
        "turn": "triage",
        "prompt": "agent/prompt-triage.md",
        "schema": "agent/schema-triage.json",
    }
    assert depth.dispatch_for_mode("adaptive")["turn"] == "triage"
    assert depth.dispatch_for_mode("adaptive")["prompt"] == "agent/prompt-triage.md"
    deep = depth.dispatch_for_mode("always_deep")
    assert deep["turn"] == "investigate"
    assert deep["prompt"] == "agent/prompt-investigate.md"
    assert deep["schema"] == "agent/schema-investigate.json"
    escalated = depth.dispatch_for_mode("adaptive", escalated=True)
    assert escalated["turn"] == "investigate"
    assert (ROOT / deep["prompt"]).is_file()
    assert (ROOT / deep["schema"]).is_file()
    investigate_prompt = (ROOT / "agent" / "prompt-investigate.md").read_text(encoding="utf-8")
    assert "You are Cinipal" in investigate_prompt


def test_metering_fields_for_triage_and_escalation():
    assert depth.metered_as_for("triage") == "triage"
    assert depth.metered_as_for("adaptive") == "triage"
    assert depth.metered_as_for("adaptive", escalated=True) == "investigation"
    assert depth.metered_as_for("always_deep") == "investigation"
    assert effective_filter_mode("handle_pages", "triage") == "always_deep"
    assert effective_filter_mode("investigate", None) == "adaptive"


def _filter_flow(tmp_path, *, mode: str, level: str = "investigate"):
    flow, slack, store = make_flow(tmp_path)
    store_alerts.put_memory_filter(store, {
        "org_id": DEFAULT_ORG_ID,
        "slack_channel_pattern": "ops-*",
        "auto_investigate": True,
        "level": level,
        "mode": mode,
    })
    return flow, slack, store


def test_triage_mode_runs_only_the_triage_turn(tmp_path):
    flow, _slack, store = _filter_flow(tmp_path, mode="triage")
    assert flow.uses_triage_for_channel(CHANNEL) is True
    inv_id = run_triage(flow)
    assert [call["turn"] for call in flow.turn_calls] == ["triage"]
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["investigation_mode"] == "triage"
    assert inv["metered_as"] == "triage"


def test_always_deep_runs_investigate_prompt_path(tmp_path):
    flow, _slack, store = _filter_flow(tmp_path, mode="always_deep")
    assert flow.uses_triage_for_channel(CHANNEL) is False
    flow.run_incident(CID, CHANNEL)
    assert [call["turn"] for call in flow.turn_calls] == ["investigate"]
    inv = next(iter(store.db.investigations.values()))
    assert inv["investigation_mode"] == "always_deep"
    assert inv["metered_as"] == "investigation"


def test_handle_pages_always_runs_deep(tmp_path):
    flow, slack, store = _filter_flow(tmp_path, mode="adaptive", level="handle_pages")
    filt = next(iter(store.db.alert_filters.values()))
    slack.conversations_history = lambda channel, limit=50: {"messages": [{
        "user": "USTANDIN",
        "text": slack.alert_text,
        "ts": "1700000000.000100",
        "blocks": [{"type": "divider", "block_id": f"cinipal_alert_filter:{filt['id']}:handle_pages"}],
    }]}
    assert flow.uses_triage_for_channel(CHANNEL) is False
    flow.run_triage_incident(CID, CHANNEL)
    assert [call["turn"] for call in flow.turn_calls] == ["investigate"]
    inv = next(iter(store.db.investigations.values()))
    assert inv["investigation_mode"] == "always_deep"
    assert inv["metered_as"] == "investigation"


def test_adaptive_without_escalation_is_metered_as_triage(tmp_path):
    flow, _slack, store = _filter_flow(tmp_path, mode="adaptive")
    inv_id = run_triage(flow)
    assert [call["turn"] for call in flow.turn_calls] == ["triage"]
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["investigation_mode"] == "adaptive"
    assert inv["metered_as"] == "triage"


def test_adaptive_escalation_is_metered_as_investigation(tmp_path):
    flow, _slack, store = _filter_flow(tmp_path, mode="adaptive")
    flow.triage_body = triage_result(outcome="deeper")
    inv_id = run_triage(flow)
    assert [call["turn"] for call in flow.turn_calls] == ["triage", "investigate"]
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["investigation_mode"] == "adaptive"
    assert inv["metered_as"] == "investigation"


def test_continue_investigation_works_for_triage_mode(tmp_path):
    flow, _slack, store = _filter_flow(tmp_path, mode="triage")
    inv_id = run_triage(flow)
    flow.on_triage_escalate_click({
        "type": "block_actions",
        "trigger_id": "click-mode",
        "channel": {"id": CID},
        "user": {"id": "U-HUMAN"},
        "actions": [{"action_id": "escalate_investigation", "value": inv_id}],
    })
    assert [call["turn"] for call in flow.turn_calls] == ["triage", "investigate"]
    inv = store_investigations.get_investigation(store, DEFAULT_ORG_ID, inv_id)
    assert inv["investigation_mode"] == "triage"
    assert inv["metered_as"] == "investigation"
