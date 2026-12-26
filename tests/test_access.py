"""Unit tests for M15-02: session owner follow-up gate, admin trigger gate, denial events, and restore()."""

import json
from unittest.mock import MagicMock

import pytest
from app import access, policy
from app.access import (
    ADMIN_ENV_VAR,
    AccessDeniedError,
    admin_slack_ids_from_env,
    can_follow_up,
    is_admin,
    require_follow_up,
    require_role,
    require_trigger_admin,
)
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    MemoryDatabase,
    MemoryStore,
    audit as store_audit,
    investigations,
    sessions,
)


def _actor(
    user_id: str,
    *,
    role: str = "member",
    mapped: bool = True,
    is_bot: bool = False,
) -> ActorResult:
    return ActorResult(
        mapped=mapped,
        is_bot=is_bot,
        user_id=user_id,
        org_id=DEFAULT_ORG_ID,
        role=role,
        can_approve=(role in ("admin", "member") and mapped and not is_bot),
    )


def _make_flow(tmp_path, *, events_path=None, db=None):
    db = db or MemoryDatabase()
    store = MemoryStore(db)
    path = str(events_path) if events_path is not None else str(tmp_path / "events.jsonl")
    events = EventLog(path, store=store, org_id=DEFAULT_ORG_ID)
    client = MagicMock()
    flow = Flow(client, "UBOT", "BBOT", events, store=store, org_id=DEFAULT_ORG_ID)
    return flow, events, store, db


# ---------- can_follow_up / require_follow_up ----------


@pytest.mark.parametrize("surface", ["api", "mcp", "personal_chat"])
def test_owner_can_follow_up_on_api_mcp_and_personal_chat(surface):
    sess = {
        "session_id": "sess-1",
        "channel_id": "CINC1",
        "owner_user_id": "user-alice",
        "started_by": "api",
    }
    alice = _actor("user-alice", role="member")
    assert can_follow_up(sess, alice, surface=surface) is True

    events = EventLog()
    turn_started = False
    require_follow_up(sess, alice, surface=surface, events=events)
    turn_started = True
    assert turn_started is True
    assert events.get() == []


@pytest.mark.parametrize("surface", ["api", "mcp", "personal_chat"])
def test_non_owner_cannot_follow_up_returns_403_and_starts_no_turn(surface):
    sess = {
        "session_id": "sess-1",
        "channel_id": "CINC1",
        "owner_user_id": "user-alice",
        "started_by": "api",
    }
    bob = _actor("user-bob", role="member")
    assert can_follow_up(sess, bob, surface=surface) is False

    events = EventLog()
    turn_started = False
    with pytest.raises(AccessDeniedError) as exc_info:
        require_follow_up(sess, bob, surface=surface, events=events)
        turn_started = True

    assert turn_started is False
    assert exc_info.value.status_code == 403
    assert exc_info.value.action == "follow_up"
    assert exc_info.value.reason == "not_session_owner"

    logged = events.get("CINC1")
    assert len(logged) == 1
    assert logged[0]["type"] == "follow_up_denied"
    assert logged[0]["ts"]
    assert logged[0]["data"]["actor_id"] == "user-bob"
    assert logged[0]["data"]["action"] == "follow_up"
    assert logged[0]["data"]["surface"] == surface


def test_admin_cannot_follow_up_on_another_persons_session_unless_owner():
    sess = {
        "session_id": "sess-2",
        "channel_id": "CINC2",
        "owner_user_id": "user-alice",
        "started_by": "human",
    }
    other_admin = _actor("user-admin", role="admin")
    assert can_follow_up(sess, other_admin, surface="api") is False

    admin_owner = _actor("user-alice", role="admin")
    assert can_follow_up(sess, admin_owner, surface="api") is True


