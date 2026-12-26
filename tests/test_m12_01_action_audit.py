"""M12-01: Action audit record, tool_permissions_updated, timeout Unknown vs failed, and Action History."""

import http.client
import io
import os
import socket
import urllib.error
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from app import audit, outbound
from app import flow as flow_mod
from app.eventlog import EventLog
from conftest import enable_alert_writes, enable_fix_writes
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    action_history,
    create_org,
    investigations,
    migrate,
    proposals,
)
from app.store import audit as store_audit
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from fastapi.testclient import TestClient
from secrets_store import SecretStore
from test_outbound_audit import FakeResponse, FakeTransport, http_error

pytestmark = pytest.mark.usefixtures("approvers")

MIGRATIONS = Path(__file__).resolve().parents[1] / "db" / "migrations"
FORBIDDEN_CONTENT_COLS = {"params", "result", "reason", "content", "headers"}


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m12-01-{uuid.uuid4()}")["org_id"]


def _make_flow(store, org_id, transport, tmp_path=None):
    enable_fix_writes(store, org_id)
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}
    secrets = None if store.is_memory else SecretStore(
        EnvelopeCrypto(LocalFileKekProvider(tmp_path / "action-audit.kek"), store), store,
    )
    flow = flow_mod.Flow(slack, "UBOT", "BBOT", EventLog(store=store, org_id=org_id),
                         store=store, org_id=org_id, secret_store=secrets)
    if secrets is not None:
        connection = flow.connection_store.get_by_name(org_id, "orders-sync")
        flow.connection_store.set_access_level(org_id, connection.id, "read_write")
        flow.connection_store.record_health(org_id, connection.id, ok=True, status="healthy",
                                            detail_redacted="fixture ready", latency_ms=0)
        secrets.put(org_id, connection.id, "write", b"synthetic-action-audit-token")
        tool = flow._resolve_tool_for_plan({"action": "rebuild_price_cache", "service": "orders-sync"})
        assert flow._has_write_credential(tool, connection)
    flow.outbound = outbound.OutboundClient(store, org_id, transport=transport)
    flow.agent_turn = MagicMock(return_value={"result": {"recovered": True}})
    flow._wait_for_alert_stopped = MagicMock(return_value=False)
    return flow, slack


def _seed_pending_proposal(store, org_id, *, trigger_class="auto", trigger_source="alert", starter_id=None, origin="slack", alert_record_id="alert-42"):
    if alert_record_id:
        enable_alert_writes(store, org_id, alert_record_id)
    channel = f"C{uuid.uuid4().hex[:8]}"
    proposal_id = f"prop-{uuid.uuid4().hex[:12]}"
    inv = investigations.create_investigation(
        store,
        org_id,
        slack_channel_id=channel,
        trigger_class=trigger_class,
        trigger_source=trigger_source,
        starter_id=starter_id,
        origin=origin,
        alert_record_id=alert_record_id,
    )
    fix = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {"k": "v"}, "reason": "stale"}
    proposals.create_proposal(
        store, org_id, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id=channel, slack_ts="1.1",
        action=fix["action"], target=fix["target"], params=fix["params"], reason=fix["reason"],
    )
    return channel, proposal_id, inv


