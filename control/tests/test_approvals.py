from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.actions import APPROVAL_TTL
from app.actor import ActorResult
from app.approvals_api import router as connector_router
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals, write_access
from app.store.db import now_utc
from control.api import approvals
from control.app import create_app
from control.settings import Settings
from control.store import MemoryAuthStore

ORG = DEFAULT_ORG_ID
PATH = "/api/v1/approvals"
KEY = "test-service-key"


@pytest.fixture
def endpoints(tmp_path, monkeypatch):
    database = MemoryStore(MemoryDatabase())
    write_access.set_write_access(database, ORG, True, actor_id="test-admin")
    write_access.set_action_allowed(database, ORG, "restart_worker_pool", True, actor_id="test-admin")
    authentication = MemoryAuthStore()
    member = authentication.create_local_user(ORG, "member@example.test", "unused", role="member")
    admin = authentication.create_local_user(ORG, "admin@example.test", "unused", role="admin")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, connector_service_key=KEY)
    app = create_app(settings, authentication, ORG, audit_store=database)
    client = TestClient(app, base_url=settings.public_url)
    client.cookies.set("cinipal_csrf", "test-csrf")

    flow = Flow(MagicMock(), "U_BOT", "B_BOT", EventLog(str(tmp_path / "events"), store=database, org_id=ORG),
                store=database, org_id=ORG)
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    monkeypatch.setattr(flow, "start", lambda target, *args: target(*args))

    def actor_for(store, org_id, user_id):
        role = "admin" if user_id == admin.id else "member"
        return ActorResult(mapped=True, is_bot=False, user_id=user_id, org_id=org_id, role=role, can_approve=True)

    monkeypatch.setattr("app.approvals_api.org_approval_actor", actor_for)
    monkeypatch.setenv("CINIPAL_CONNECTOR_SERVICE_KEY", KEY)
    connector = FastAPI()
    connector.include_router(connector_router(flow))
    internal = TestClient(connector)
    forwarded = []

    def forward(key, request_id, action, payload):
        forwarded.append((request_id, action, payload))
        response = internal.post(f"/internal/approvals/{request_id}/{action}", json=payload,
                                 headers={"Authorization": f"Bearer {key}"})
        assert response.status_code == 200
        return response.json()

    def sign_in(user):
        token = app.state.sessions.start(user, auth_method="local")
        client.cookies.set("cinipal_session", token)
        return client

    monkeypatch.setattr(approvals, "_notify_connector", forward)
    return client, internal, database, execute, member, admin, sign_in, forwarded


@pytest.mark.parametrize(("action", "state"), [
    ("approve", "approved"), ("reject", "rejected"), ("dismiss", "dismissed"),
])
def test_user_can_list_and_decide_shared_request(endpoints, action, state):
    client, _internal, database, execute, member, admin, sign_in, _forwarded = endpoints
    user = admin if action == "approve" else member
    sign_in(user)
    inv = investigations.create_investigation(database, ORG, slack_channel_id="C1")
    request = {
        "id": "p1", "tool_id": "restart_worker_pool", "action": "restart_worker_pool",
        "target": "orders-sync", "params": {"pool": "orders-main"}, "reason": "Workers are stalled",
    }
    proposals.create_proposal(database, ORG, investigation_id=inv["id"], slack_channel_id="C1", slack_ts="1.2",
                              proposal_id=request["id"], **{k: v for k, v in request.items() if k != "id"})
    assert client.get(PATH).json() == {"items": [request]}
    assert client.post(f"{PATH}/p1/{action}").status_code == 403
    headers = {"X-CSRF-Token": "test-csrf"}
    response = client.post(f"{PATH}/p1/{action}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"state": state}
    assert client.get(PATH).json() == {"items": []}
    row = proposals.get_proposal(database, ORG, "p1")
    assert (row["state"], row["decided_by"]) == ("running" if action == "approve" else state, user.id)
    if action == "approve":
        assert row["approved_by_user_id"] == user.id
    assert client.post(f"{PATH}/p1/{action}", headers=headers).status_code == 409
    assert execute.call_count == int(action == "approve")


def test_member_lacking_write_action_rights_cannot_approve(endpoints):
    client, _internal, database, execute, member, _admin, sign_in, forwarded = endpoints
    sign_in(member)
    inv = investigations.create_investigation(database, ORG, slack_channel_id="C1")
    proposals.create_proposal(database, ORG, investigation_id=inv["id"], slack_channel_id="C1", slack_ts="1.2",
                              proposal_id="p-member", tool_id="restart_worker_pool", action="restart_worker_pool",
                              target="orders-sync", params={"pool": "orders-main"}, reason="Workers are stalled")

    response = client.post(f"{PATH}/p-member/approve", headers={"X-CSRF-Token": "test-csrf"})

    assert response.status_code == 403
    assert "missing_action_rights" in response.json()["error"]["message"]
    row = proposals.get_proposal(database, ORG, "p-member")
    assert row["state"] == "needs_approval"
    assert row["approval_denied_reason"] == "missing_action_rights"
    assert row["approved_by_user_id"] is None
    assert forwarded == []
    execute.assert_not_called()


def test_expired_request_is_hidden_and_cannot_be_approved(endpoints):
    client, _internal, database, execute, _member, admin, sign_in, _forwarded = endpoints
    sign_in(admin)
    inv = investigations.create_investigation(database, ORG, slack_channel_id="C1")
    proposals.create_proposal(
        database, ORG, investigation_id=inv["id"], slack_channel_id="C1", slack_ts="1.2",
        proposal_id="overdue", action="restart_worker_pool", target="orders-sync",
        requested_at=now_utc() - timedelta(seconds=APPROVAL_TTL),
    )
    assert client.get(PATH).json() == {"items": []}
    response = client.post(f"{PATH}/overdue/approve", headers={"X-CSRF-Token": "test-csrf"})
    assert response.status_code == 409
    assert "has expired" in response.json()["error"]["message"]
    assert proposals.get_proposal(database, ORG, "overdue")["state"] == "expired"
    execute.assert_not_called()


def test_missing_request_and_unauthenticated_decisions(endpoints):
    client, internal, _database, execute, member, _admin, sign_in, _forwarded = endpoints
    sign_in(member)
    assert client.get(PATH).json() == {"items": []}
    response = client.post(f"{PATH}/missing/reject", headers={"X-CSRF-Token": "test-csrf"})
    assert response.status_code == 404
    client.cookies.clear()
    assert client.get(PATH).status_code == 401
    assert internal.post("/internal/approvals/missing/reject", json={
        "org_id": ORG, "user_id": member.id, "source": "web",
    }).status_code == 401
    execute.assert_not_called()
