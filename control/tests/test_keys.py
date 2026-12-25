"""M04-03 integration tests: create, use, and revoke personal and MCP keys, including racing revocation."""

import logging
import threading
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import APIRouter, Depends, Request
from fastapi.testclient import TestClient

from control.app import create_app
from control.authz import check_route_permissions, require
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore

ORG_B = "00000000-0000-4000-8000-000000000002"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class KeysWorld:
    def __init__(self, tmp_path) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)

        self.in_flight_entered = threading.Event()
        self.in_flight_release = threading.Event()

        sample = APIRouter()

        @sample.get("/api/v1/sessions/probe", dependencies=[Depends(require("sessions.read"))])
        def _sessions_probe(request: Request):
            p = request.state.principal
            return {"user_id": p.user.id, "role": p.role, "key_kind": p.key_kind}

        @sample.get("/api/v1/sessions/slow", dependencies=[Depends(require("sessions.read"))])
        def _slow_session(request: Request):
            self.in_flight_entered.set()
            assert self.in_flight_release.wait(timeout=5.0)
            return {"ok": True, "user_id": request.state.principal.user.id}

        @sample.get("/api/v1/actions/policies", dependencies=[Depends(require("actions.policy"))])
        def _policies():
            return {"ok": True}

        @sample.get("/mcp/tools")
        def _mcp_tools(request: Request):
            p = request.state.principal
            return {"user_id": p.user.id, "role": p.role, "key_kind": p.key_kind}

        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID, clock=self.clock, routers=(sample,))
        assert check_route_permissions(self.app) == []

        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
        )

    def sign_in_browser(self, email: str, password: str) -> TestClient:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        assert client.get("/auth/providers").status_code == 200
        csrf = client.cookies.get("cinipal_csrf", "")
        resp = client.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 200
        return client

    def browser_post(self, browser: TestClient, path: str, payload: dict | None = None):
        csrf = browser.cookies.get("cinipal_csrf", "")
        return browser.post(path, json=payload, headers={"X-CSRF-Token": csrf})


@pytest.fixture()
def world(tmp_path):
    return KeysWorld(tmp_path)


def test_personal_key_lifecycle_create_list_use_and_revoke(world, caplog):
    browser = world.sign_in_browser("member@example.test", "member-pass-1234")
    api_client = TestClient(world.app, base_url=world.settings.public_url)

    with caplog.at_level(logging.DEBUG):
        created = world.browser_post(browser, "/api/v1/keys", {"kind": "personal"})
        assert created.status_code == 201
        body = created.json()
        plain = body["plain_key"]
        key_id = body["id"]
        assert plain.startswith("nk_personal_")
        assert body["prefix"] == plain[:8]
        assert body["kind"] == "personal"
        assert body["last_used_at"] is None
        assert body["revoked_at"] is None

        # GET /api/v1/keys returns prefix and metadata only, never plain_key or key_hash.
        listed = browser.get("/api/v1/keys")
        assert listed.status_code == 200
        items = listed.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == key_id
        assert items[0]["prefix"] == plain[:8]
        assert "plain_key" not in items[0]
        assert "key_hash" not in items[0]
        assert plain not in listed.text

        # Use the personal key over REST (no cookies, no CSRF needed).
        world.clock.advance(minutes=1)
        used = api_client.get("/api/v1/sessions/probe", headers={"Authorization": f"Bearer {plain}"})
        assert used.status_code == 200
        assert used.json() == {"user_id": world.member.id, "role": "member", "key_kind": "personal"}

        # last_used_at updated.
        listed_after = browser.get("/api/v1/keys").json()["items"]
        assert listed_after[0]["last_used_at"] == world.clock().isoformat()

        # Member key on Admin-only route gets 403.
        assert api_client.get("/api/v1/actions/policies", headers={"Authorization": f"Bearer {plain}"}).status_code == 403

        # Revoke key -> sets revoked_at and revoked_by, next request returns 401.
        world.clock.advance(minutes=2)
        revoked = world.browser_post(browser, f"/api/v1/keys/{key_id}/revoke")
        assert revoked.status_code == 200
        assert revoked.json()["revoked_at"] == world.clock().isoformat()
        assert revoked.json()["revoked_by"] == world.member.id

        after_revoke = api_client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {plain}"})
        assert after_revoke.status_code == 401
        assert after_revoke.headers["www-authenticate"] == "Bearer"

    assert plain not in caplog.text


