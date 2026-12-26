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
    user = authentication.create_local_user(ORG, "member@example.test", "unused")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, connector_service_key=KEY)
    app = create_app(settings, authentication, ORG, audit_store=database)
    client = TestClient(app, base_url=settings.public_url)
    token = app.state.sessions.start(user, auth_method="local")
    client.cookies.set("cinipal_session", token)
    client.cookies.set("cinipal_csrf", "test-csrf")

    flow = Flow(MagicMock(), "U_BOT", "B_BOT", EventLog(str(tmp_path / "events"), store=database, org_id=ORG),
                store=database, org_id=ORG)
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    monkeypatch.setattr(flow, "start", lambda target, *args: target(*args))
    monkeypatch.setattr("app.approvals_api.org_approval_actor", lambda store, org_id, user_id: ActorResult(
        mapped=True, is_bot=False, user_id=user_id, org_id=org_id, role="member", can_approve=True,
    ))
    monkeypatch.setenv("CINIPAL_CONNECTOR_SERVICE_KEY", KEY)
    connector = FastAPI()
    connector.include_router(connector_router(flow))
    internal = TestClient(connector)

    def forward(key, request_id, action, payload):
        response = internal.post(f"/internal/approvals/{request_id}/{action}", json=payload,
                                 headers={"Authorization": f"Bearer {key}"})
        assert response.status_code == 200
        return response.json()

    monkeypatch.setattr(approvals, "_notify_connector", forward)
    return client, internal, database, execute, user


@pytest.mark.parametrize(("action", "state"), [
    ("approve", "approved"), ("reject", "rejected"), ("dismiss", "dismissed"),
])
def test_member_can_list_and_decide_shared_request(endpoints, action, state):
    client, _internal, database, execute, user = endpoints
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
    assert client.post(f"{PATH}/p1/{action}", headers=headers).status_code == 409
    assert execute.call_count == int(action == "approve")


def test_expired_request_is_hidden_and_cannot_be_approved(endpoints):
    client, _internal, database, execute, _user = endpoints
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
    client, internal, _database, execute, user = endpoints
    assert client.get(PATH).json() == {"items": []}
    response = client.post(f"{PATH}/missing/reject", headers={"X-CSRF-Token": "test-csrf"})
    assert response.status_code == 404
    client.cookies.clear()
    assert client.get(PATH).status_code == 401
    assert internal.post("/internal/approvals/missing/reject", json={
        "org_id": ORG, "user_id": user.id, "source": "web",
    }).status_code == 401
    execute.assert_not_called()
