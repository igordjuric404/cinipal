"""M04-06 control API tests: Slack actor resolution, service-key auth, email match, and explicit link codes."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from control.app import create_app
from control.authz import check_route_permissions, permissions_for_role
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore

SERVICE_KEY = "svc-connector-test-key-0123456789"


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 25, 16, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class SlackActorWorld:
    def __init__(self, tmp_path):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(
            public_url="http://localhost:3100",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
            connector_service_key=SERVICE_KEY,
        )
        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID, clock=self.clock)
        assert check_route_permissions(self.app) == []
        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin"
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member"
        )

    def client(self) -> TestClient:
        return TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)

    def signed_in_browser(self, email: str, password: str) -> TestClient:
        browser = self.client()
        assert browser.get("/auth/providers").status_code == 200
        csrf = browser.cookies.get("cinipal_csrf", "")
        resp = browser.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 200
        return browser

    def service_headers(self, key: str = SERVICE_KEY) -> dict[str, str]:
        return {"Authorization": f"Bearer {key}"}


@pytest.fixture()
def world(tmp_path):
    return SlackActorWorld(tmp_path)


def test_internal_slack_routes_require_connector_service_key(world):
    c = world.client()
    for path, body in (
        ("/api/v1/internal/slack/resolve", {"slack_user_id": "U111", "slack_team_id": "T1"}),
        ("/api/v1/internal/slack/link", {"code": "abc", "slack_user_id": "U111", "slack_team_id": "T1"}),
    ):
        missing = c.post(path, json=body)
        assert missing.status_code == 401
        assert missing.headers["www-authenticate"] == "Bearer"
        assert missing.json()["error"]["code"] == "unauthenticated"

        wrong = c.post(path, json=body, headers=world.service_headers("wrong-key"))
        assert wrong.status_code == 401
        assert wrong.json()["error"]["code"] == "unauthenticated"


def test_resolve_bot_and_unlinked_user(world):
    c = world.client()
    bot_resp = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "UBOT9", "slack_team_id": "T1", "is_bot": True},
        headers=world.service_headers(),
    )
    assert bot_resp.status_code == 200
    assert bot_resp.json() == {
        "mapped": False,
        "is_bot": True,
        "principal": None,
        "role": None,
        "permissions": [],
        "can_approve": False,
        "reason": "bot",
    }

    slackbot_resp = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "USLACKBOT", "slack_team_id": "T1", "is_bot": False},
        headers=world.service_headers(),
    )
    assert slackbot_resp.status_code == 200
    assert slackbot_resp.json()["is_bot"] is True
    assert slackbot_resp.json()["mapped"] is False

    unlinked = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U999", "slack_team_id": "T1", "email": "member@example.test"},
        headers=world.service_headers(),
    )
    assert unlinked.status_code == 200
    assert unlinked.json()["mapped"] is False
    assert unlinked.json()["reason"] == "not_linked"
    assert unlinked.json()["can_approve"] is False


def test_email_domain_auto_link_only_when_domain_is_allowed(world):
    c = world.client()
    # By default slack_allowed_email_domains is empty -> no auto-link.
    r0 = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U200", "slack_team_id": "T1", "email": "member@example.test"},
        headers=world.service_headers(),
    )
    assert r0.status_code == 200
    assert r0.json()["mapped"] is False

    # Allow example.test on the org.
    world.store.set_org_slack_email_domains(DEFAULT_ORG_ID, ["example.test"])

    # Disallowed domain still does not link.
    r_other = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U201", "slack_team_id": "T1", "email": "member@other.test"},
        headers=world.service_headers(),
    )
    assert r_other.status_code == 200
    assert r_other.json()["mapped"] is False

    # Allowed domain auto-links on first use and persists in slack_identities.
    r1 = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U200", "slack_team_id": "T1", "email": "Member@Example.Test"},
        headers=world.service_headers(),
    )
    assert r1.status_code == 200
    body = r1.json()
    assert body["mapped"] is True
    assert body["is_bot"] is False
    assert body["role"] == "member"
    assert body["permissions"] == permissions_for_role("member")
    assert body["can_approve"] is True
    assert body["slack_confirmed"] is False
    assert body["slack_confirmed_at"] is None
    assert body["principal"] == {
        "user_id": world.member.id,
        "org_id": DEFAULT_ORG_ID,
        "email": "member@example.test",
        "linked_by": "email_match",
    }

    # Subsequent resolve works without passing email, and reflects role changes immediately.
    world.store.set_user_role(DEFAULT_ORG_ID, world.member.id, "admin")
    r2 = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U200", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert r2.status_code == 200
    assert r2.json()["mapped"] is True
    assert r2.json()["role"] == "admin"


def test_explicit_link_code_flow_single_use_and_expiry(world):
    # Unauthenticated caller cannot mint a link code.
    anon = world.client()
    assert anon.get("/auth/providers").status_code == 200
    csrf_anon = anon.cookies.get("cinipal_csrf", "")
    assert anon.post("/api/v1/slack/link-code", headers={"X-CSRF-Token": csrf_anon}).status_code == 401

    # Signed-in member requests a one-time code.
    browser = world.signed_in_browser("member@example.test", "member-pass-1234")
    csrf = browser.cookies.get("cinipal_csrf", "")
    code_resp = browser.post("/api/v1/slack/link-code", headers={"X-CSRF-Token": csrf})
    assert code_resp.status_code == 200
    code = code_resp.json()["code"]
    assert code_resp.json()["command"] == f"/cinipal link {code}"

    # Bot cannot redeem the code.
    c = world.client()
    bot_link = c.post(
        "/api/v1/internal/slack/link",
        json={"code": code, "slack_user_id": "UBOT", "slack_team_id": "T1", "is_bot": True},
        headers=world.service_headers(),
    )
    assert bot_link.status_code == 403

    # Human redeems the code via connector service call.
    redeem = c.post(
        "/api/v1/internal/slack/link",
        json={"code": code, "slack_user_id": "U300", "slack_team_id": "T1", "email": "slack@other.test"},
        headers=world.service_headers(),
    )
    assert redeem.status_code == 200
    assert redeem.json()["linked"] is True
    assert redeem.json()["principal"]["user_id"] == world.member.id
    assert redeem.json()["principal"]["linked_by"] == "explicit_link"

    # Reusing the same code fails.
    reuse = c.post(
        "/api/v1/internal/slack/link",
        json={"code": code, "slack_user_id": "U301", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert reuse.status_code == 400

    # Resolve now finds the linked principal.
    resolved = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U300", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert resolved.status_code == 200
    assert resolved.json()["mapped"] is True
    assert resolved.json()["principal"]["user_id"] == world.member.id
    assert resolved.json()["slack_confirmed"] is True
    assert resolved.json()["slack_confirmed_at"] is not None

    # Disabling the user immediately blocks approval & resolution.
    world.store.set_user_status(DEFAULT_ORG_ID, world.member.id, "disabled")
    disabled_resp = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U300", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert disabled_resp.status_code == 200
    assert disabled_resp.json()["mapped"] is False
    assert disabled_resp.json()["can_approve"] is False
    assert disabled_resp.json()["reason"] == "account_disabled"

    # Expired link code is rejected.
    admin_browser = world.signed_in_browser("admin@example.test", "admin-pass-1234")
    admin_csrf = admin_browser.cookies.get("cinipal_csrf", "")
    exp_resp = admin_browser.post("/api/v1/slack/link-code", headers={"X-CSRF-Token": admin_csrf})
    assert exp_resp.status_code == 200
    exp_code = exp_resp.json()["code"]
    world.clock.advance(minutes=11)
    expired = c.post(
        "/api/v1/internal/slack/link",
        json={"code": exp_code, "slack_user_id": "U302", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert expired.status_code == 400


def test_email_match_can_be_confirmed_by_redeeming_a_link_code(world):
    world.store.set_org_slack_email_domains(DEFAULT_ORG_ID, ["example.test"])
    c = world.client()
    auto = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U400", "slack_team_id": "T1", "email": "member@example.test"},
        headers=world.service_headers(),
    )
    assert auto.status_code == 200
    assert auto.json()["mapped"] is True
    assert auto.json()["slack_confirmed"] is False

    browser = world.signed_in_browser("member@example.test", "member-pass-1234")
    csrf = browser.cookies.get("cinipal_csrf", "")
    code_resp = browser.post("/api/v1/slack/link-code", headers={"X-CSRF-Token": csrf})
    assert code_resp.status_code == 200
    redeem = c.post(
        "/api/v1/internal/slack/link",
        json={"code": code_resp.json()["code"], "slack_user_id": "U400", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert redeem.status_code == 200

    resolved = c.post(
        "/api/v1/internal/slack/resolve",
        json={"slack_user_id": "U400", "slack_team_id": "T1"},
        headers=world.service_headers(),
    )
    assert resolved.status_code == 200
    assert resolved.json()["principal"]["linked_by"] == "explicit_link"
    assert resolved.json()["slack_confirmed"] is True
    assert resolved.json()["slack_confirmed_at"] is not None