def test_every_action_state_change_writes_m12_01_audit_fields(world):
    store, org_id = world
    channel, pid, inv = _seed_pending_proposal(store, org_id, alert_record_id="alert-99")
    log = EventLog(store=store, org_id=org_id)

    base = {
        "proposal_id": pid,
        "action": "rebuild_price_cache",
        "target": "orders-sync",
        "requester_id": "U_REQ",
        "policy_applied": "none",
        "origin": "slack",
        "alert_id": "alert-99",
        "permission": "needs_approval",
    }
    log.add(channel, "fix_proposed", base, investigation_id=inv["id"])
    log.add(channel, "fix_approved", {**base, "user_id": "U_APP", "approver_id": "U_APP"}, investigation_id=inv["id"])
    log.add(channel, "fix_denied", {**base, "user_id": "U_APP", "approver_id": "U_APP"}, investigation_id=inv["id"])
    log.add(
        channel,
        "fix_executed",
        {**base, "approver_id": "U_APP", "credential_used": "orders_sync_internal", "http_status": 200},
        investigation_id=inv["id"],
    )
    log.add(
        channel,
        "fix_failed",
        {**base, "approver_id": "U_APP", "credential_used": "orders_sync_internal"},
        investigation_id=inv["id"],
    )
    log.add(
        channel,
        "fix_unknown",
        {**base, "approver_id": "U_APP", "credential_used": "orders_sync_internal"},
        investigation_id=inv["id"],
    )

    rows = store_audit.list_audit_events(store, org_id, action_id=pid)
    by_act = {r["activity_type"]: r for r in rows}
    assert set(by_act) == {
        "action_requested", "action_approved", "action_rejected",
        "action_result", "action_failed", "action_unknown",
    }

    for act, row in by_act.items():
        # REQ-API-043 required fields
        assert row["event_id"] and row["time"] and row["category"] == "action"
        assert row["activity_type"] == act and row["actor"]
        assert row["action_id"] == pid and row["proposal_id"] == pid
        assert row["tool"] == "rebuild_price_cache"
        assert row["permission"] == "needs_approval"
        # REQ-WF-092 / REQ-ADM-013 required fields
        assert row["requester_id"] == "U_REQ"
        assert row["policy_applied"] == "none"
        assert row["origin"] == "slack"
        assert row["alert_id"] == "alert-99"
        assert row["investigation_id"] == inv["id"]

    assert by_act["action_requested"]["approver_id"] is None
    assert by_act["action_approved"]["approver_id"] == "U_APP"
    assert by_act["action_approved"]["actor"] == "U_APP"
    assert by_act["action_rejected"]["outcome"] == "not_applied"
    assert by_act["action_result"]["outcome"] == "applied"
    assert by_act["action_result"]["credential_used"] == "orders_sync_internal"
    assert by_act["action_failed"]["outcome"] == "failed"
    assert by_act["action_unknown"]["outcome"] == "unknown"


@pytest.mark.parametrize("origin", ["slack", "web", "api", "mcp"])
def test_valid_origins_accepted_and_invalid_origin_rejected(origin):
    ev = audit.AuditEvent(
        org_id=DEFAULT_ORG_ID,
        category="action",
        activity_type="action_proposed",
        actor_type="agent",
        origin=origin,
    )
    assert ev.origin == origin
    assert ev.actor == "agent"
    with pytest.raises(ValueError, match="origin"):
        audit.AuditEvent(
            org_id=DEFAULT_ORG_ID,
            category="action",
            activity_type="action_proposed",
            actor_type="agent",
            origin="email",
        )


def test_tool_permissions_updated_emits_one_pair_per_changed_field_only(world):
    store, org_id = world
    before = {"mode": "needs_approval", "max_calls": 5, "enabled": True}
    after = {"mode": "blocked", "max_calls": 5, "enabled": False}
    changes = audit.diff_tool_permissions(before, after)
    assert changes == [
        {"field": "enabled", "from": True, "to": False},
        {"field": "mode", "from": "needs_approval", "to": "blocked"},
    ]

    row = audit.record_tool_permissions_updated(
        store,
        org_id,
        actor_id="user-admin-1",
        changes=[
            *changes,
            {"field": "max_calls", "from": 5, "to": 5},  # unchanged: must be omitted
        ],
        tool="rebuild_price_cache",
        integration_key="orders-sync",
        origin="web",
    )
    assert row is not None
    [stored] = store_audit.list_audit_events(store, org_id, activity_type="tool_permissions_updated")
    assert stored["category"] == "policy"
    assert stored["actor"] == "user-admin-1"
    assert stored["actor_id"] == "user-admin-1"
    assert stored["origin"] == "web"
    assert stored["tool"] == "rebuild_price_cache"
    assert stored["payload"]["changes"] == [
        {"field": "enabled", "from": True, "to": False},
        {"field": "mode", "from": "needs_approval", "to": "blocked"},
    ]

    # Unchanged permissions produce None and write no audit row.
    unchanged = audit.record_tool_permissions_updated(
        store, org_id, actor_id="user-admin-1", changes=[{"field": "mode", "from": "blocked", "to": "blocked"}],
    )
    assert unchanged is None
    assert len(store_audit.list_audit_events(store, org_id, activity_type="tool_permissions_updated")) == 1


