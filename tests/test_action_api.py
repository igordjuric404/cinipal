"""M03-14: paged action query API, CSV export, record shape, and Activity visibility."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store import action_history
from app.store import audit as store_audit
from control import activity as activity_mod
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore
from fastapi.testclient import TestClient

NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
CSV_HEADER = "Time (UTC),Integration,Action,Investigation,Requested by,Status,Approver,Outcome"


def _settings(tmp_path) -> Settings:
    return Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path / "dist")


def _login(app, settings: Settings, email: str, password: str) -> TestClient:
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    resp = client.post(
        "/auth/local/login", json={"email": email, "password": password}, headers={"X-CSRF-Token": csrf},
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
    tool: str = "rebuild_price_cache",
    investigation_id: str | None = None,
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "org_id": org_id,
        "time": when,
        "category": "action",
        "activity_type": activity_type,
        "actor_type": "user",
        "actor_id": approver_id or requester_id,
        "actor_surface": "web",
        "action_id": proposal_id,
        "tool": tool,
        "integration_key": "orders-sync",
        "permission": "needs_approval",
        "source_kind": "alert",
        "source_id": "C123",
        "team_id": None,
        "task_id": "task-9",
        "credential_used": None,
        "outcome": outcome,
        "incident_id": "C123",
        "payload": {},
        "investigation_id": investigation_id or str(uuid.uuid4()),
        "requester_id": requester_id,
        "approver_id": approver_id,
        "policy_applied": "needs_approval",
        "origin": "web",
        "alert_id": "alert-1",
    }


def _seed(store: MemoryStore, org_id: str, requester_email: str, approver_email: str) -> None:
    rows = []
    for index in range(5):
        pid = f"prop-{index}"
        when = NOW - timedelta(hours=index + 1)
        inv = str(uuid.uuid4())
        rows.append(_audit_row(
            org_id, proposal_id=pid, activity_type="action_proposed", when=when,
            requester_id=requester_email, investigation_id=inv, tool=f"tool-{index}",
        ))
        if index == 0:
            rows.append(_audit_row(
                org_id, proposal_id=pid, activity_type="action_approved", when=when + timedelta(minutes=1),
                requester_id=requester_email, approver_id=approver_email, investigation_id=inv, tool="tool-0",
            ))
            rows.append(_audit_row(
                org_id, proposal_id=pid, activity_type="action_result", when=when + timedelta(minutes=2),
                requester_id=requester_email, approver_id=approver_email, outcome="applied",
                investigation_id=inv, tool="tool-0",
            ))
        action_history.insert(store, action_history.new_row(
            org_id, proposal_id=pid, investigation_id=inv,
            content={"args": {"service": "orders-sync"}, "target": "orders-sync"},
            reason=f"reason-{index} cache rebuild",
        ))
    store_audit.insert_audit_events(store, rows)


def _world(tmp_path):
    store = MemoryStore()
    auth = MemoryAuthStore()
    auth.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
    admin = auth.create_local_user(
        DEFAULT_ORG_ID, "admin@acme.test", hash_password("admin-pass-123"), role="admin",
    )
    member = auth.create_local_user(
        DEFAULT_ORG_ID, "member@acme.test", hash_password("member-pass-123"), role="member",
    )
    _seed(store, DEFAULT_ORG_ID, member.email, admin.email)
    settings = _settings(tmp_path)
    app = create_app(settings, auth, DEFAULT_ORG_ID, clock=lambda: NOW, audit_store=store)
    assert check_route_permissions(app) == []
    return app, settings, admin, member


def test_actions_query_filters_search_and_refuses_windows_over_90_days(tmp_path):
    app, settings, _admin, member = _world(tmp_path)
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")

    listed = admin.get("/api/v1/actions")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert [row["id"] for row in body["items"]] == [f"prop-{i}" for i in range(5)]
    assert body["next_cursor"] is None

    by_status = admin.get("/api/v1/actions", params={"status": "executed"})
    assert [row["id"] for row in by_status.json()["items"]] == ["prop-0"]

    by_requester = admin.get("/api/v1/actions", params={"requester": member.email})
    assert len(by_requester.json()["items"]) == 5

    searched = admin.get("/api/v1/actions", params={"q": "reason-3"})
    assert [row["id"] for row in searched.json()["items"]] == ["prop-3"]

    too_wide = admin.get("/api/v1/actions", params={"from": "2026-01-01", "to": "2026-05-01"})
    assert too_wide.status_code == 400
    assert "90 days" in too_wide.text


def test_csv_export_matches_json_rows_and_golden_header(tmp_path):
    app, settings, _admin, _member = _world(tmp_path)
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")
    json_rows = activity_mod.follow_action_pages(
        lambda cursor: admin.get("/api/v1/actions", params={"limit": 2, "cursor": cursor} if cursor else {"limit": 2}).json()
    )
    csv_resp = admin.get("/api/v1/actions", params={"format": "csv"})
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    text = csv_resp.text
    assert text.splitlines()[0] == CSV_HEADER
    parsed = list(csv.DictReader(io.StringIO(text)))
    assert [row["Action"] for row in parsed] == [item["action"] for item in json_rows]
    assert [row["Requested by"] for row in parsed] == [item["requested_by"] for item in json_rows]


def test_action_record_shows_what_why_who_result_and_source(tmp_path):
    app, settings, admin_user, member = _world(tmp_path)
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")
    record = admin.get("/api/v1/actions/prop-0")
    assert record.status_code == 200, record.text
    body = record.json()
    assert body["action_id"] == "prop-0"
    assert body["what"]["tool"] == "tool-0"
    assert body["what"]["target"] == "orders-sync"
    assert body["what"]["args"] == {"service": "orders-sync"}
    assert body["why"]["reason"] == "reason-0 cache rebuild"
    assert body["why"]["source"] == "web"
    assert body["who"]["requester"] == member.email
    assert body["who"]["approver"] == admin_user.email
    assert body["result"]["outcome"] == "applied"
    assert body["source"]["investigation_id"]
    assert body["source"]["task_id"] == "task-9"


def test_short_page_client_follows_next_cursor_until_null():
    pages = {
        None: {"items": [{"id": "a"}], "next_cursor": "c1"},
        "c1": {"items": [{"id": "b"}, {"id": "c"}], "next_cursor": "c2"},
        "c2": {"items": [{"id": "d"}], "next_cursor": None},
    }

    def fetch(cursor):
        return pages[cursor]

    assert [row["id"] for row in activity_mod.follow_action_pages(fetch)] == ["a", "b", "c", "d"]


def test_requester_and_approver_see_the_same_action_id(tmp_path):
    app, settings, _admin, _member = _world(tmp_path)
    member = _login(app, settings, "member@acme.test", "member-pass-123")
    admin = _login(app, settings, "admin@acme.test", "admin-pass-123")

    member_rows = member.get("/api/v1/approvals/activity")
    admin_rows = admin.get("/api/v1/approvals/activity")
    assert member_rows.status_code == 200, member_rows.text
    assert admin_rows.status_code == 200, admin_rows.text
    member_ids = {row["id"] for row in member_rows.json()["items"]}
    admin_ids = {row["id"] for row in admin_rows.json()["items"]}
    assert "prop-0" in member_ids
    assert "prop-0" in admin_ids
    assert member.get("/api/v1/actions").status_code == 403
