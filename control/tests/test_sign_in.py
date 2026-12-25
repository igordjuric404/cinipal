"""M04-01: browser sign-in against a local OIDC provider on the loopback interface."""
import dataclasses
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from control.app import create_app
from control.security import CONTENT_SECURITY_POLICY, hash_token, pkce_challenge
from control.settings import Settings
from control.store import MemoryAuthStore
from oidc_provider import Provider, new_key

ORG = "00000000-0000-4000-8000-000000000001"


class Clock:
    def __init__(self):
        self.now = datetime.now(timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class World:
    """One app, one provider, one browser."""

    def __init__(self, provider, tmp_path, **settings):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.provider = provider
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.settings = Settings(**{
            "public_url": "http://localhost:3100", "oidc_issuer": provider.issuer, "oidc_client_id": "cinipal",
            "dev_insecure_cookies": True, "kek": os.urandom(32), "web_dist": tmp_path, **settings})
        self.app = create_app(self.settings, self.store, ORG, clock=self.clock)
        self.browser = self.new_browser()

    def new_browser(self):
        return TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)

    def login(self, return_to="/"):
        response = self.browser.get("/auth/oidc/login", params={"return_to": return_to})
        assert response.status_code == 302, response.text
        return response.headers["location"]

    def callback_url(self, return_to="/"):
        """Go through the provider; returns the callback URL with the code and state."""
        location = httpx.get(self.login(return_to) + "&account=ada").headers["location"]
        return location.removeprefix(self.settings.public_url)

    def sign_in(self, return_to="/"):
        response = self.browser.get(self.callback_url(return_to))
        assert response.status_code == 302, response.text
        return response

    def post(self, path, token=None):
        token = self.browser.cookies.get("cinipal_csrf") if token is None else token
        return self.browser.post(path, headers={"X-CSRF-Token": token})


@pytest.fixture()
def provider():
    provider = Provider().start()
    yield provider
    provider.stop()


@pytest.fixture()
def world(provider, tmp_path):
    return World(provider, tmp_path)


def set_cookie(response, name):
    return next(v for v in response.headers.get_list("set-cookie") if v.startswith(name + "="))


def test_login_redirects_with_pkce_and_keeps_the_verifier(world):
    first, second = world.login(), world.login()
    query = {k: v[0] for k, v in parse_qs(urlsplit(first).query).items()}
    row = world.store.logins[query["state"]]
    assert query["code_challenge_method"] == "S256"
    assert query["code_challenge"] == pkce_challenge(row.code_verifier)
    assert row.code_verifier not in first
    assert query["nonce"] == row.nonce
    again = {k: v[0] for k, v in parse_qs(urlsplit(second).query).items()}
    assert again["state"] != query["state"] and again["nonce"] != query["nonce"]


