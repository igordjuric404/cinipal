"""Unit tests for M04-06: Slack actor identity checks, bot refusal, session ownership, and test-hook gate."""

import io
import urllib.error
from datetime import datetime, timezone
from unittest.mock import MagicMock

from app import main as connector_main
from app import messages as M
from app.actor import ActorResult, ControlActorClient
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    MemoryDatabase,
    MemoryStore,
    investigations,
    proposals,
    sessions,
)
from conftest import ROOT
from fastapi.testclient import TestClient

from control.app import create_app
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore, SlackIdentity


class FakeSlackClient:
    def __init__(self, users: dict[str, dict] | None = None, channels: dict[str, str] | None = None):
        self.users = users or {}
        self.channels = channels or {"CINC1": "inc-0001-staleprices"}
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.ephemerals: list[dict] = []
        self._ts = 1

    def users_info(self, *, user: str):
        if user not in self.users:
            raise KeyError(f"unknown user {user}")
        return {"user": self.users[user]}

    def conversations_info(self, *, channel: str):
        return {"channel": {"id": channel, "name": self.channels.get(channel, "")}}

    def chat_postMessage(self, **kwargs):
        self._ts += 1
        ts = f"1700000.{self._ts:04d}"
        self.posted.append({**kwargs, "ts": ts})
        return {"ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}


class FakeActorClient:
    def __init__(self, mapping: dict[str, ActorResult] | None = None):
        self.mapping = mapping or {}
        self.calls: list[dict] = []
        self.redeem_calls: list[dict] = []

    def resolve(self, slack_user_id: str, *, slack_team_id: str = "", is_bot: bool = False, email: str | None = None):
        self.calls.append(
            {"slack_user_id": slack_user_id, "slack_team_id": slack_team_id, "is_bot": is_bot, "email": email}
        )
        if is_bot or slack_user_id == "USLACKBOT":
            return ActorResult(mapped=False, is_bot=True, reason="bot")
        return self.mapping.get(
            slack_user_id,
            ActorResult(mapped=False, is_bot=False, reason="not_linked"),
        )

    def redeem_link_code(
        self, code: str, slack_user_id: str, *, slack_team_id: str = "", is_bot: bool = False, email: str | None = None
    ):
        self.redeem_calls.append(
            {"code": code, "slack_user_id": slack_user_id, "slack_team_id": slack_team_id, "email": email}
        )
        if code == "good-code":
            return True, "Linked your Slack account to alice@example.test."
        return False, "This link code is invalid or expired."


def _make_flow(tmp_path, *, users=None, actor_client=None, db=None):
    db = db or MemoryDatabase()
    store = MemoryStore(db)
    evlog = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    client = FakeSlackClient(users=users)
    flow = Flow(client, "UBOT", "BBOT", evlog, store=store, org_id=DEFAULT_ORG_ID, actor_client=actor_client)
    return flow, client, store, db


def _seed_pending_proposal(flow: Flow, store: MemoryStore, cid: str = "CINC1", pid: str = "prop-1"):
    inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, cid, "")
    fix = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {}, "reason": "stale"}
    plan = M.fix_plan(fix)
    flow.proposals[pid] = {
        "state": "pending",
        "channel": cid,
        "ts": "1700000.0001",
        "fix": fix,
        "plan": plan,
        "investigation_id": inv["id"],
    }
    proposals.create_proposal(
        store,
        DEFAULT_ORG_ID,
        proposal_id=pid,
        investigation_id=inv["id"],
        slack_channel_id=cid,
        slack_ts="1700000.0001",
        action="rebuild_price_cache",
        target="orders-sync",
        params={},
        reason="stale",
        state="pending",
    )
    return inv