@pytest.mark.parametrize(
    ("exc", "expected_outcome", "expected_activity"),
    [
        (socket.timeout("timed out"), "unknown", "action_failed"),
        (urllib.error.URLError(socket.timeout("read timed out")), "unknown", "action_failed"),
        (http.client.RemoteDisconnected("remote closed"), "unknown", "action_failed"),
        (ConnectionRefusedError(111, "Connection refused"), "failed", "action_failed"),
        (urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")), "failed", "action_failed"),
    ],
)
def test_execute_splits_timeout_unknown_vs_connection_refused_failed_without_retry(
    world, exc, expected_outcome, expected_activity, tmp_path
):
    store, org_id = world
    transport = FakeTransport(exc)
    flow, slack = _make_flow(store, org_id, transport, tmp_path)
    channel, pid, inv = _seed_pending_proposal(store, org_id)

    flow.on_click({"actions": [{"value": pid}], "user": {"id": "U_APPROVER"}}, approve=True)

    # Exactly one HTTP call; never retried (REQ-WF-095).
    assert len(transport.requests) == 1
    assert proposals.get_proposal(store, org_id, pid)["state"] == "failed"

    rows = store_audit.list_audit_events(store, org_id, action_id=pid)
    action_rows = [r for r in rows if r["category"] == "action"]
    assert [r["activity_type"] for r in action_rows] == ["action_approved", "action_started", expected_activity]
    assert action_rows[-1]["outcome"] == ("not_applied" if expected_outcome == "failed" else expected_outcome)
    assert action_rows[-1]["approver_id"] == "U_APPROVER"
    assert action_rows[-1]["requester_id"] == "agent"
    assert action_rows[-1]["policy_applied"] == "none"

    if expected_outcome == "unknown":
        posted_texts = " ".join(str(call) for call in slack.chat_postMessage.call_args_list)
        assert "Unknown" in posted_texts
        assert "orders-sync" in posted_texts


@pytest.mark.parametrize(("status", "expected_outcome"), [(200, "applied"), (400, "not_applied"), (500, "unknown")])
def test_execute_http_status_outcomes(status, expected_outcome):
    store = MemoryStore()
    if status == 200:
        resp = FakeResponse(status, b'{"result":"applied"}')
    elif status == 400:
        resp = urllib.error.HTTPError("http://orders-sync:8080", status, "rejected", {}, io.BytesIO(
            b'{"result":"not_applied"}',
        ))
    else:
        resp = http_error(status)
    transport = FakeTransport(resp)
    flow, _ = _make_flow(store, DEFAULT_ORG_ID, transport)
    _, pid, _ = _seed_pending_proposal(store, DEFAULT_ORG_ID)

    flow.on_click({"actions": [{"value": pid}], "user": {"id": "U1"}}, approve=True)

    assert len(transport.requests) == 1
    rows = store_audit.list_audit_events(
        store, DEFAULT_ORG_ID, action_id=pid, activity_type="action_result" if status == 200 else "action_failed",
    )
    assert len(rows) == 1
    assert rows[0]["outcome"] == expected_outcome
    assert rows[0]["credential_used"] == "orders_sync_internal"


def test_action_history_groups_by_proposal_id(world, tmp_path):
    store, org_id = world
    transport_ok = FakeTransport(FakeResponse(200, b'{"result":"applied"}'))
    flow_ok, _ = _make_flow(store, org_id, transport_ok, tmp_path)
    c1, p1, inv1 = _seed_pending_proposal(
        store, org_id, trigger_class="human", trigger_source="slack_mention", starter_id="U_STARTER", alert_record_id=None
    )
    flow_ok.events.add(c1, "fix_proposed", {
        **flow_ok._action_audit_context(c1, inv1["id"]),
        "proposal_id": p1, "action": "rebuild_price_cache", "target": "orders-sync",
    }, investigation_id=inv1["id"])
    flow_ok.on_click({"actions": [{"value": p1}], "user": {"id": "U_ADMIN"}}, approve=True)

    transport_to = FakeTransport(socket.timeout("timed out"))
    flow_to, _ = _make_flow(store, org_id, transport_to, tmp_path)
    c2, p2, inv2 = _seed_pending_proposal(store, org_id, alert_record_id="alert-77")
    flow_to.on_click({"actions": [{"value": p2}], "user": {"id": "U_ADMIN2"}}, approve=True)

    grouped = action_history.list_action_history_grouped(store, org_id)
    by_pid = {item["proposal_id"]: item for item in grouped}
    assert set(by_pid) == {p1, p2}

    first = by_pid[p1]
    assert first["status"] == "executed"
    assert first["requester_id"] == "U_STARTER"
    assert first["approver_id"] == "U_ADMIN"
    assert first["policy_applied"] == "none"
    assert first["origin"] == "slack"
    assert first["outcome"] == "applied"
    assert [e["activity_type"] for e in first["audit_events"] if e["category"] == "action"] == [
        "action_requested", "action_approved", "action_started", "action_result",
    ]
    assert len(first["history_entries"]) == 1

    second = by_pid[p2]
    assert second["status"] == "unknown"
    assert second["requester_id"] == "agent"
    assert second["approver_id"] == "U_ADMIN2"
    assert second["alert_id"] == "alert-77"
    assert second["outcome"] == "unknown"
    assert action_history.get_action_history_entry(store, org_id, p2)["status"] == "unknown"
    assert action_history.get_action_history_entry(store, org_id, "prop-missing") is None


def test_action_history_api_is_admin_only(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    auth_store = MemoryAuthStore()
    audit_store = MemoryStore()
    org_id = DEFAULT_ORG_ID
    auth_store.set_org_sign_in(org_id, local_sign_in_enabled=True)

    auth_store.create_local_user(org_id, "admin@example.com", hash_password("admin-pass-1234"), role="admin")
    auth_store.create_local_user(org_id, "member@example.com", hash_password("member-pass-1234"), role="member")

    _, pid, _ = _seed_pending_proposal(audit_store, org_id, alert_record_id="alert-api")
    flow, _ = _make_flow(audit_store, org_id, FakeTransport(FakeResponse(200, b'{"result":"applied"}')))
    flow.on_click({"actions": [{"value": pid}], "user": {"id": "U_APPROVER"}}, approve=True)

    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth_store, org_id, audit_store=audit_store)
    assert check_route_permissions(app) == []

    def sign_in(email: str, password: str) -> TestClient:
        c = TestClient(app, base_url=settings.public_url, follow_redirects=False)
        assert c.get("/auth/providers").status_code == 200
        csrf = c.cookies.get("cinipal_csrf", "")
        r = c.post("/auth/local/login", json={"email": email, "password": password}, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200
        return c

    # Unauthenticated -> 401
    anon = TestClient(app, base_url=settings.public_url)
    assert anon.get("/api/v1/actions/history").status_code == 401
    assert anon.get("/admin/actions/history").status_code == 401

    # Member -> 403 (REQ-WF-094)
    member_client = sign_in("member@example.com", "member-pass-1234")
    assert member_client.get("/api/v1/actions/history").status_code == 403
    assert member_client.get(f"/api/v1/actions/history/{pid}").status_code == 403
    assert member_client.get("/admin/actions/history").status_code == 403

    # Admin -> 200 with grouped proposal and linked audit events
    admin_client = sign_in("admin@example.com", "admin-pass-1234")
    resp = admin_client.get("/api/v1/actions/history")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["proposal_id"] == pid
    assert body["items"][0]["status"] == "executed"
    assert body["items"][0]["approver_id"] == "U_APPROVER"

    detail = admin_client.get(f"/api/v1/actions/history/{pid}")
    assert detail.status_code == 200
    assert detail.json()["proposal_id"] == pid

    assert admin_client.get("/api/v1/actions/history/prop-nonexistent").status_code == 404


def test_migration_1201_adds_no_forbidden_content_columns():
    sql = (MIGRATIONS / "1201_action_audit_fields.sql").read_text(encoding="utf-8")
    for forbidden in FORBIDDEN_CONTENT_COLS:
        assert f"ADD COLUMN IF NOT EXISTS {forbidden}" not in sql