def test_mcp_key_authenticates_on_mcp_and_is_rejected_on_rest(world):
    browser = world.sign_in_browser("admin@example.test", "admin-pass-1234")
    api_client = TestClient(world.app, base_url=world.settings.public_url)

    created = world.browser_post(browser, "/api/v1/keys", {"kind": "mcp"})
    assert created.status_code == 201
    mcp_plain = created.json()["plain_key"]
    mcp_id = created.json()["id"]
    assert mcp_plain.startswith("nk_mcp_")

    # Rejected on REST endpoints with 401 + WWW-Authenticate: Bearer.
    for path in ("/api/v1/sessions", "/api/v1/keys", "/api/v1/actions/policies"):
        resp = api_client.get(path, headers={"Authorization": f"Bearer {mcp_plain}"})
        assert resp.status_code == 401
        assert resp.headers["www-authenticate"] == "Bearer"

    # Accepted on MCP endpoints.
    mcp_resp = api_client.get("/mcp/tools", headers={"Authorization": f"Bearer {mcp_plain}"})
    assert mcp_resp.status_code == 200
    assert mcp_resp.json() == {"user_id": world.admin.id, "role": "admin", "key_kind": "mcp"}

    # Revoking the MCP key rejects the next MCP request immediately.
    rev = world.browser_post(browser, f"/api/v1/keys/{mcp_id}/revoke")
    assert rev.status_code == 200
    after = api_client.get("/mcp/tools", headers={"Authorization": f"Bearer {mcp_plain}"})
    assert after.status_code == 401
    assert after.headers["www-authenticate"] == "Bearer"


def test_revocation_racing_in_flight_request(world):
    browser = world.sign_in_browser("member@example.test", "member-pass-1234")
    created = world.browser_post(browser, "/api/v1/keys", {"kind": "personal"})
    assert created.status_code == 201
    plain = created.json()["plain_key"]
    key_id = created.json()["id"]

    results: list[int] = []

    def _run_in_flight() -> None:
        client = TestClient(world.app, base_url=world.settings.public_url)
        resp = client.get("/api/v1/sessions/slow", headers={"Authorization": f"Bearer {plain}"})
        results.append(resp.status_code)

    worker = threading.Thread(target=_run_in_flight)
    worker.start()

    # Wait until the in-flight request is past Bearer auth and inside the handler.
    assert world.in_flight_entered.wait(timeout=5.0)

    # Revoke the key while the first request is still running.
    rev = world.browser_post(browser, f"/api/v1/keys/{key_id}/revoke")
    assert rev.status_code == 200

    # Release the in-flight request: it already passed auth so it finishes cleanly.
    world.in_flight_release.set()
    worker.join(timeout=5.0)
    assert results == [200]

    # The very next request with that key is rejected with 401.
    next_client = TestClient(world.app, base_url=world.settings.public_url)
    rejected = next_client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {plain}"})
    assert rejected.status_code == 401
    assert rejected.headers["www-authenticate"] == "Bearer"


def test_users_cannot_list_or_revoke_each_others_keys(world):
    member_browser = world.sign_in_browser("member@example.test", "member-pass-1234")
    admin_browser = world.sign_in_browser("admin@example.test", "admin-pass-1234")

    member_key_id = world.browser_post(member_browser, "/api/v1/keys", {"kind": "personal"}).json()["id"]
    admin_key_id = world.browser_post(admin_browser, "/api/v1/keys", {"kind": "personal"}).json()["id"]

    assert [k["id"] for k in member_browser.get("/api/v1/keys").json()["items"]] == [member_key_id]
    assert [k["id"] for k in admin_browser.get("/api/v1/keys").json()["items"]] == [admin_key_id]

    assert world.browser_post(member_browser, f"/api/v1/keys/{admin_key_id}/revoke").status_code == 404
    assert world.store.get_api_key(DEFAULT_ORG_ID, admin_key_id).revoked_at is None
