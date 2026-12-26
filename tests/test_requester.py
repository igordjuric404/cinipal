"""Unit tests for M03-12: requester identity on agent turns, audit and action history."""

import uuid
from datetime import datetime, timezone

import app.flow as flow_mod
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.parallel_tests import build_test_input
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals, sessions
from app.store import action_history, audit as store_audit
from common.requester import auto_requester, requester_for_investigation, slack_requester
from control.auth import generate_api_key, hash_api_key, key_prefix, requester_for_api_key
from control.store import ApiKey, MemoryAuthStore

NOW = datetime(2026, 12, 26, 20, 30, 0, tzinfo=timezone.utc)


class FakeSlackClient:
    def __init__(self, users: dict[str, dict] | None = None):
        self.users = users or {}
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.ephemerals: list[dict] = []
        self._ts = 0

    def conversations_info(self, *, channel: str):
        return {"channel": {"id": channel, "name": "inc-0001-staleprices"}}

    def users_info(self, *, user: str):
        if user not in self.users:
            raise KeyError(f"unknown user {user}")
        return {"user": self.users[user]}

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
    def __init__(self, actors: dict[str, ActorResult]):
        self.actors = actors

    def resolve(self, slack_user_id: str, **_kwargs) -> ActorResult:
        return self.actors.get(
            slack_user_id,
            ActorResult(mapped=False, is_bot=False, reason="not_linked"),
        )


def _make_flow(tmp_path, *, client=None, actor_client=None):
    db = MemoryDatabase()
    store = MemoryStore(db)
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    client = client or FakeSlackClient()
    flow = Flow(client, "UBOT", "BBOT", events, store=store, org_id=DEFAULT_ORG_ID, actor_client=actor_client)
    return flow, client, store, events


def _capture_ask_input(flow: Flow) -> list[dict]:
    captured: list[dict] = []

    def fake_run_agent(cid, turn, make_input, on_line, **kwargs):
        assert turn == "ask"
        captured.append(make_input())
        return {
            "type": "cinipal_result",
            "ok": True,
            "session_id": "agent-session-1",
            "result": {"answer": "synthetic answer", "evidence": []},
        }

    flow.run_agent = fake_run_agent
    flow.start = lambda target, *args: target(*args)
    flow.sessions["CINC1"] = "agent-session-1"
    return captured


def test_slack_mention_input_carries_unconfirmed_sender_identity(tmp_path):
    flow, _client, _store, _events = _make_flow(tmp_path)
    captured = _capture_ask_input(flow)

    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0001", "user": "U_SENDER", "text": "<@UBOT> why stale?"},
        "slack",
    )

    assert len(captured) == 1
    requester = captured[0]["requester"]
    assert requester["source"] == "slack"
    assert requester["person_id"] == "U_SENDER"
    assert requester["slack_user_id"] == "U_SENDER"
    assert requester["identity_confirmed"] is False
    assert requester["acting_as"] == "person"


def test_slack_mention_input_resolves_confirmed_person_but_keeps_slack_id(tmp_path):
    person_id = str(uuid.uuid4())
    users = {
        "U_SENDER": {
            "id": "U_SENDER", "team_id": "T1", "is_bot": False,
            "profile": {"email": "sender@example.test"},
        }
    }
    actor_client = FakeActorClient({
        "U_SENDER": ActorResult(
            mapped=True, is_bot=False, user_id=person_id, org_id=DEFAULT_ORG_ID,
            email="sender@example.test", role="member", can_approve=True,
        )
    })
    flow, _client, _store, _events = _make_flow(tmp_path, client=FakeSlackClient(users), actor_client=actor_client)
    captured = _capture_ask_input(flow)

    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0002", "user": "U_SENDER", "team": "T1", "text": "<@UBOT> why stale?"},
        "slack",
    )

    assert len(captured) == 1
    requester = captured[0]["requester"]
    assert requester["source"] == "slack"
    assert requester["person_id"] == person_id
    assert requester["slack_user_id"] == "U_SENDER"
    assert requester["identity_confirmed"] is True


def test_auto_investigation_input_has_auto_source_and_no_person(tmp_path):
    flow, _client, store, _events = _make_flow(tmp_path)
    inv = investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="CINC1",
        trigger_class="auto",
        trigger_source="alert",
        origin="api",  # alert ingestion enters through the API, but trigger_class wins
    )
    inputs: list[dict] = []

    def fake_agent_turn(cid, turn, status_ts, input_obj, **kwargs):
        inputs.append(input_obj)
        return {"ok": True, "result": {}, "session_id": "sess-auto"}

    flow.agent_turn = fake_agent_turn
    flow._run_investigate_step(
        "CINC1", "inc-0001-staleprices", "alert text", "1700.1", inv["id"], {"id": "step-1", "attempt": 1}
    )

    assert len(inputs) == 1
    requester = inputs[0]["requester"]
    assert requester == auto_requester()
    assert requester["source"] == "auto"
    assert requester["person_id"] is None
    assert requester["api_key_owner_id"] is None
    assert requester["acting_as"] == "connector"