def test_alert_started_session_allows_only_admins_for_follow_up(monkeypatch):
    monkeypatch.setenv(ADMIN_ENV_VAR, "U_ENV_ADMIN, U_ENV_ADMIN_2")
    sess = {
        "session_id": "sess-alert",
        "channel_id": "CINC_ALERT",
        "owner_user_id": None,
        "started_by": "alert",
    }
    member = _actor("user-member", role="member")
    role_admin = _actor("user-admin", role="admin")
    bot = _actor("U_ENV_ADMIN", role="admin", is_bot=True)

    assert can_follow_up(sess, member, surface="api") is False
    assert can_follow_up(sess, role_admin, surface="api") is True
    assert can_follow_up(sess, "U_ENV_ADMIN", surface="api") is True
    assert can_follow_up(sess, "U_MEMBER", surface="api") is False
    assert can_follow_up(sess, bot, surface="api") is False
    assert can_follow_up(sess, None, surface="api") is False

    events = EventLog()
    with pytest.raises(AccessDeniedError) as exc_info:
        require_follow_up(sess, member, surface="mcp", events=events)
    assert exc_info.value.status_code == 403
    assert exc_info.value.reason == "alert_session_admin_only"
    assert events.get("CINC_ALERT")[0]["type"] == "follow_up_denied"


def test_incident_channel_mention_is_not_refused_by_follow_up_gate():
    human_sess = {
        "session_id": "sess-1",
        "channel_id": "CINC1",
        "owner_user_id": "user-alice",
        "started_by": "human",
    }
    alert_sess = {
        "session_id": "sess-2",
        "channel_id": "CINC2",
        "owner_user_id": None,
        "started_by": "alert",
    }
    bob = _actor("user-bob", role="member")
    events = EventLog()

    assert can_follow_up(human_sess, bob, surface="incident_mention") is True
    assert can_follow_up(alert_sess, bob, surface="incident_mention") is True
    require_follow_up(human_sess, bob, surface="incident_mention", events=events)
    require_follow_up(alert_sess, bob, surface="incident_mention", events=events)
    assert events.get() == []


# ---------- require_role / trigger gates / CINIPAL_ADMIN_SLACK_IDS ----------


@pytest.mark.parametrize("action", ["trigger.register", "trigger.list", "trigger.delete"])
def test_trigger_actions_allow_admin_and_forbid_non_admin(monkeypatch, action):
    monkeypatch.setenv(ADMIN_ENV_VAR, "U_ADMIN_SLACK")
    admin_actor = _actor("user-admin", role="admin")
    member_actor = _actor("user-member", role="member")
    unlinked_actor = _actor("user-unlinked", role="admin", mapped=False)
    events = EventLog()

    # M04 admin role succeeds.
    require_trigger_admin(admin_actor, action, events=events)
    # Interim CINIPAL_ADMIN_SLACK_IDS admin succeeds.
    require_trigger_admin("U_ADMIN_SLACK", action, events=events)
    assert events.get() == []

    # Non-admin member -> 403 + denial event.
    with pytest.raises(AccessDeniedError) as exc_info:
        require_trigger_admin(member_actor, action, events=events, incident_id="C_TRIG")
    assert exc_info.value.status_code == 403
    assert exc_info.value.action == action

    # Unmapped actor -> 403 + denial event.
    with pytest.raises(AccessDeniedError) as exc_info2:
        require_trigger_admin(unlinked_actor, action, events=events, incident_id="C_TRIG")
    assert exc_info2.value.status_code == 403

    logged = events.get("C_TRIG")
    assert len(logged) == 2
    assert logged[0]["type"] == "access_denied"
    assert logged[0]["data"]["actor_id"] == "user-member"
    assert logged[0]["data"]["action"] == action
    assert logged[0]["ts"]


def test_admin_slack_ids_from_env_parses_csv_and_ignores_bots(monkeypatch):
    monkeypatch.delenv(ADMIN_ENV_VAR, raising=False)
    assert admin_slack_ids_from_env() == frozenset()

    monkeypatch.setenv(ADMIN_ENV_VAR, " U1 , , U2 ,U3 ")
    assert admin_slack_ids_from_env() == frozenset({"U1", "U2", "U3"})
    assert is_admin("U2") is True
    assert is_admin("U9") is False
    assert is_admin({"slack_user_id": "U2", "is_bot": True}) is False
    assert is_admin("USLACKBOT", admin_ids={"USLACKBOT"}) is False