def test_migration_0406_tables_have_org_id_and_sessions_owner():
    sql = (ROOT / "db" / "migrations" / "0406_slack_identities.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS slack_identities" in sql
    assert "CREATE TABLE IF NOT EXISTS slack_link_codes" in sql
    assert "owner_user_id text" in sql
    assert "slack_allowed_email_domains" in sql


def test_unmapped_slack_user_click_gets_ephemeral_and_proposal_stays_pending(tmp_path):
    users = {
        "U_UNLINKED": {"id": "U_UNLINKED", "team_id": "T1", "is_bot": False, "profile": {"email": "x@example.test"}},
    }
    actor_client = FakeActorClient()
    flow, client, store, _ = _make_flow(tmp_path, users=users, actor_client=actor_client)
    _seed_pending_proposal(flow, store)

    body = {
        "actions": [{"value": "prop-1"}],
        "user": {"id": "U_UNLINKED", "team_id": "T1"},
        "team": {"id": "T1"},
    }
    flow.on_click(body, approve=True)

    assert flow.proposals["prop-1"]["state"] == "pending"
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, "prop-1")["state"] == "pending"
    assert len(client.ephemerals) == 1
    assert client.ephemerals[0]["user"] == "U_UNLINKED"
    assert "not linked" in client.ephemerals[0]["text"].lower()
    assert len(actor_client.calls) == 1
    assert actor_client.calls[0]["slack_user_id"] == "U_UNLINKED"


def test_bot_click_is_refused_and_does_not_log_plain_slack_user_id(tmp_path, capsys):
    users = {
        "U_BOT_99": {"id": "U_BOT_99", "team_id": "T1", "is_bot": True},
        "USLACKBOT": {"id": "USLACKBOT", "team_id": "T1", "is_bot": False},
    }
    actor_client = FakeActorClient()
    flow, client, store, _ = _make_flow(tmp_path, users=users, actor_client=actor_client)
    _seed_pending_proposal(flow, store)

    for uid in ("U_BOT_99", "USLACKBOT"):
        flow.on_click({"actions": [{"value": "prop-1"}], "user": {"id": uid}}, approve=True)

    out = capsys.readouterr().out
    assert "U_BOT_99" not in out
    assert "USLACKBOT" not in out
    assert flow.proposals["prop-1"]["state"] == "pending"
    assert client.ephemerals == []


def test_mapped_user_can_deny_proposal(tmp_path):
    users = {
        "U_ALICE": {"id": "U_ALICE", "team_id": "T1", "is_bot": False, "profile": {"email": "alice@example.test"}},
    }
    actor_client = FakeActorClient(
        {
            "U_ALICE": ActorResult(
                mapped=True,
                is_bot=False,
                user_id="user-alice",
                org_id=DEFAULT_ORG_ID,
                email="alice@example.test",
                role="member",
                can_approve=True,
            )
        }
    )
    flow, client, store, _ = _make_flow(tmp_path, users=users, actor_client=actor_client)
    _seed_pending_proposal(flow, store)

    flow.on_click({"actions": [{"value": "prop-1"}], "user": {"id": "U_ALICE"}, "team": {"id": "T1"}}, approve=False)

    assert flow.proposals["prop-1"]["state"] == "denied"
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, "prop-1")["state"] == "denied"
    assert client.ephemerals == []


def test_runbook_buttons_refuse_unmapped_user_and_bot(tmp_path):
    users = {
        "U_UNLINKED": {"id": "U_UNLINKED", "team_id": "T1", "is_bot": False},
        "U_BOT": {"id": "U_BOT", "team_id": "T1", "is_bot": True},
    }
    actor_client = FakeActorClient()
    flow, client, _store, _ = _make_flow(tmp_path, users=users, actor_client=actor_client)
    flow.runbooks.store.put({"id": "draft-1", "channel": "CINC1", "state": "open", "text": "# Runbook"})

    flow.runbooks.on_click(
        {"actions": [{"value": "draft-1"}], "user": {"id": "U_UNLINKED"}, "team": {"id": "T1"}},
        "approve",
    )
    assert flow.runbooks.store.get("draft-1")["state"] == "open"
    assert len(client.ephemerals) == 1
    assert "not linked" in client.ephemerals[0]["text"].lower()

    flow.runbooks.on_click(
        {"actions": [{"value": "draft-1"}], "user": {"id": "U_BOT"}, "team": {"id": "T1"}},
        "approve",
    )
    assert flow.runbooks.store.get("draft-1")["state"] == "open"


