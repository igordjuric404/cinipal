"""M12-13: Activity tab filters, 90-day range validation, and CSV export (REQ-WEB-020, REQ-WF-093, REQ-GEN-005)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store import audit as store_audit
from app.store import investigations, proposals
from control import activity as activity_mod
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from fastapi.testclient import TestClient

NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)


def _settings(tmp_path) -> Settings:
    return Settings(
        public_url="http://localhost:3100",
        dev_insecure_cookies=True,
        web_dist=tmp_path / "dist",
    )


def _seed_users(auth_store: MemoryAuthStore, org_id: str) -> None:
    auth_store.set_org_sign_in(org_id, local_sign_in_enabled=True)
    auth_store.create_local_user(
        org_id,
        "admin@acme.test",
        hash_password("admin-pass-123"),
        role="admin",
    )
    auth_store.create_local_user(
        org_id,
        "member@acme.test",
        hash_password("member-pass-123"),
        role="member",
    )


def _login(app, settings: Settings, email: str, password: str) -> TestClient:
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    resp = client.post(
        "/auth/local/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 200, resp.text
    return client


def _audit_row(
    org_id: str,
    *,
    proposal_id: str,
    activity_type: str,
    when: datetime,
    requester_id: str,
    approver_id: str | None = None,
    outcome: str | None = None,
    policy_applied: str = "needs_approval",
    tool: str = "rebuild_price_cache",
    integration_key: str = "orders-sync",
    investigation_id: str | None = None,
    origin: str = "slack",
    alert_id: str = "alert-1",
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "org_id": org_id,
        "time": when,
        "category": "action",
        "activity_type": activity_type,
        "actor_type": "user",
        "actor_id": approver_id or requester_id,
        "actor_surface": "slack",
        "action_id": proposal_id,
        "tool": tool,
        "integration_key": integration_key,
        "permission": "needs_approval",
        "source_kind": "alert",
        "source_id": "C123",
        "team_id": None,
        "task_id": None,
        "credential_used": None,
        "outcome": outcome,
        "incident_id": "C123",
        "payload": {},
        "investigation_id": investigation_id or str(uuid.uuid4()),
        "requester_id": requester_id,
        "approver_id": approver_id,
        "policy_applied": policy_applied,
        "origin": origin,
        "alert_id": alert_id,
    }


def _seed_all_seven_statuses(store: MemoryStore, org_id: str, base_now: datetime = NOW) -> dict[str, str]:
    """Insert one proposal per spec status within the last 30 days, plus one 120-day-old proposal."""
    rows = [
        _audit_row(
            org_id,
            proposal_id="prop-needs-approval",
            activity_type="action_proposed",
            when=base_now - timedelta(hours=1),
            requester_id="alice@acme.test",
            approver_id=None,
            outcome=None,
            tool="restart_consumer",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-running",
            activity_type="action_approved",
            when=base_now - timedelta(hours=2),
            requester_id="alice@acme.test",
            approver_id="admin@acme.test",
            outcome=None,
            tool="rebuild_price_cache",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-executed",
            activity_type="action_executed",
            when=base_now - timedelta(days=1),
            requester_id="bob@acme.test",
            approver_id="admin@acme.test",
            outcome="applied",
            tool="rebuild_price_cache",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-failed",
            activity_type="action_executed",
            when=base_now - timedelta(days=2),
            requester_id="bob@acme.test",
            approver_id="admin@acme.test",
            outcome="unknown",
            tool="restart_consumer",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-blocked",
            activity_type="action_rejected",
            when=base_now - timedelta(days=3),
            requester_id="alice@acme.test",
            approver_id=None,
            outcome="not_applied",
            policy_applied="blocked",
            tool="disable_flag",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-dismissed",
            activity_type="action_rejected",
            when=base_now - timedelta(days=4),
            requester_id="carol@acme.test",
            approver_id="admin@acme.test",
            outcome="not_applied",
            tool="reload_signing_key",
            integration_key="payment-webhook",
        ),
        _audit_row(
            org_id,
            proposal_id="prop-expired",
            activity_type="action_expired",
            when=base_now - timedelta(days=5),
            requester_id="carol@acme.test",
            approver_id=None,
            outcome=None,
            tool="reload_signing_key",
            integration_key="payment-webhook",
        ),
        # Outside the 90-day default window.
        _audit_row(
            org_id,
            proposal_id="prop-old",
            activity_type="action_executed",
            when=base_now - timedelta(days=120),
            requester_id="alice@acme.test",
            approver_id="admin@acme.test",
            outcome="applied",
            tool="rebuild_price_cache",
        ),
    ]
    store_audit.insert_audit_events(store, rows)
    return {
        "needs_approval": "prop-needs-approval",
        "running": "prop-running",
        "executed": "prop-executed",
        "failed": "prop-failed",
        "blocked": "prop-blocked",
        "dismissed": "prop-dismissed",
        "expired": "prop-expired",
    }


def _parse_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_csv_builder_headers_and_escaping():
    rows = [
        {
            "time": "2026-12-25T10:00:00+00:00",
            "integration": 'orders, "sync"',
            "action": "rebuild_price_cache",
            "investigation_id": "inv-1",
            "requested_by": 'alice, "oncall"\nlead',
            "status": "executed",
            "approver_id": "admin@acme.test",
            "outcome": "applied",
        }
    ]
    csv_text = activity_mod.build_activity_csv(rows)
    parsed = _parse_csv(csv_text)
    assert parsed[0] == list(activity_mod.ACTIVITY_CSV_HEADERS)
    assert parsed[1] == [
        "2026-12-25T10:00:00+00:00",
        'orders, "sync"',
        "rebuild_price_cache",
        "inv-1",
        'alice, "oncall"\nlead',
        "Executed",
        "admin@acme.test",
        "applied",
    ]
    # Verify raw wire format quoted the comma and doubled the quotes.
    assert '"orders, ""sync"""' in csv_text


