"""M04-02 integration tests: local sign-in, lockout, timing parity, disabled users, and role 403/200 matrix."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import APIRouter, Depends
from fastapi.testclient import TestClient

from control.app import create_app
from control.authz import check_route_permissions, permissions_for_role, require
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 25, 16, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class LocalWorld:
    def __init__(self, tmp_path, *, local_enabled: bool = True):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=local_enabled)
        self.settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
        sample = APIRouter()

        @sample.get("/api/v1/sessions", dependencies=[Depends(require("sessions.read"))])
        def _sample_sessions():
            return {"ok": True, "route": "sessions"}

        @sample.get("/api/v1/actions/policies", dependencies=[Depends(require("actions.policy"))])
        def _sample_actions():
            return {"ok": True, "route": "actions"}

        @sample.get("/api/v1/events", dependencies=[Depends(require("events.read"))])
        def _sample_events():
            return {"ok": True, "route": "events"}

        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID, clock=self.clock, routers=(sample,))
        assert check_route_permissions(self.app) == []

    def new_browser(self) -> TestClient:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        # Obtain the CSRF cookie before any POST, just like the web app's SignInPage.
        assert client.get("/auth/providers").status_code == 200
        return client

    def local_login(self, browser: TestClient, email: str, password: str):
        csrf = browser.cookies.get("cinipal_csrf", "")
        return browser.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )


@pytest.fixture()
def world(tmp_path):
    w = LocalWorld(tmp_path, local_enabled=True)
    w.admin = w.store.create_local_user(DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"),
                                        role="admin")
    w.member = w.store.create_local_user(DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"),
                                         role="member")
    return w


def test_local_login_returns_403_when_disabled_for_org(tmp_path):
    w = LocalWorld(tmp_path, local_enabled=False)
    w.store.create_local_user(DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    browser = w.new_browser()
    assert browser.get("/auth/providers").json()["local"]["enabled"] is False
    resp = w.local_login(browser, "admin@example.test", "admin-pass-1234")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "permission_denied"


def test_role_matrix_401_403_200_against_three_sample_routes(world):
    # Unauthenticated caller gets 401 on all three routes.
    anon = world.new_browser()
    for path in ("/api/v1/sessions", "/api/v1/actions/policies", "/api/v1/events"):
        resp = anon.get(path)
        assert resp.status_code == 401
        assert resp.headers["www-authenticate"] == "Bearer"

    # Member gets 200 on sessions.read, 403 on actions.policy and events.read.
    member_browser = world.new_browser()
    login_resp = world.local_login(member_browser, "member@example.test", "member-pass-1234")
    assert login_resp.status_code == 200
    assert login_resp.json()["role"] == "member"
    assert login_resp.json()["permissions"] == permissions_for_role("member")

    me = member_browser.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "member"
    assert me.json()["permissions"] == permissions_for_role("member")

    assert member_browser.get("/api/v1/sessions").status_code == 200
    assert member_browser.get("/api/v1/actions/policies").status_code == 403
    assert member_browser.get("/api/v1/events").status_code == 403

    # Admin gets 200 on all three routes.
    admin_browser = world.new_browser()
    admin_login = world.local_login(admin_browser, "admin@example.test", "admin-pass-1234")
    assert admin_login.status_code == 200
    assert admin_login.json()["role"] == "admin"
    assert admin_login.json()["permissions"] == permissions_for_role("admin")

    for path in ("/api/v1/sessions", "/api/v1/actions/policies", "/api/v1/events"):
        assert admin_browser.get(path).status_code == 200


def test_wrong_password_and_unknown_email_match_status_body_and_timing(world):
    browser = world.new_browser()

    t0 = time.perf_counter()
    wrong_pw = world.local_login(browser, "member@example.test", "totally-wrong-password")
    t_wrong = time.perf_counter() - t0

    t1 = time.perf_counter()
    unknown_email = world.local_login(browser, "nobody@example.test", "totally-wrong-password")
    t_unknown = time.perf_counter() - t1

    assert wrong_pw.status_code == unknown_email.status_code == 401
    assert wrong_pw.json() == unknown_email.json()
    # Both execute Argon2id verification, so neither returns in sub-millisecond short-circuit time.
    assert t_wrong > 0.001 and t_unknown > 0.001
    ratio = max(t_wrong, t_unknown) / min(t_wrong, t_unknown)
    assert ratio < 5.0


def test_lockout_after_10_failed_attempts_and_no_password_in_attempt_log(world):
    browser = world.new_browser()
    secret_attempt = "wrong-pw-never-logged-98765"
    for _ in range(10):
        resp = world.local_login(browser, "member@example.test", secret_attempt)
        assert resp.status_code == 401

    # 11th attempt is refused even with the correct password.
    locked = world.local_login(browser, "member@example.test", "member-pass-1234")
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) > 0

    # Attempt log must never store password text.
    assert secret_attempt not in repr(world.store.login_attempts)
    assert "member-pass-1234" not in repr(world.store.login_attempts)

    # Still locked at 14 minutes.
    world.clock.advance(minutes=14)
    assert world.local_login(browser, "member@example.test", "member-pass-1234").status_code == 429

    # Unlocked after 15 minutes.
    world.clock.advance(minutes=2)
    ok = world.local_login(browser, "member@example.test", "member-pass-1234")
    assert ok.status_code == 200
    assert world.store.get_user(DEFAULT_ORG_ID, world.member.id).last_sign_in_at == world.clock()


def test_disabled_user_gets_401_on_next_request_even_with_valid_session(world):
    browser = world.new_browser()
    assert world.local_login(browser, "member@example.test", "member-pass-1234").status_code == 200
    assert browser.get("/auth/me").status_code == 200
    assert browser.get("/api/v1/sessions").status_code == 200

    world.store.set_user_status(DEFAULT_ORG_ID, world.member.id, "disabled")
    assert browser.get("/auth/me").status_code == 401
    assert browser.get("/api/v1/sessions").status_code == 401