def test_execute_turn_fills_a_missing_requester_before_the_agent_runs(tmp_path, monkeypatch):
    flow, _client, store, _events = _make_flow(tmp_path)
    inv = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="CINC1", trigger_class="auto", trigger_source="alert"
    )
    captured: list[dict] = []

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout, **_kwargs):
        captured.append(dict(input_obj))
        return {"type": "cinipal_result", "ok": True, "result": {}}

    monkeypatch.setattr(flow_mod, "run_turn", fake_run_turn)
    result = flow._execute_turn_once(
        cid="CINC1",
        turn="verify",
        make_input=lambda: {"incident_id": "CINC1"},
        on_line=lambda *_: None,
        investigation_id=inv["id"],
    )

    assert result["ok"] is True
    assert len(captured) == 1
    assert captured[0]["requester"] == auto_requester()


def test_agent_started_event_and_audit_payload_include_requester_and_session_id(tmp_path):
    flow, _client, store, events = _make_flow(tmp_path)
    inv = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="CINC1", trigger_class="auto", trigger_source="alert"
    )
    sess = sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], agent_session_id="", status="running")
    flow.session_rows[inv["id"]] = sess["id"]

    def fake_run_agent(cid, turn, make_input, on_line, name=None, investigation_id=None):
        on_line({"type": "system", "subtype": "init", "session_id": "agent-session-auto", "apiKeySource": ""}, "c-1")
        return {"ok": True, "session_id": "agent-session-auto", "result": {}}

    flow.run_agent = fake_run_agent
    flow.agent_turn("CINC1", "investigate", "1700.1", {"incident_id": "CINC1"}, investigation_id=inv["id"])

    started = [ev for ev in events.get("CINC1") if ev["type"] == "agent_started"]
    assert len(started) == 1
    data = started[0]["data"]
    assert data["session_id"] == "agent-session-auto"
    assert data["requester"]["source"] == "auto"
    assert data["requester"]["person_id"] is None

    audit_rows = store_audit.list_audit_events(store, DEFAULT_ORG_ID, activity_type="agent_started")
    assert len(audit_rows) == 1
    assert audit_rows[0]["org_id"] == DEFAULT_ORG_ID
    assert audit_rows[0]["payload"]["session_id"] == "agent-session-auto"
    assert audit_rows[0]["payload"]["requester"] == auto_requester()


def test_agent_started_preserves_an_explicit_slack_requester(tmp_path):
    flow, _client, _store, events = _make_flow(tmp_path)

    def fake_run_agent(cid, turn, make_input, on_line, **_kwargs):
        on_line({"type": "system", "subtype": "init", "session_id": "agent-session-slack", "apiKeySource": ""}, "c-1")
        return {"ok": True, "session_id": "agent-session-slack", "result": {}}

    flow.run_agent = fake_run_agent
    expected = slack_requester("U_SENDER")
    flow.agent_turn("CINC1", "investigate", "1700.1", {"incident_id": "CINC1", "requester": expected})

    [started] = [ev for ev in events.get("CINC1") if ev["type"] == "agent_started"]
    assert started["data"]["session_id"] == "agent-session-slack"
    assert started["data"]["requester"] == expected


def test_requester_for_api_key_returns_owner_and_unknown_key_is_refused():
    auth_store = MemoryAuthStore()
    owner = auth_store.create_local_user(DEFAULT_ORG_ID, "owner@example.test", "pw", role="member")
    plain = generate_api_key("personal")
    auth_store.add_api_key(ApiKey(
        id=str(uuid.uuid4()),
        org_id=DEFAULT_ORG_ID,
        kind="personal",
        owner_user_id=owner.id,
        prefix=key_prefix(plain),
        key_hash=hash_api_key(plain),
        created_by=owner.id,
        created_at=NOW,
    ))

    requester = requester_for_api_key(auth_store, DEFAULT_ORG_ID, plain, NOW)
    assert requester is not None
    assert requester["source"] == "api"
    assert requester["api_key_owner_id"] == owner.id
    assert requester["person_id"] is None
    assert requester["identity_confirmed"] is True

    assert requester_for_api_key(auth_store, DEFAULT_ORG_ID, generate_api_key("personal"), NOW) is None