def test_status_mapping_covers_all_seven_spec_statuses():
    assert len(activity_mod.ACTIVITY_STATUSES) == 7
    assert activity_mod.map_to_activity_status("pending") == "needs_approval"
    assert activity_mod.map_to_activity_status("requested") == "needs_approval"
    assert activity_mod.map_to_activity_status("approved") == "running"
    assert activity_mod.map_to_activity_status("executed", outcome="applied") == "executed"
    assert activity_mod.map_to_activity_status("executed", outcome="unknown") == "failed"
    assert activity_mod.map_to_activity_status("unknown", outcome="unknown") == "failed"
    assert activity_mod.map_to_activity_status("failed", outcome="failed") == "failed"
    assert activity_mod.map_to_activity_status("rejected", policy_applied="blocked") == "blocked"
    assert activity_mod.map_to_activity_status("denied", denial_reason="missing_action_rights") == "blocked"
    assert activity_mod.map_to_activity_status("denied") == "dismissed"
    assert activity_mod.map_to_activity_status("rejected") == "dismissed"
    assert activity_mod.map_to_activity_status("expired") == "expired"
    assert activity_mod.map_to_activity_status("ended") == "expired"


def test_filter_query_for_each_status_requester_and_90_day_validation():
    store = MemoryStore()
    by_status = _seed_all_seven_statuses(store, DEFAULT_ORG_ID, NOW)

    # Default 90-day range returns all 7 recent rows and excludes the 120-day-old row.
    all_recent = activity_mod.query_activity(store, DEFAULT_ORG_ID, now=NOW)
    assert len(all_recent) == 7
    assert "prop-old" not in {r["id"] for r in all_recent}

    # Each of the 7 statuses filters to its exact row.
    for status, expected_pid in by_status.items():
        filtered = activity_mod.query_activity(store, DEFAULT_ORG_ID, status=status, now=NOW)
        assert [r["id"] for r in filtered] == [expected_pid]

    # Requester filter (case-insensitive).
    alice_rows = activity_mod.query_activity(store, DEFAULT_ORG_ID, requester="ALICE@acme.test", now=NOW)
    assert {r["id"] for r in alice_rows} == {"prop-needs-approval", "prop-running", "prop-blocked"}

    # Exact 90-day date range is valid.
    start_90 = (NOW - timedelta(days=90)).date().isoformat()
    end_today = NOW.date().isoformat()
    assert len(activity_mod.query_activity(store, DEFAULT_ORG_ID, start=start_90, end=end_today, now=NOW)) == 7
    assert len(activity_mod.query_activity(store, DEFAULT_ORG_ID, days=90, now=NOW)) == 7

    # 91-day date range is rejected.
    start_91 = (NOW - timedelta(days=91)).date().isoformat()
    with pytest.raises(ValueError, match="90 days"):
        activity_mod.query_activity(store, DEFAULT_ORG_ID, start=start_91, end=end_today, now=NOW)
    with pytest.raises(ValueError, match="90 days"):
        activity_mod.query_activity(store, DEFAULT_ORG_ID, days=91, now=NOW)
    with pytest.raises(ValueError, match="Unknown status"):
        activity_mod.query_activity(store, DEFAULT_ORG_ID, status="bogus", now=NOW)


