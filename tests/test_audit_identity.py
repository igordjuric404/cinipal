"""M06-06: sign-in, logout, role-change, and /api/v1 API request audit events and secret redaction."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import audit as audit_model
from app.store import audit as store_audit
from control.app import create_app
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.authz import check_route_permissions
from control.oidc import Identity, OidcRejected, Tokens
from control.passwords import hash_password
from control.security import CSRF_COOKIE, SESSION_COOKIE
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, ApiKey, MemoryAuthStore


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 18, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class FakeOidc:
    def __init__(self, *, reject: bool = False) -> None:
        self.reject = reject

    def authorization_url(self, state: str, nonce: str, code_verifier: str) -> str:
        return f"https://idp.example.test/authorize?state={state}&nonce={nonce}"

    def exchange_code(self, code: str, code_verifier: str) -> Tokens:
        if self.reject:
            raise OidcRejected("bad code")
        return Tokens(id_token="fake-id-token", refresh_token=None, expires_in=3600)

    def verify_id_token(self, id_token: str, nonce: str, now: datetime) -> Identity:
        if self.reject:
            raise OidcRejected("bad id token")
        return Identity(issuer="https://idp.example.test", subject="oidc-sub-42", email="oidc.user@example.test")


class IdentityWorld:
    def __init__(self, tmp_path, *, local_enabled: bool = True, oidc_client=None) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = FakeClock()
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=local_enabled, oidc_enabled=True)
        self.settings = Settings(
            public_url="http://localhost:3100",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
            oidc_issuer="https://idp.example.test",
            oidc_client_id="cinipal-test",
            oidc_client_secret="oidc-client-secret-value",
        )
        self.app = create_app(
            self.settings,
            self.store,
            DEFAULT_ORG_ID,
            oidc=oidc_client or FakeOidc(),
            clock=self.clock,
        )
        assert check_route_permissions(self.app) == []

    def new_browser(self) -> TestClient:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        assert client.get("/auth/providers").status_code == 200
        return client

    def local_login(self, browser: TestClient, email: str, password: str):
        csrf = browser.cookies.get(CSRF_COOKIE, "")
        return browser.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )

    def audit_rows(self, *, activity_type: str | None = None, category: str | None = None) -> list[dict]:
        return store_audit.list_audit_events(
            self.store.db,
            DEFAULT_ORG_ID,
            category=category,
            activity_type=activity_type,
        )


@pytest.fixture()
def world(tmp_path):
    w = IdentityWorld(tmp_path, local_enabled=True)
    w.admin_password = "AdminSecretPassword!2026"
    w.member_password = "MemberSecretPassword!2026"
    w.admin = w.store.create_local_user(
        DEFAULT_ORG_ID, "admin@example.test", hash_password(w.admin_password), role="admin"
    )
    w.member = w.store.create_local_user(
        DEFAULT_ORG_ID, "member@example.test", hash_password(w.member_password), role="member"
    )
    return w


def test_m06_06_event_types_are_mapped_in_audit_catalogue():
    for name in ("auth.login", "auth.logout", "auth.failed", "role.changed", "api.request"):
        assert name in audit_model.EVENT_MAP
        category, activity_type, actor_type = audit_model.EVENT_MAP[name]
        assert category
        assert activity_type == name
        assert actor_type == "user"


def test_local_sign_in_success_failure_and_logout_emit_audit_events(world):
    browser = world.new_browser()

    # Failed sign-in (wrong password)
    bad = world.local_login(browser, "member@example.test", "WrongPassword!999")
    assert bad.status_code == 401
    failed_rows = world.audit_rows(activity_type="auth.failed")
    assert len(failed_rows) == 1
    failed = failed_rows[0]
    assert failed["category"] == "auth"
    assert failed["actor_type"] == "user"
    assert failed["actor_id"] is None
    assert failed["actor_surface"] == "web"
    assert failed["outcome"] == "not_applied"
    assert datetime.fromisoformat(failed["time"]) == world.clock.now
    assert failed["payload"]["auth_method"] == "local"
    assert failed["payload"]["http_status"] == 401

    # Successful sign-in
    world.clock.advance(seconds=30)
    ok = world.local_login(browser, "member@example.test", world.member_password)
    assert ok.status_code == 200
    session_cookie = browser.cookies.get(SESSION_COOKIE)
    assert session_cookie
    login_rows = world.audit_rows(activity_type="auth.login")
    assert len(login_rows) == 1
    login = login_rows[0]
    assert login["category"] == "auth"
    assert login["actor_type"] == "user"
    assert login["actor_id"] == world.member.id
    assert login["actor_surface"] == "web"
    assert login["outcome"] == "applied"
    assert datetime.fromisoformat(login["time"]) == world.clock.now
    assert login["payload"]["auth_method"] == "local"
    assert login["payload"]["session_id"]

    # Logout
    world.clock.advance(seconds=45)
    csrf = browser.cookies.get(CSRF_COOKIE, "")
    out = browser.post("/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 204
    logout_rows = world.audit_rows(activity_type="auth.logout")
    assert len(logout_rows) == 1
    logout = logout_rows[0]
    assert logout["category"] == "auth"
    assert logout["actor_id"] == world.member.id
    assert logout["actor_surface"] == "web"
    assert logout["outcome"] == "applied"
    assert logout["payload"]["session_id"] == login["payload"]["session_id"]
    assert datetime.fromisoformat(logout["time"]) == world.clock.now

    # Non-/api/v1 auth endpoints do not emit api.request.
    assert world.audit_rows(activity_type="api.request") == []

    # No password or session cookie leaks into any audit row.
    serialized = json.dumps(world.audit_rows(), default=str)
    assert world.member_password not in serialized
    assert "WrongPassword!999" not in serialized
    assert session_cookie not in serialized


def test_oidc_sign_in_success_and_failure_emit_audit_events(tmp_path):
    # Success path
    w_ok = IdentityWorld(tmp_path, oidc_client=FakeOidc(reject=False))
    browser = w_ok.new_browser()
    start = browser.get("/auth/oidc/login")
    assert start.status_code == 302
    state_param = start.headers["location"].split("state=")[1].split("&")[0]
    cb = browser.get(f"/auth/oidc/callback?state={state_param}&code=oidc-code-123")
    assert cb.status_code == 302
    session_cookie = browser.cookies.get(SESSION_COOKIE)
    assert session_cookie

    logins = w_ok.audit_rows(activity_type="auth.login")
    assert len(logins) == 1
    assert logins[0]["actor_surface"] == "web"
    assert logins[0]["actor_id"] is not None
    assert logins[0]["payload"]["auth_method"] == "oidc"
    serialized = json.dumps(logins, default=str)
    assert session_cookie not in serialized
    assert "oidc-code-123" not in serialized

    # Failure path (rejected by provider)
    w_bad = IdentityWorld(tmp_path, oidc_client=FakeOidc(reject=True))
    b2 = w_bad.new_browser()
    start2 = b2.get("/auth/oidc/login")
    state2 = start2.headers["location"].split("state=")[1].split("&")[0]
    cb2 = b2.get(f"/auth/oidc/callback?state={state2}&code=bad-code")
    assert cb2.status_code == 400
    failures = w_bad.audit_rows(activity_type="auth.failed")
    assert len(failures) == 1
    assert failures[0]["actor_id"] is None
    assert failures[0]["actor_surface"] == "web"
    assert failures[0]["payload"]["auth_method"] == "oidc"
    assert failures[0]["payload"]["http_status"] == 400


def test_role_change_writes_audit_event_with_old_new_role_and_acting_admin(world):
    # Member cannot change roles (403, no role.changed event).
    member_browser = world.new_browser()
    assert world.local_login(member_browser, "member@example.test", world.member_password).status_code == 200
    csrf_m = member_browser.cookies.get(CSRF_COOKIE, "")
    denied = member_browser.patch(
        f"/api/v1/users/{world.member.id}/role",
        json={"role": "admin"},
        headers={"X-CSRF-Token": csrf_m},
    )
    assert denied.status_code == 403
    assert world.audit_rows(activity_type="role.changed") == []

    # Admin promotes member -> admin.
    admin_browser = world.new_browser()
    assert world.local_login(admin_browser, "admin@example.test", world.admin_password).status_code == 200
    world.clock.advance(minutes=1)
    csrf_a = admin_browser.cookies.get(CSRF_COOKIE, "")
    resp = admin_browser.patch(
        f"/api/v1/users/{world.member.id}/role",
        json={"role": "admin"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "admin"

    role_events = world.audit_rows(activity_type="role.changed")
    assert len(role_events) == 1
    ev = role_events[0]
    assert ev["category"] == "auth"
    assert ev["actor_type"] == "user"
    assert ev["actor_id"] == world.admin.id
    assert ev["actor_surface"] == "web"
    assert ev["outcome"] == "applied"
    assert ev["payload"]["target_user_id"] == world.member.id
    assert ev["payload"]["old_role"] == "member"
    assert ev["payload"]["new_role"] == "admin"
    assert datetime.fromisoformat(ev["time"]) == world.clock.now


def test_api_request_middleware_records_template_status_principal_and_redacts_headers(world):
    # Create a personal API key for the admin.
    plain_key = generate_api_key("personal")
    api_key = world.store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=DEFAULT_ORG_ID,
            kind="personal",
            owner_user_id=world.admin.id,
            prefix=key_prefix(plain_key),
            key_hash=hash_api_key(plain_key),
            created_by=world.admin.id,
            created_at=world.clock.now,
        )
    )

    client = TestClient(world.app, base_url=world.settings.public_url, follow_redirects=False)

    # 1. Authenticated /api/v1 request with API key (path with path parameter).
    r1 = client.patch(
        f"/api/v1/users/{world.member.id}/role",
        json={"role": "admin"},
        headers={
            "Authorization": f"Bearer {plain_key}",
            "X-Api-Key": plain_key,
            "X-Custom-Trace": "trace-42",
        },
    )
    assert r1.status_code == 200

    # 2. Unauthenticated /api/v1 request with a bogus Authorization header -> 401.
    bogus_key = generate_api_key("personal")
    r2 = client.get(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {bogus_key}"},
    )
    assert r2.status_code == 401

    # 3. Browser session request to /api/v1/keys -> 200 with session cookie.
    browser = world.new_browser()
    assert world.local_login(browser, "member@example.test", world.member_password).status_code == 200
    session_cookie = browser.cookies.get(SESSION_COOKIE)
    assert session_cookie
    r3 = browser.get("/api/v1/keys")
    assert r3.status_code == 200

    # 4. Non-/api/v1 route (/healthz) must not emit api.request.
    assert client.get("/healthz").status_code == 200

    api_rows = world.audit_rows(activity_type="api.request")
    assert len(api_rows) == 3

    # Check row 1 (API key authenticated, parameterized path template)
    ev1 = api_rows[0]
    assert ev1["category"] == "api"
    assert ev1["actor_surface"] == "api"
    assert ev1["actor_id"] == api_key.id
    assert ev1["credential_used"] == api_key.id
    assert ev1["outcome"] == "applied"
    assert ev1["payload"]["method"] == "PATCH"
    assert ev1["payload"]["path_template"] == "/api/v1/users/{user_id}/role"
    assert ev1["payload"]["http_status"] == 200
    assert ev1["payload"]["principal_id"] == api_key.id
    assert ev1["payload"]["headers"]["authorization"] == "REDACTED"
    assert ev1["payload"]["headers"]["x-api-key"] == "REDACTED"
    assert ev1["payload"]["headers"]["x-custom-trace"] == "trace-42"

    # Check row 2 (unauthenticated 401)
    ev2 = api_rows[1]
    assert ev2["actor_surface"] == "api"
    assert ev2["actor_id"] is None
    assert ev2["outcome"] == "not_applied"
    assert ev2["payload"]["method"] == "GET"
    assert ev2["payload"]["path_template"] == "/api/v1/sessions"
    assert ev2["payload"]["http_status"] == 401
    assert ev2["payload"]["headers"]["authorization"] == "REDACTED"

    # Check row 3 (web session authenticated)
    ev3 = api_rows[2]
    assert ev3["actor_surface"] == "web"
    assert ev3["actor_id"] == world.member.id
    assert ev3["outcome"] == "applied"
    assert ev3["payload"]["method"] == "GET"
    assert ev3["payload"]["path_template"] == "/api/v1/keys"
    assert ev3["payload"]["http_status"] == 200
    assert ev3["payload"]["principal_id"] == world.member.id
    assert ev3["payload"]["headers"]["cookie"] == "REDACTED"

    # Verify zero secrets leaked anywhere across all stored audit rows.
    all_rows = world.audit_rows()
    serialized = json.dumps(all_rows, default=str)
    for secret in (plain_key, bogus_key, session_cookie, world.admin_password, world.member_password):
        assert secret not in serialized