def test_second_slack_user_mention_does_not_continue_owners_session(tmp_path):
    users = {
        "U_ALICE": {"id": "U_ALICE", "team_id": "T1", "is_bot": False, "profile": {"email": "alice@example.test"}},
        "U_BOB": {"id": "U_BOB", "team_id": "T1", "is_bot": False, "profile": {"email": "bob@example.test"}},
    }
    actor_client = FakeActorClient(
        {
            "U_ALICE": ActorResult(
                mapped=True, is_bot=False, user_id="user-alice", org_id=DEFAULT_ORG_ID,
                email="alice@example.test", role="member", can_approve=True,
            ),
            "U_BOB": ActorResult(
                mapped=True, is_bot=False, user_id="user-bob", org_id=DEFAULT_ORG_ID,
                email="bob@example.test", role="member", can_approve=True,
            ),
        }
    )
    flow, client, store, db = _make_flow(tmp_path, users=users, actor_client=actor_client)

    # Seed an investigation and idle session owned by Alice.
    inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, "CINC1", "")
    flow.investigations[("CINC1", "")] = inv["id"]
    sessions.create_session(
        store, DEFAULT_ORG_ID, inv["id"], agent_session_id="claude-sess-1", status="idle", owner_user_id="user-alice"
    )
    flow.session_owners["CINC1"] = "user-alice"
    flow.session_owner_labels["CINC1"] = "alice@example.test"

    started_asks: list[tuple] = []
    flow.start = lambda fn, *args, **kwargs: started_asks.append((fn, args))

    # Bob @mentions the bot -> blocked; reply names Alice and offers a new session.
    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0001", "user": "U_BOB", "team": "T1", "text": "<@UBOT> why?"},
        "slack",
    )
    assert started_asks == []
    assert len(client.posted) == 1
    reply_text = client.posted[0]["text"]
    assert "alice@example.test" in reply_text
    assert "new session" in reply_text.lower()

    # Alice @mentions the bot -> allowed; schedules answer_question.
    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0002", "user": "U_ALICE", "team": "T1", "text": "<@UBOT> status?"},
        "slack",
    )
    assert len(started_asks) == 1
    assert started_asks[0][0] == flow.answer_question

    # After restart, Flow.restore() recovers session ownership from the store.
    flow2, _c2, _s2, _ = _make_flow(tmp_path, users=users, actor_client=actor_client, db=db)
    assert flow2.session_owners["CINC1"] == "user-alice"


def test_slash_command_explicit_link_flow(tmp_path):
    users = {
        "U_ALICE": {"id": "U_ALICE", "team_id": "T1", "is_bot": False, "profile": {"email": "alice@example.test"}},
    }
    actor_client = FakeActorClient()
    flow, _client, _store, _ = _make_flow(tmp_path, users=users, actor_client=actor_client)
    responses: list[dict] = []

    flow.on_slash_command(
        {"text": "link good-code", "user_id": "U_ALICE", "team_id": "T1"},
        lambda **kw: responses.append(kw),
    )
    assert len(actor_client.redeem_calls) == 1
    assert actor_client.redeem_calls[0]["code"] == "good-code"
    assert responses[-1]["response_type"] == "ephemeral"
    assert "Linked" in responses[-1]["text"]