def test_web_dismissal_records_person_and_refuses_repeat_or_missing_request(tmp_path):
    org_id = DEFAULT_ORG_ID
    store = MemoryStore()
    inv = investigations.create_investigation(store, org_id, slack_channel_id="C1")
    proposals.create_proposal(
        store, org_id, proposal_id="prop-web", investigation_id=inv["id"], slack_channel_id="C1",
        slack_ts="1.1", action="rebuild_price_cache", target="orders-sync", requested_at=NOW,
    )
    auth_store = MemoryAuthStore()
    _seed_users(auth_store, org_id)
    settings = _settings(tmp_path)
    app = create_app(settings, auth_store, org_id, clock=lambda: NOW, audit_store=store)
    path = "/api/v1/actions/approvals/prop-web/dismiss"
    member = _login(app, settings, "member@acme.test", "member-pass-123")
    assert member.post(path, headers={"X-CSRF-Token": member.cookies["cinipal_csrf"]}).status_code == 403
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")
    headers = {"X-CSRF-Token": admin.cookies["cinipal_csrf"]}
    assert admin.post(path, headers=headers).json() == {"id": "prop-web", "state": "dismissed"}
    assert admin.post(path, headers=headers).status_code == 409
    assert admin.post(path.replace("prop-web", "missing"), headers=headers).status_code == 404
    [event] = store_audit.list_audit_events(store, org_id, activity_type="action_dismissed")
    row = proposals.get_proposal(store, org_id, "prop-web")
    assert row["decided_by"] and event["actor_id"] == row["decided_by"]
    assert event["actor_surface"] == "web"
    assert admin.get("/api/v1/actions/activity?status=dismissed").json()["items"][0]["id"] == "prop-web"