def test_require_role_member_and_invalid_role():
    member = _actor("user-m", role="member")
    admin = _actor("user-a", role="admin")
    require_role(member, "member")
    require_role(admin, "member")
    with pytest.raises(ValueError):
        require_role(admin, "superadmin")
    with pytest.raises(ValueError):
        require_trigger_admin(admin, "trigger.unknown")


# ---------- Denial event redaction ----------


def test_denial_events_never_contain_tokens():
    db = MemoryDatabase()
    store = MemoryStore(db)
    events = EventLog(store=store, org_id=DEFAULT_ORG_ID)

    slack_bot_token = "xoxb-1234567890-1234567890-abcdef1234567890"
    slack_app_token = "xapp-1-A12345-67890-abcdef1234567890"
    anthropic_key = "sk-ant-api03-SECRETVALUE1234567890"
    cinipal_key = "nk_personal_0123456789abcdefghijklmnopqrstuvwxyz"
    bearer_tok = "Bearer supersecrettokenvalue123456"

    sess = {
        "session_id": f"sess-{anthropic_key}",
        "channel_id": "C_SEC",
        "owner_user_id": "user-owner",
        "started_by": "api",
    }

    with pytest.raises(AccessDeniedError):
        require_follow_up(
            sess,
            {"user_id": f"actor-{slack_bot_token}", "role": "member"},
            surface="api",
            events=events,
        )

    with pytest.raises(AccessDeniedError):
        require_role(
            {"user_id": f"actor-{slack_app_token}-{cinipal_key}", "role": "member"},
            "admin",
            action=f"trigger.register {bearer_tok}",
            events=events,
            incident_id="C_SEC",
        )

    all_events = events.get("C_SEC")
    assert len(all_events) == 2
    for ev in all_events:
        assert ev["ts"]
        assert ev["data"]["actor_id"]
        assert ev["data"]["action"]

    serialized_events = json.dumps(all_events)
    audit_rows = store_audit.list_audit_events(store, DEFAULT_ORG_ID)
    serialized_audit = json.dumps(audit_rows, default=str)

    for secret in (slack_bot_token, slack_app_token, anthropic_key, cinipal_key, "supersecrettokenvalue123456"):
        assert secret not in serialized_events
        assert secret not in serialized_audit

    assert all(r["outcome"] == "not_applied" for r in audit_rows)


# ---------- Persistence & Flow.restore() ----------


def test_restore_rebuilds_owner_user_id_from_fixture_events_file(tmp_path):
    events_file = tmp_path / "events.jsonl"
    fixture_lines = [
        json.dumps({
            "ts": "2026-12-25T20:00:00.000Z",
            "incident_id": "C_FIXTURE_1",
            "type": "agent_started",
            "data": {
                "session_id": "claude-sess-fixture-1",
                "owner_user_id": "U_ALICE",
                "started_by": "human",
            },
        }),
        json.dumps({
            "ts": "2026-12-25T20:01:00.000Z",
            "incident_id": "C_FIXTURE_ALERT",
            "type": "agent_started",
            "data": {
                "session_id": "claude-sess-alert-1",
                "owner_user_id": None,
                "started_by": "alert",
            },
        }),
    ]
    events_file.write_text("\n".join(fixture_lines) + "\n", encoding="utf-8")

    flow, _events, _store, _db = _make_flow(tmp_path, events_path=events_file)
    assert flow.sessions["C_FIXTURE_1"] == "claude-sess-fixture-1"
    assert flow.session_owners["C_FIXTURE_1"] == "U_ALICE"
    assert flow.sessions["C_FIXTURE_ALERT"] == "claude-sess-alert-1"
    assert "C_FIXTURE_ALERT" not in flow.session_owners