def test_unknown_api_key_refuses_the_session_turn_before_it_starts():
    from fastapi.testclient import TestClient

    from api.app import create_app
    from api.sessions import SessionRepository

    org_id = "00000000-0000-0000-0000-000000000001"
    turns: list[dict] = []
    app = create_app(
        auth_store=MemoryAuthStore(),
        session_repo=SessionRepository(),
        session_agent_runner=turns.append,
        org_id=org_id,
        clock=lambda: NOW,
    )
    client = TestClient(app)
    unknown_key = generate_api_key("personal")

    resp = client.post(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {unknown_key}"},
        json={"input": "Why is checkout slow?", "idempotency_key": "requester-test"},
    )

    assert resp.status_code == 401
    assert turns == []


def test_requester_for_mcp_key_uses_mcp_source():
    auth_store = MemoryAuthStore()
    owner = auth_store.create_local_user(DEFAULT_ORG_ID, "owner@example.test", "pw", role="member")
    plain = generate_api_key("mcp")
    auth_store.add_api_key(ApiKey(
        id=str(uuid.uuid4()),
        org_id=DEFAULT_ORG_ID,
        kind="mcp",
        owner_user_id=owner.id,
        prefix=key_prefix(plain),
        key_hash=hash_api_key(plain),
        created_by=owner.id,
        created_at=NOW,
    ))

    requester = requester_for_api_key(auth_store, DEFAULT_ORG_ID, plain, NOW)
    assert requester is not None
    assert requester["source"] == "mcp"
    assert requester["api_key_owner_id"] == owner.id


def test_action_history_records_person_for_human_and_agent_for_auto_requesters(tmp_path):
    _flow, _client, store, events = _make_flow(tmp_path)
    api_owner = str(uuid.uuid4())
    case_defs = [
        ("human", {
            "trigger_class": "human",
            "trigger_source": "slack_mention",
            "starter_id": "U_REQUESTER",
            "owner_id": "U_REQUESTER",
        }),
        ("auto", {"trigger_class": "auto", "trigger_source": "alert", "owner_id": "owner-must-not-be-used"}),
        ("api", {
            "trigger_class": "human",
            "trigger_source": "api_user",
            "starter_id": api_owner,
            "owner_id": api_owner,
            "origin": "api",
        }),
    ]

    cases = []
    for label, inv_kwargs in case_defs:
        cid = f"CINC_{label.upper()}"
        inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id=cid, **inv_kwargs)
        proposal_id = f"prop-{label}"
        request = proposals.create_proposal(
            store,
            DEFAULT_ORG_ID,
            proposal_id=proposal_id,
            investigation_id=inv["id"],
            slack_channel_id=cid,
            slack_ts="1700.1",
            action="restart",
            target="svc",
            params={},
            reason="synthetic",
            requested_by={"turn_id": f"turn-{label}", "session_id": f"sess-{label}"},
        )
        events.add(cid, "fix_proposed", {}, action_request=request, action_outcome="requested")
        cases.append((label, proposal_id))

    for label, proposal_id in cases:
        [row] = action_history.list_action_history(store, DEFAULT_ORG_ID, proposal_id=proposal_id)
        assert row["org_id"] == DEFAULT_ORG_ID
        assert row["requested_by_agent"]["turn_id"] == f"turn-{label}"
        if label == "human":
            assert row["requested_by_person"] == "U_REQUESTER"
        elif label == "api":
            assert row["requested_by_person"] == api_owner
        else:
            assert row["requested_by_person"] is None


def test_parallel_hypothesis_input_inherits_parent_requester():
    requester = slack_requester("U_SENDER")
    input_obj = build_test_input(
        {"id": "hyp-1", "candidate_component": "cache", "statement": "cache is stale"},
        incident_id="CINC1",
        channel_name="inc-0001-staleprices",
        alert_text="alert",
        parent_investigation_id=str(uuid.uuid4()),
        child_run_id="child-1",
        data_scope=["logs"],
        available_sources=("logs",),
        started_at="2026-12-26T20:30:00Z",
        requester=requester,
    )
    assert input_obj["requester"]["person_id"] == "U_SENDER"
    assert input_obj["requester"]["source"] == "slack"


def test_investigation_requester_derivation_keeps_auto_distinct_from_api_origin():
    inv = {
        "trigger_class": "auto",
        "trigger_source": "alert",
        "origin": "api",
        "starter_id": None,
        "owner_id": "owner-should-not-be-used",
    }
    assert requester_for_investigation(inv) == auto_requester()


def test_investigation_requester_derivation_marks_a_raw_slack_id_unconfirmed():
    requester = requester_for_investigation({
        "trigger_class": "human",
        "trigger_source": "slack_mention",
        "starter_id": "U_SENDER",
    })

    assert requester["source"] == "slack"
    assert requester["person_id"] == "U_SENDER"
    assert requester["slack_user_id"] == "U_SENDER"
    assert requester["identity_confirmed"] is False
