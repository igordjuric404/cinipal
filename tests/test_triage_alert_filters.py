"""M08-02 alert routing, match history and admin review."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, write_access
from app.store.alerts import put_memory_filter
from app.store.audit import list_audit_events
from fastapi.testclient import TestClient

from common.alert_filters import conditions_match
from control.api.alert_filters import APPLY_ACTION
from control.app import create_app
from control.ingest import store as alert_repo
from control.settings import Settings
from control.store import MemoryAuthStore
from standin import app as standin

ORG = DEFAULT_ORG_ID
FILTERS = "/api/v1/alert-filters"


@pytest.fixture
def world(tmp_path):
    now = datetime(2027, 1, 5, tzinfo=timezone.utc)
    auth = MemoryAuthStore()
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth, ORG, clock=lambda: now)
    store = app.state.alert_store
    token = "test-ingest"
    conn = store.create_connection(ORG, name="Grafana", kind="grafana", token_hash=alert_repo.hash_ingest_token(token))

    def browser(role):
        user = auth.create_local_user(ORG, f"{role}@example.test", "unused", role=role)
        session = app.state.sessions.start(user, auth_method="local")
        client = TestClient(app, base_url=settings.public_url, headers={"X-CSRF-Token": "csrf-test"})
        client.cookies.set("cinipal_session", session)
        client.cookies.set("cinipal_csrf", "csrf-test")
        return client, user

    client, admin = browser("admin")
    return app, store, conn, client, admin, browser, {"Authorization": f"Bearer {token}"}, now


def _create(client, conn, level="investigate", **fields):
    response = client.post(FILTERS, json={
        "connection_id": conn.id, "name": "Price alerts", "level": level,
        "conditions": {"name": "StalePrices"}, **fields,
    })
    assert response.status_code == 201, response.text
    return response.json()


def _grafana_alert(fingerprint, **fields):
    return {
        "fingerprint": fingerprint, "status": "firing", "startsAt": "2027-01-04T10:00:00Z",
        "labels": {"alertname": "StalePrices", "severity": "critical", "service": "orders-sync"},
        **fields,
    }


def test_explicit_conditions_must_match_name_labels_and_severity():
    labels = {"alertname": "StalePrices", "severity": "critical", "service": "orders-sync"}
    conditions = {"name": "StalePrices", "labels": {"service": "orders-sync"}, "severity": ["critical", "warning"]}
    assert conditions_match(conditions, labels=labels)
    for field in labels:
        assert not conditions_match(conditions, labels={**labels, field: "other"})
    for empty in ({}, {"name": None}, {"labels": {}}, {"severity": []}):
        assert not conditions_match(empty, labels=labels)


def test_live_count_counts_overlapping_matches_not_duplicates_or_events_outside_window(world, monkeypatch):
    _, store, conn, client, _, _, headers, now = world
    primary = _create(client, conn, "off", position=1)
    overlap = _create(client, conn, conditions={"severity": "critical"})
    empty = _create(client, conn, conditions={})
    when = now - timedelta(hours=24, seconds=1)
    monkeypatch.setattr(alert_repo, "_utc_now", lambda: when)

    def fire(fp):
        res = client.post(f"/hooks/alerts/{conn.id}", headers=headers, json={"alerts": [_grafana_alert(fp)]})
        assert res.status_code == 200, res.text
        return res.json()["alerts"][0]

    fire("expired")
    when = now - timedelta(hours=24)
    boundary = fire("boundary")
    assert boundary["filter_id"] == primary["id"] and boundary["dropped"] is True
    assert store.find_alert(ORG, "boundary").dropped is True
    assert fire("boundary")["duplicate"] is True
    when = now + timedelta(seconds=1)
    fire("outside")

    rows = client.get(FILTERS, params={"connection_id": conn.id}).json()["filters"]
    assert {row["id"]: row["match_count_24h"] for row in rows} == {
        primary["id"]: 1, overlap["id"]: 1, empty["id"]: 0,
    }


def test_pending_levels_preview_apply_policy_and_audit(world):
    app, store, conn, client, admin, browser, _, _ = world
    row = _create(client, conn, "handle_pages")
    assert (row["level"], row["pending_level"]) == ("investigate", "handle_pages")
    path = f"{FILTERS}/{row['id']}"
    member, _ = browser("member")
    preview = client.get(f"{path}/review").json()
    assert preview["manual_steps"] and not preview["paging_tool_changes"]
    assert member.post(f"{path}/apply", json={"revision": preview["revision"]}).status_code == 403

    def apply(preview):
        return client.post(f"{path}/apply", json={"revision": preview["revision"]})

    audit_store = app.state.audit_store
    denied = apply(preview)
    assert denied.status_code == 403 and "org_write_disabled" in denied.text
    write_access.set_write_access(audit_store, ORG, True, actor_id=admin.id)
    denied = apply(preview)
    assert denied.status_code == 403 and "connection_write_disabled" in denied.text
    write_access.set_alert_write_enabled(audit_store, ORG, conn.id, True, actor_id=admin.id)
    denied = apply(preview)
    assert denied.status_code == 403 and "action_not_allowlisted" in denied.text
    write_access.set_action_allowed(audit_store, ORG, APPLY_ACTION, True, actor_id=admin.id)
    app.state.policy_store.set_policy(ORG, APPLY_ACTION, "blocked")
    denied = apply(preview)
    assert denied.status_code == 403 and "tool_blocked" in denied.text
    assert store.get_filter(ORG, row["id"]).level == "investigate"
    app.state.policy_store.set_policy(ORG, APPLY_ACTION, "needs_approval")

    assert client.patch(path, json={"name": "Price alerts v2"}).status_code == 200
    assert apply(preview).status_code == 409
    activated = apply(client.get(f"{path}/review").json())
    assert activated.status_code == 200, activated.text
    assert (activated.json()["level"], activated.json()["pending_level"]) == ("handle_pages", None)
    assert client.delete(path).status_code == 409
    row = client.patch(path, json={"level": "off"}).json()
    assert (row["level"], row["pending_level"]) == ("handle_pages", "off")
    preview = client.get(f"{path}/review").json()
    assert any("Restore" in step for step in preview["manual_steps"])
    assert apply(preview).json()["level"] == "off"
    changed = client.patch(path, json={"level": "investigate"}).json()
    assert (changed["level"], changed["pending_level"]) == ("investigate", None)
    assert client.get(f"{path}/review").status_code == 409
    assert client.delete(path).status_code == 204
    assert client.patch(path, json={"level": "off"}).status_code == 404

    events = [
        e for e in list_audit_events(audit_store, ORG)
        if e["activity_type"].startswith("alert_filter_")
    ]
    assert all(e["actor_id"] == admin.id and e["payload"]["filter_id"] == row["id"] for e in events)
    assert sorted(e["activity_type"] for e in events) == sorted(
        ["alert_filter_created", "alert_filter_deleted"] + ["alert_filter_updated"] * 3 + ["alert_filter_applied"] * 2
    )


def test_legacy_catchall_needs_explicit_conditions_before_requesting_handle_pages(world):
    _, store, conn, client, _, _, _, _ = world
    old = store.create_filter(ORG, connection_id=conn.id, match={})
    path = f"{FILTERS}/{old.id}"
    refused = client.patch(path, json={"level": "handle_pages"})
    assert refused.status_code == 409
    assert store.get_filter(ORG, old.id).pending_level is None
    staged = client.patch(path, json={"level": "handle_pages", "conditions": {"name": "StalePrices"}})
    assert staged.status_code == 200
    assert (staged.json()["level"], staged.json()["pending_level"]) == ("investigate", "handle_pages")


@pytest.mark.parametrize("level", ["off", "investigate", "handle_pages", None])
def test_standin_routes_firing_alert_and_passes_filter_to_connector(world, tmp_path, monkeypatch, level):
    app, store, conn, client, admin, _, headers, _ = world
    row = _create(client, conn, level, slack_channel_pattern="ops-*") if level else None
    if level == "handle_pages":
        audit_store = app.state.audit_store
        write_access.set_write_access(audit_store, ORG, True, actor_id=admin.id)
        write_access.set_alert_write_enabled(audit_store, ORG, conn.id, True, actor_id=admin.id)
        write_access.set_action_allowed(audit_store, ORG, APPLY_ACTION, True, actor_id=admin.id)
        path = f"{FILTERS}/{row['id']}"
        revision = client.get(f"{path}/review").json()["revision"]
        assert client.post(f"{path}/apply", json={"revision": revision}).status_code == 200

    def forward(body):
        if not level:
            return None
        response = client.post(f"/hooks/alerts/{conn.id}", headers=headers, json=body)
        assert response.status_code == 200, response.text
        return response.json()

    monkeypatch.setattr(standin, "forward_to_control_ingest", forward)
    monkeypatch.setattr(standin, "STATE_PATH", str(tmp_path / "incidents.json"))
    monkeypatch.setattr(standin, "COUNTER_PATH", str(tmp_path / "counter.json"))
    monkeypatch.setattr(standin, "hub_channel", lambda: "C-HUB")
    monkeypatch.setenv("STANDIN_INVITE_HUMAN", "0")
    slack = Mock()
    slack.conversations_create.return_value = {"channel": {"id": "C-ALERT", "name": "inc-0101-staleprices"}}
    slack.chat_postMessage.return_value = {"ts": "10.01"}
    monkeypatch.setattr(standin, "client", slack)

    alert = _grafana_alert("fp-1")
    response = TestClient(standin.api).post("/alert", json={"alerts": [alert]})
    assert response.status_code == 200
    if level == "off":
        slack.conversations_create.assert_not_called()
        assert not standin.load() and store.find_alert(ORG, "fp-1").dropped
        return

    slack.conversations_create.assert_called_once()
    incident = standin.load()[0]
    post = {**slack.chat_postMessage.call_args_list[0].kwargs, "ts": "10.01"}
    slack.conversations_history.return_value = {"messages": [post]}
    events = EventLog(store=app.state.audit_store, org_id=ORG)
    flow = Flow(slack, "UBOT", "BBOT", events, store=app.state.audit_store, org_id=ORG)
    if row:
        put_memory_filter(flow.store, row)
    assert flow.channel_name_matches(incident["channel_name"])
    _, route = flow.wait_for_alert("C-ALERT")
    if level:
        expected = {
            "filter_id": row["id"],
            "filter_level": level,
            "deep_path": level == "handle_pages",
            "filter_mode": "always_deep" if level == "handle_pages" else "adaptive",
            "alert_message_ts": "10.01",
        }
        assert route == {**expected, "alert_record_id": store.find_alert(ORG, "fp-1").id}
        for key in ("filter_id", "filter_level", "deep_path"):
            assert incident[key] == route[key]
    else:
        assert route == {"alert_message_ts": "10.01"} and "filter_id" not in incident
