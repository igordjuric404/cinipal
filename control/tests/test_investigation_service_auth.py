from unittest.mock import MagicMock

import httpx
from fastapi.testclient import TestClient

from app import main as connector
from app.actor import ActorResult
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, sessions
from control.api import investigations as web
from control.app import create_app
from control.settings import Settings
from control.store import MemoryAuthStore


def test_investigation_requests_require_an_authenticated_service_and_use_the_signed_in_user(monkeypatch, tmp_path):
    key = "test-connector-service-key"
    org_id = DEFAULT_ORG_ID
    accounts = MemoryAuthStore()
    owner = accounts.create_local_user(org_id, "owner@example.test", "unused", role="member")
    other = accounts.create_local_user(org_id, "other@example.test", "unused", role="member")
    store = MemoryStore()
    inv = investigations.create_investigation(
        store, org_id, owner_id=owner.id, starter_id=owner.id, origin="web", trigger_class="human", trigger_source="web",
    )
    monkeypatch.setenv("CINIPAL_CONNECTOR_SERVICE_KEY", key)
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test-token")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))
    monkeypatch.setattr(connector, "App", MagicMock())
    monkeypatch.setattr(connector, "SocketModeHandler", MagicMock())

    def resolve_actor(db, org, actor_id):
        assert db is store
        account = accounts.get_user(org, actor_id)
        return ActorResult(
            mapped=account is not None, is_bot=False, user_id=actor_id, role=account.role if account else None,
        )

    monkeypatch.setattr(connector, "org_approval_actor", resolve_actor)
    monkeypatch.setattr(connector.Flow, "run_agent", lambda *args, **kwargs: {"result": {"answer": "A deployment changed."}})
    _, api, _ = connector.build({"user_id": "U_BOT"}, store=store)
    internal = TestClient(api)
    route = f"/api/v1/investigations/{inv['id']}"
    assert internal.post(f"{route}/stop", json={"actor_id": owner.id}).status_code == 401
    assert internal.get("/tasks").status_code == 401

    def forward(url, *, json, headers, **_options):
        request = httpx.Request("POST", url)
        assert headers["Authorization"] == f"Bearer {key}"
        response = internal.post(request.url.path, json=json, headers=headers)
        return httpx.Response(response.status_code, content=response.content, request=request)

    monkeypatch.setattr(web.httpx, "post", forward)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, connector_service_key=key)
    app = create_app(settings, accounts, org_id, audit_store=store)
    client = TestClient(app, base_url=settings.public_url)
    client.cookies.set("cinipal_csrf", "test-csrf")
    headers = {"Origin": settings.public_url, "X-CSRF-Token": "test-csrf"}
    client.cookies.set("cinipal_session", app.state.sessions.start(other, auth_method="local"))
    assert client.post(f"{route}/stop", headers=headers).status_code == 403
    client.cookies.set("cinipal_session", app.state.sessions.start(owner, auth_method="local"))
    detail = client.get(route).json()
    assert detail["source"] == "manual"
    assert detail["followups_available"] is False
    sessions.create_session(store, org_id, inv["id"], agent_session_id="retained-session", status="idle")
    assert client.get(route).json()["followups_available"] is True
    response = client.post(f"{route}/followups", headers=headers, json={"question": "What changed?"})
    assert response.status_code == 201
    assert response.json()["asked_by"] == owner.id
    assert client.get(route).json()["followups"][0]["answer"] == "A deployment changed."