def test_sign_in_sets_cookies_returns_to_the_page_and_scopes_rows(world):
    response = world.sign_in("/investigations?tab=alerts")
    assert response.headers["location"] == "/investigations?tab=alerts"
    session = set_cookie(response, "cinipal_session")
    assert "HttpOnly" in session and "SameSite=strict" in session and "Path=/" in session
    assert "HttpOnly" not in set_cookie(response, "cinipal_csrf")
    me = world.browser.get("/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "ada@example.test"
    assert me.json()["org_id"] == ORG
    world.login()
    rows = [*world.store.sessions.values(), *world.store.logins.values(), *world.store.users.values()]
    assert {row.org_id for row in rows} == {ORG}


def test_second_sign_in_reuses_the_user(world):
    world.sign_in()
    world.sign_in()
    assert len(world.store.users) == 1 and len(world.store.sessions) == 2


def test_https_site_sets_secure_cookies_and_hsts(provider, tmp_path):
    # The settings refuse an http provider for an https site, so only the cookie and header parts run here.
    settings = Settings(public_url="https://cinipal.example.test", web_dist=tmp_path)
    app = create_app(settings, MemoryAuthStore(), ORG)
    response = TestClient(app, base_url=settings.public_url).get("/auth/providers")
    assert "Secure" in set_cookie(response, "cinipal_csrf")
    assert response.headers["strict-transport-security"].startswith("max-age=")


def test_unknown_reused_expired_and_foreign_state_are_rejected(world):
    assert world.browser.get("/auth/oidc/callback?state=nope&code=x").status_code == 400
    url = world.callback_url()
    # Another browser, for example a victim who was sent the attacker's link.
    assert world.new_browser().get(url).status_code == 400
    assert world.browser.get(url).status_code == 302
    assert world.browser.get(url).status_code == 400
    late = world.callback_url()
    world.clock.advance(minutes=11)
    assert world.browser.get(late).status_code == 400
    assert len(world.store.sessions) == 1


@pytest.mark.parametrize("claims", [
    {"iss": "http://evil.test"}, {"aud": "other"}, {"nonce": "other"}, {"exp": 1_000_000_000},
    {"aud": ["cinipal", "other"]}, {"email": None},
])
def test_bad_id_token_creates_no_session(world, claims):
    world.provider.claims = claims
    assert world.browser.get(world.callback_url()).status_code == 400
    assert not world.store.sessions and not world.store.users


def test_id_token_signed_with_another_key_is_rejected(world):
    world.provider.key = new_key()
    assert world.browser.get(world.callback_url()).status_code == 400
    assert not world.store.sessions


def test_csrf_is_checked_on_every_unsafe_request(world):
    world.sign_in()
    for token in ("", "wrong"):
        assert world.post("/auth/logout", token).status_code == 403
    assert world.browser.request("DELETE", "/anything").status_code == 403
    assert world.browser.get("/auth/me").status_code == 200


def test_logout_revokes_the_session(world):
    world.sign_in()
    stolen = world.browser.cookies.get("cinipal_session")
    response = world.post("/auth/logout")
    assert response.status_code == 204
    assert not world.browser.cookies.get("cinipal_session") and not world.browser.cookies.get("cinipal_csrf")
    assert all(row.revoked_at for row in world.store.sessions.values())
    old = world.new_browser()
    old.cookies.set("cinipal_session", stolen)
    assert old.get("/auth/me").status_code == 401


def test_idle_and_absolute_lifetimes(world):
    world.sign_in()
    world.clock.advance(minutes=29)
    assert world.browser.get("/auth/me").status_code == 200
    world.clock.advance(minutes=29)
    assert world.browser.get("/auth/me").status_code == 200
    world.clock.advance(minutes=31)
    assert world.browser.get("/auth/me").status_code == 401

    world.provider.claims = {"exp": int((world.clock() + timedelta(minutes=5)).timestamp())}
    world.sign_in()
    for _ in range(35):
        world.clock.advance(minutes=20)
        assert world.browser.get("/auth/me").status_code == 200
    world.clock.advance(minutes=20)
    assert world.browser.get("/auth/me").status_code == 401


def test_only_the_token_hash_is_stored(world):
    world.sign_in()
    token = world.browser.cookies.get("cinipal_session")
    row = next(iter(world.store.sessions.values()))
    assert row.token_hash == hash_token(token)
    assert token not in repr(world.store.sessions)
    assert not any(t.encode() in row.refresh_token_enc for t in world.provider.refresh_tokens)


def test_disabled_user_is_signed_out_and_cannot_return(world):
    world.sign_in()
    user = next(iter(world.store.users.values()))
    world.store.users[user.id] = dataclasses.replace(user, status="disabled")
    assert world.browser.get("/auth/me").status_code == 401
    assert world.browser.get(world.callback_url()).status_code == 403


def test_background_refresh_rotates_and_a_refusal_ends_the_session(world):
    world.sign_in()
    before = next(iter(world.store.sessions.values()))
    world.clock.advance(minutes=6)
    world.app.state.sessions.refresh_due()
    after = world.store.sessions[before.id]
    assert after.refresh_token_enc != before.refresh_token_enc and after.refresh_due_at > world.clock()
    assert world.browser.get("/auth/me").status_code == 200

    world.provider.refuse_refresh = True
    world.clock.advance(minutes=6)
    world.app.state.sessions.refresh_due()
    assert world.browser.get("/auth/me").status_code == 401


def test_provider_outage_keeps_the_session_and_blocks_new_logins(world, tmp_path):
    world.sign_in()
    world.provider.stop()
    world.clock.advance(minutes=6)
    world.app.state.sessions.refresh_due()
    assert world.browser.get("/auth/me").status_code == 200
    fresh = World(world.provider, tmp_path)
    assert fresh.browser.get("/auth/oidc/login").status_code == 503


def test_refresh_token_is_dropped_without_a_key(provider, tmp_path):
    world = World(provider, tmp_path, kek=None)
    world.sign_in()
    row = next(iter(world.store.sessions.values()))
    assert row.refresh_token_enc is None and row.refresh_due_at is None


def test_sign_in_is_refused_without_a_provider(provider, tmp_path):
    world = World(provider, tmp_path, oidc_issuer="")
    assert world.browser.get("/auth/oidc/login").status_code == 403
    assert world.browser.get("/auth/providers").json()["oidc"]["enabled"] is False


def test_headers_on_the_page_and_on_the_api(world):
    for path in ("/", "/investigations/1", "/auth/me"):
        response = world.browser.get(path)
        assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "same-origin"
        assert "strict-transport-security" not in response.headers
    assert world.browser.get("/auth/me").headers["www-authenticate"] == "Bearer"
    assert world.browser.get("/investigations/1").text == "<title>Cinipal</title>"
    assert world.browser.get("/api/v1/nothing").json()["error"]["code"] == "not_found"


def test_browser_sees_a_page_when_sign_in_fails(world):
    response = world.browser.get("/auth/oidc/callback?state=x&code=y", headers={"Accept": "text/html"})
    assert response.status_code == 400
    assert "Try again" in response.text