def test_activity_api_admin_only_filters_range_400_and_csv_parity(tmp_path):
    audit_store = MemoryStore()
    _seed_all_seven_statuses(audit_store, DEFAULT_ORG_ID, NOW)

    auth_store = MemoryAuthStore()
    _seed_users(auth_store, DEFAULT_ORG_ID)
    settings = _settings(tmp_path)
    app = create_app(
        settings,
        auth_store,
        DEFAULT_ORG_ID,
        clock=lambda: NOW,
        audit_store=audit_store,
    )
    assert check_route_permissions(app) == []

    # Unauthenticated -> 401.
    anon = TestClient(app, base_url=settings.public_url)
    assert anon.get("/api/v1/actions/activity").status_code == 401
    assert anon.get("/api/v1/activity.csv").status_code == 401

    # Member -> 403.
    member = _login(app, settings, "member@acme.test", "member-pass-123")
    assert member.get("/api/v1/actions/activity").status_code == 403
    assert member.get("/api/v1/activity").status_code == 403
    assert member.get("/api/v1/activity.csv").status_code == 403

    # Admin -> 200.
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")

    # Over-90-day range gets 400 on both JSON and CSV endpoints.
    start_91 = (NOW - timedelta(days=91)).date().isoformat()
    end_today = NOW.date().isoformat()
    r_bad_json = admin.get(f"/api/v1/actions/activity?start={start_91}&end={end_today}")
    assert r_bad_json.status_code == 400
    assert r_bad_json.json()["error"]["code"] == "invalid_argument"

    r_bad_csv = admin.get(f"/api/v1/activity.csv?start={start_91}&end={end_today}")
    assert r_bad_csv.status_code == 400
    assert r_bad_csv.json()["error"]["code"] == "invalid_argument"

    assert admin.get("/api/v1/activity.csv?days=91").status_code == 400
    assert admin.get("/api/v1/actions/activity?status=not_a_status").status_code == 400

    # Export and tab return the exact same rows for the same filters.
    for qs in (
        "",
        "?status=executed",
        "?status=failed",
        "?requester=alice@acme.test",
        "?status=blocked&requester=alice@acme.test",
        f"?start={(NOW - timedelta(days=3)).date().isoformat()}&end={end_today}",
    ):
        tab_resp = admin.get(f"/api/v1/actions/activity{qs}")
        csv_resp = admin.get(f"/api/v1/activity.csv{qs}")
        assert tab_resp.status_code == 200
        assert csv_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        assert "utf-8" in csv_resp.headers["content-type"].lower()

        tab_items = tab_resp.json()["items"]
        parsed_csv = _parse_csv(csv_resp.text)
        assert parsed_csv[0] == list(activity_mod.ACTIVITY_CSV_HEADERS)
        data_rows = parsed_csv[1:]
        assert len(data_rows) == len(tab_items)

        for tab_row, csv_row in zip(tab_items, data_rows, strict=True):
            assert csv_row[0] == tab_row["time"]
            assert csv_row[1] == tab_row["integration"]
            assert csv_row[2] == tab_row["action"]
            assert csv_row[3] == tab_row["investigation_id"]
            assert csv_row[4] == tab_row["requested_by"]
            assert csv_row[5] == activity_mod.ACTIVITY_STATUS_LABELS[tab_row["status"]]
            assert csv_row[6] == (tab_row["approver_id"] or "")
            assert csv_row[7] == (tab_row["outcome"] or "")

    # Verify REQ-GEN-005: executed and unknown/failed rows carry approver identity and outcome.
    all_csv = _parse_csv(admin.get("/api/v1/activity.csv").text)
    rows_by_status = {row[5]: row for row in all_csv[1:]}
    assert rows_by_status["Executed"][6] == "admin@acme.test"
    assert rows_by_status["Executed"][7] == "applied"
    assert rows_by_status["Failed"][6] == "admin@acme.test"
    assert rows_by_status["Failed"][7] == "unknown"

    # Raw audit log CSV export (?source=audit) includes M12-01 fields (Approver and Outcome).
    audit_csv_resp = admin.get("/api/v1/activity.csv?source=audit&requester=bob@acme.test")
    assert audit_csv_resp.status_code == 200
    audit_parsed = _parse_csv(audit_csv_resp.text)
    assert audit_parsed[0] == list(activity_mod.AUDIT_CSV_HEADERS)
    assert len(audit_parsed[1:]) == 2
    outcomes = {row[14] for row in audit_parsed[1:]}
    approvers = {row[9] for row in audit_parsed[1:]}
    assert outcomes == {"applied", "unknown"}
    assert approvers == {"admin@acme.test"}
