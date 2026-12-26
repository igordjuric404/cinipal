"""Unit tests for M03-15: GitHub write identity, 8-hour tokens, and no shared fallback."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from app import approvals
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.outbound import OutboundClient
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, oauth_tokens, proposals
from conftest import enable_fix_writes
from stub_http import recording_server

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from common.github_identity import (
    CONNECT_GITHUB_MESSAGE,
    FakeGitHubOAuthClient,
    GitHubPermissionError,
    TOKEN_TTL,
    is_github_write_request,
    validate_write_app_permissions,
)
from common.integration_registry import ConnectionRegistryError, IntegrationRegistry
from connectors.base import ToolDef
from control.app import create_app
from control.security import SESSION_COOKIE
from control.settings import Settings
from control.store import MemoryAuthStore
from control.connectors.github_readonly import GitHubAuthError, GitHubReadOnlyConnector
from secrets_store import MemorySecretRepo, SecretStore
from tools.executor import ActionExecutor, ActionNotSentError

ORG = DEFAULT_ORG_ID
PERSON_A = "person-approver-a"
PERSON_B = "person-approver-b"
TOKEN_A = "ghu_synthetic_approver_a"
TOKEN_B = "ghu_synthetic_approver_b"
SHARED = "ghs_synthetic_shared_installation"
WRITE_PERMS = {"contents": "write", "pull_requests": "write", "actions": "write"}
READ_PERMS = {"contents": "read", "pull_requests": "read"}


class Clock:
    def __init__(self, now: datetime | None = None) -> None:
        self.now = now or datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def crypto(tmp_path):
    return EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek"))


@pytest.fixture
def store(crypto):
    return MemoryStore(MemoryDatabase(), crypto=crypto)


def test_token_lookup_is_per_approver_and_never_a_shared_row(store):
    clock = Clock()
    oauth_tokens.put_token(store, ORG, PERSON_A, TOKEN_A, clock=clock)
    oauth_tokens.put_token(store, ORG, PERSON_B, TOKEN_B, clock=clock)
    assert oauth_tokens.lookup_token(store, ORG, PERSON_A, clock=clock) == TOKEN_A
    assert oauth_tokens.lookup_token(store, ORG, PERSON_B, clock=clock) == TOKEN_B
    assert oauth_tokens.lookup_token(store, ORG, "shared", clock=clock) is None
    rows = oauth_tokens.list_token_rows(store, ORG)
    assert {row["person_id"] for row in rows} == {PERSON_A, PERSON_B}
    assert all(row["person_id"] for row in rows)
    raw = oauth_tokens.get_token_row(store, ORG, PERSON_A)
    assert TOKEN_A.encode() not in raw["ciphertext"]
    assert raw["key_id"]
    assert raw["expires_at"] == clock.now + TOKEN_TTL


def test_github_write_uses_approver_token_and_never_the_shared_credential(store, crypto):
    clock = Clock()
    oauth_tokens.put_token(store, ORG, PERSON_A, TOKEN_A, clock=clock)
    secrets = SecretStore(crypto, MemorySecretRepo())
    secrets.put(ORG, "conn-github", "write", SHARED)
    secrets.get_for_use = MagicMock(wraps=secrets.get_for_use)
    plugin = SimpleNamespace(
        plugin_id="github",
        tools=lambda: [ToolDef(
            "github_create_pull_request", "write",
            metadata={"path": "create-pr"},
            headers={"Authorization": "$.load.TOKEN"},
        )],
    )
    executor = ActionExecutor(
        org_id=ORG, send=OutboundClient(store, ORG).request,
        is_approved=lambda action_id: action_id == "act-gh",
        secret_store=secrets, plugins={"github": plugin},
    )
    token = oauth_tokens.lookup_approver_token(store, ORG, PERSON_A, clock=clock)
    with recording_server() as (url, received):
        executor.execute(
            action_id="act-gh", approved_by=PERSON_A, connection_id="conn-github", plugin_id="github",
            config={"base_url": url}, tool_name="github_create_pull_request", params={"title": "fix"},
            integration_key="github", user_token=token, require_user_token=True,
        )
    [request] = received
    assert request["headers"]["authorization"] == f"Bearer {TOKEN_A}"
    assert SHARED not in request["headers"]["authorization"]
    secrets.get_for_use.assert_not_called()


def test_github_write_without_approver_token_does_not_fall_back_to_shared(crypto):
    secrets = SecretStore(crypto, MemorySecretRepo())
    secrets.put(ORG, "conn-github", "write", SHARED)
    secrets.get_for_use = MagicMock(wraps=secrets.get_for_use)
    plugin = SimpleNamespace(
        plugin_id="github",
        tools=lambda: [ToolDef(
            "github_create_pull_request", "write",
            metadata={"path": "create-pr"},
            headers={"Authorization": "$.load.TOKEN"},
        )],
    )
    executor = ActionExecutor(
        org_id=ORG, send=MagicMock(), is_approved=lambda action_id: True,
        secret_store=secrets, plugins={"github": plugin},
    )
    with pytest.raises(ActionNotSentError, match="Connect GitHub"):
        executor.execute(
            action_id="act-gh", approved_by=PERSON_A, connection_id="conn-github", plugin_id="github",
            config={"base_url": "http://127.0.0.1:9"}, tool_name="github_create_pull_request",
            params={}, integration_key="github", require_user_token=True,
        )
    secrets.get_for_use.assert_not_called()
    executor._send.assert_not_called()


def test_token_expires_after_eight_hours_and_job_deletes_it(store):
    clock = Clock()
    oauth_tokens.put_token(store, ORG, PERSON_A, TOKEN_A, clock=clock)
    clock.advance(hours=7, minutes=59)
    assert oauth_tokens.lookup_token(store, ORG, PERSON_A, clock=clock) == TOKEN_A
    clock.advance(minutes=1)
    assert oauth_tokens.lookup_token(store, ORG, PERSON_A, clock=clock) is None
    assert oauth_tokens.delete_expired(store, ORG, clock=clock) == 1
    assert oauth_tokens.get_token_row(store, ORG, PERSON_A) is None


def test_no_refresh_endpoint_is_called(store):
    client = FakeGitHubOAuthClient({"abc": TOKEN_A})
    exchanged = client.exchange_code("abc", redirect_uri="http://localhost:3100/auth/github/callback")
    oauth_tokens.put_token(store, ORG, PERSON_A, exchanged["access_token"])
    clock = Clock()
    oauth_tokens.lookup_token(store, ORG, PERSON_A, clock=clock)
    clock.advance(hours=9)
    oauth_tokens.delete_expired(store, ORG, clock=clock)
    assert client.refresh_calls == 0
    assert all(call[0] != "refresh" for call in client.calls)
    with pytest.raises(Exception, match="not refreshed"):
        client.refresh_token("refresh-me")
    assert client.refresh_calls == 1


def test_write_app_requires_read_and_write_on_contents_prs_and_actions():
    assert validate_write_app_permissions(WRITE_PERMS)["actions"] == "write"
    with pytest.raises(GitHubPermissionError):
        validate_write_app_permissions(READ_PERMS)
    with pytest.raises(GitHubPermissionError):
        validate_write_app_permissions({"contents": "write", "pull_requests": "write"})
    registry = IntegrationRegistry()
    with pytest.raises(ConnectionRegistryError, match="REQ-WF-133"):
        registry.create(
            ORG, type="github", secret_ref="gh-write", environment="prod", disable_writes=False,
            connection={"permissions": READ_PERMS},
        )
    created = registry.create(
        ORG, type="github", secret_ref="gh-write", environment="prod", disable_writes=False,
        connection={"permissions": WRITE_PERMS},
    )
    assert created.disable_writes is False

    def transport_for(perms):
        import httpx

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/app/installation":
                return httpx.Response(200, json={"id": 1, "permissions": perms})
            return httpx.Response(404, json={"message": "Not Found"})

        return httpx.MockTransport(handler)

    bad = GitHubReadOnlyConnector(
        {
            "auth_mode": "app", "secret_ref": "gh-app", "disable_writes": False,
            "scope": {"mode": "organization", "organization": "acme"}, "environment": "prod",
        },
        secret_provider=lambda _r: "ghs_synthetic",
        transport=transport_for(READ_PERMS),
    )
    with pytest.raises(GitHubAuthError, match="REQ-WF-133"):
        bad.connect()
    good = GitHubReadOnlyConnector(
        {
            "auth_mode": "app", "secret_ref": "gh-app", "disable_writes": False,
            "scope": {"mode": "organization", "organization": "acme"}, "environment": "prod",
        },
        secret_provider=lambda _r: "ghs_synthetic",
        transport=transport_for(WRITE_PERMS),
    )
    assert good.connect()["ok"] is True
    assert good.config["required_write_permissions"] == WRITE_PERMS


def test_slack_approval_without_github_token_opens_signin_and_stays_pending(
    store, tmp_path, monkeypatch, approvers,
):
    enable_fix_writes(store)
    client = MagicMock()
    client.users_info.side_effect = lambda *, user: {"user": {"id": user, "is_bot": False}}
    flow = Flow(
        client, "U_BOT", "B_BOT", EventLog(str(tmp_path / "events"), store=store, org_id=ORG),
        store=store, org_id=ORG, public_url="http://localhost:3100",
    )
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    monkeypatch.setattr(approvals, "is_github_write_request", lambda row: True)
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    proposals.create_proposal(
        store, ORG, proposal_id="p-gh", investigation_id=inv["id"],
        slack_channel_id="C1", slack_ts="1.2", action="rebuild_price_cache",
        target="orders-sync", reason="Prices are stale", tool_id="github_create_pull_request",
    )
    flow.on_click({"actions": [{"value": "p-gh"}], "user": {"id": "U_APPROVER"}}, True)
    row = proposals.get_proposal(store, ORG, "p-gh")
    assert row["state"] == "needs_approval"
    execute.assert_not_called()
    reply = client.chat_postEphemeral.call_args.kwargs["text"]
    assert CONNECT_GITHUB_MESSAGE in reply
    assert "/auth/github/login" in reply
    updated = client.chat_update.call_args.kwargs["blocks"]
    assert any("auth/github/login" in str(block) for block in updated)


def test_github_write_request_detection():
    assert is_github_write_request({"tool_id": "github_create_pull_request", "action": "github_create_pull_request"})
    assert not is_github_write_request({"tool_id": "rebuild_price_cache", "action": "rebuild_price_cache"})


def test_web_approver_without_token_is_refused_and_request_stays_pending(
    store, tmp_path, monkeypatch, approvers,
):
    enable_fix_writes(store)
    flow = Flow(
        MagicMock(), "U_BOT", "B_BOT", EventLog(str(tmp_path / "events"), store=store, org_id=ORG),
        store=store, org_id=ORG,
    )
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    monkeypatch.setattr(approvals, "is_github_write_request", lambda row: True)
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    proposals.create_proposal(
        store, ORG, proposal_id="p-gh", investigation_id=inv["id"],
        slack_channel_id="C1", slack_ts="1.2", action="rebuild_price_cache",
        target="orders-sync", reason="Prices are stale",
    )
    actor = approvals.Actor(PERSON_A, ActorResult(
        mapped=True, is_bot=False, user_id=PERSON_A, org_id=ORG, role="admin", can_approve=True,
    ))
    decision = approvals.approve("p-gh", actor, "web", flow=flow)
    assert decision.state == "refused"
    assert CONNECT_GITHUB_MESSAGE in decision.message
    assert proposals.get_proposal(store, ORG, "p-gh")["state"] == "needs_approval"
    execute.assert_not_called()


def test_github_callback_uses_browser_binding_when_strict_session_cookie_is_absent(store, tmp_path):
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG, "approver@example.test", "unused", role="member")
    github = FakeGitHubOAuthClient({"callback-code": TOKEN_A})
    settings = Settings(public_url="https://cinipal.test", web_dist=tmp_path)
    app = create_app(settings, auth_store, ORG, github_oauth=github, audit_store=store)
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    client.cookies.set(SESSION_COOKIE, app.state.sessions.start(user))
    login = client.get("/auth/github/login", params={"return_to": "/approve/request-1"})
    assert login.status_code == 302
    assert "Secure" in login.headers["set-cookie"]
    assert "SameSite=lax" in login.headers["set-cookie"]
    state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
    client.cookies.delete(SESSION_COOKIE)

    unbound = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    assert unbound.get("/auth/github/callback", params={"state": state, "code": "callback-code"}).headers[
        "location"
    ] == "/sign-in?github=failed"
    response = client.get("/auth/github/callback", params={"state": state, "code": "callback-code"})
    assert response.headers["location"] == "/approve/request-1"
    assert oauth_tokens.lookup_token(store, ORG, user.id) == TOKEN_A
    assert github.refresh_calls == 0