def test_control_actor_client_sends_service_key_and_does_not_cache(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(
        DEFAULT_ORG_ID, "alice@example.test", hash_password("pass-123456"), role="member"
    )
    auth_store.upsert_slack_identity(
        SlackIdentity(
            org_id=DEFAULT_ORG_ID,
            slack_team_id="T1",
            slack_user_id="U_ALICE",
            user_id=user.id,
            linked_by="explicit_link",
            linked_at=datetime(2026, 12, 25, 16, 0, tzinfo=timezone.utc),
        )
    )
    settings = Settings(
        public_url="http://localhost:3100",
        dev_insecure_cookies=True,
        web_dist=tmp_path,
        connector_service_key="svc-key-123",
    )
    app = create_app(settings, auth_store, DEFAULT_ORG_ID)
    tc = TestClient(app)

    def _opener(req, timeout=5.0):
        resp = tc.post(
            req.full_url.removeprefix("http://control.test"),
            content=req.data,
            headers=dict(req.header_items()),
        )
        if resp.status_code >= 400:
            raise urllib.error.HTTPError(
                req.full_url, resp.status_code, "err", resp.headers, io.BytesIO(resp.content)
            )

        class _Resp:
            status = resp.status_code

            def read(self):
                return resp.content

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return _Resp()

    # Wrong service key -> control API returns 401 -> client fails closed.
    bad_client = ControlActorClient("http://control.test", "wrong-key", opener=_opener)
    bad = bad_client.resolve("U_ALICE", slack_team_id="T1")
    assert bad.mapped is False
    assert bad.reason == "control_http_401"

    # Valid service key -> resolves member, then immediately sees role promotion to admin (no caching).
    good_client = ControlActorClient("http://control.test", "svc-key-123", opener=_opener)
    r1 = good_client.resolve("U_ALICE", slack_team_id="T1")
    assert r1.mapped is True
    assert r1.role == "member"
    assert r1.user_id == user.id

    auth_store.set_user_role(DEFAULT_ORG_ID, user.id, "admin")
    r2 = good_client.resolve("U_ALICE", slack_team_id="T1")
    assert r2.mapped is True
    assert r2.role == "admin"


def test_test_slack_action_gate_and_token_header(tmp_path, monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test-token")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))

    fake_bolt_app = MagicMock()
    fake_bolt_app.client = FakeSlackClient()
    fake_bolt_app.dispatch.return_value = MagicMock(status=200)
    monkeypatch.setattr(connector_main, "App", lambda **kw: fake_bolt_app)
    monkeypatch.setattr(connector_main, "SocketModeHandler", lambda app, token: MagicMock())

    store = MemoryStore(MemoryDatabase())
    _handler, api, _judge = connector_main.build({"user_id": "UBOT", "bot_id": "BBOT"}, store=store)
    tc = TestClient(api)
    payload = {
        "type": "block_actions",
        "team": {"id": "T1"},
        "actions": [{"action_id": "preflight_click"}],
        "user": {"id": "U1", "team_id": "T1"},
    }

    # 1. E2E_TEST_HOOKS unset -> 404
    monkeypatch.delenv("E2E_TEST_HOOKS", raising=False)
    monkeypatch.delenv("E2E_TEST_TOKEN", raising=False)
    assert tc.post("/test/slack-action", json=payload).status_code == 404

    # 2. E2E_TEST_HOOKS=1 + E2E_TEST_TOKEN set -> missing or wrong header gives 404
    monkeypatch.setenv("E2E_TEST_HOOKS", "1")
    monkeypatch.setenv("E2E_TEST_TOKEN", "test-secret-xyz")
    assert tc.post("/test/slack-action", json=payload).status_code == 404
    assert tc.post("/test/slack-action", json=payload, headers={"X-Cinipal-Test-Token": "wrong"}).status_code == 404

    # 3. Matching X-Cinipal-Test-Token header -> 200
    ok = tc.post("/test/slack-action", json=payload, headers={"X-Cinipal-Test-Token": "test-secret-xyz"})
    assert ok.status_code == 200
    assert ok.json() == {"status": 200}

    # 4. E2E_TEST_HOOKS=1 with E2E_TEST_TOKEN unset (locked e2e compat) -> 200
    monkeypatch.delenv("E2E_TEST_TOKEN", raising=False)
    legacy = tc.post("/test/slack-action", json=payload)
    assert legacy.status_code == 200