def test_restore_rebuilds_owner_user_id_from_store_and_agent_started_event(tmp_path):
    flow, events, store, db = _make_flow(tmp_path)

    # 1. Restored from sessions table (M01 + M15-02 started_by).
    inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, "C_STORE", "")
    sess = sessions.create_session(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        agent_session_id="claude-sess-store",
        status="idle",
        owner_user_id="user-owner-1",
        started_by="api",
    )
    assert sess["started_by"] == "api"
    assert sess["owner_user_id"] == "user-owner-1"

    # 2. Restored from agent_started event in the events table (no session row).
    events.add(
        "C_EVENT_ONLY",
        "agent_started",
        {
            "session_id": "claude-sess-ev",
            "owner_user_id": "user-owner-2",
            "started_by": "human",
        },
    )

    flow2, _ev2, _st2, _ = _make_flow(tmp_path, db=db)
    assert flow2.sessions["C_STORE"] == "claude-sess-store"
    assert flow2.session_owners["C_STORE"] == "user-owner-1"
    assert flow2.sessions["C_EVENT_ONLY"] == "claude-sess-ev"
    assert flow2.session_owners["C_EVENT_ONLY"] == "user-owner-2"


def test_agent_turn_writes_owner_user_id_and_started_by_into_agent_started(tmp_path):
    flow, events, store, _db = _make_flow(tmp_path)
    inv = investigations.get_or_create_by_slack_thread(
        store, DEFAULT_ORG_ID, "C_TURN", "", owner_id="user-alice", trigger_class="human", trigger_source="judge"
    )
    sess = sessions.create_session(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        status="running",
        owner_user_id="user-alice",
        started_by="human",
    )
    flow.investigations[("C_TURN", "")] = inv["id"]
    flow.session_rows[inv["id"]] = sess["id"]

    def fake_run_agent(cid, turn, make_input, on_line, name=None, investigation_id=None):
        on_line({"type": "system", "subtype": "init", "session_id": "claude-sess-99", "apiKeySource": ""}, "c-1")
        return {"ok": True, "session_id": "claude-sess-99", "result": {}}

    flow.run_agent = fake_run_agent
    res = flow.agent_turn("C_TURN", "investigate", "1700.1", {"incident_id": "C_TURN"}, investigation_id=inv["id"])
    assert res is not None

    started_events = [ev for ev in events.get("C_TURN") if ev["type"] == "agent_started"]
    assert len(started_events) == 1
    assert started_events[0]["data"]["owner_user_id"] == "user-alice"
    assert started_events[0]["data"]["started_by"] == "human"
    assert access.can_follow_up(started_events[0]["data"], _actor("user-alice")) is True
    assert access.can_follow_up(started_events[0]["data"], _actor("user-bob")) is False


# ---------- M02-09: the org approval right ----------


def test_approval_right_comes_from_the_listed_slack_users():
    env = {ADMIN_ENV_VAR: "U_APPROVER, U_SECOND"}
    holder = access.approval_actor("U_SECOND", env=env)
    assert holder.has_role() and holder.can_approve and holder.user_id == "U_SECOND"
    other = access.approval_actor("U_OTHER", env=env)
    assert not other.can_approve and other.reason == "no_approval_right"
    assert not access.approval_actor("U_APPROVER", env={}).can_approve


def test_approval_right_is_never_given_to_slackbot():
    bot = access.approval_actor("USLACKBOT", env={ADMIN_ENV_VAR: "USLACKBOT"})
    assert bot.is_bot and not bot.can_approve


@pytest.mark.parametrize("stage", ["approve", "run"])
@pytest.mark.parametrize("actor, reason", [
    (ActorResult(mapped=True, is_bot=True, user_id="B1", role="admin", can_approve=True), "actor_is_bot"),
    (access.approval_actor("U_OTHER", env={}), "no_approval_right"),
])
def test_gate_refuses_a_bot_and_a_person_without_the_right(stage, actor, reason):
    result = policy.check(stage, "rebuild_price_cache", DEFAULT_ORG_ID, None, actor, approved=True)
    assert result.denied
    assert result.reason == reason
