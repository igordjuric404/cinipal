"""Unit and optional Postgres tests for M12-04 investigation trigger classes and unit counting."""

import os
from unittest.mock import MagicMock, patch

import pytest
from app import flow as flow_mod
from app import metering
from app.actor import ActorResult
from app.eventlog import EventLog
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, investigations, migrate


class _FakeSlack:
    def __init__(self, channel_names: dict[str, str] | None = None):
        self.channel_names = channel_names or {}
        self.posts: list[dict] = []
        self.updates: list[dict] = []
        self._seq = 0

    def conversations_join(self, channel: str):
        return {"ok": True}

    def conversations_info(self, channel: str):
        return {"channel": {"id": channel, "name": self.channel_names.get(channel, "inc-0001-alert")}}

    def conversations_history(self, channel: str, limit: int = 50):
        return {"messages": [{"text": "StalePrices alert firing", "user": "U_ALERT"}]}

    def users_info(self, user: str):
        return {"user": {"id": user, "is_bot": False, "name": "alice", "profile": {"email": "alice@example.com"}}}

    def chat_postMessage(self, **kwargs):
        self._seq += 1
        self.posts.append(kwargs)
        return {"ts": f"1000.{self._seq}"}

    def chat_update(self, **kwargs):
        self.updates.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        return {"ok": True}


def _make_flow(store, slack=None, actor_client=None, tmp_path=None):
    client = slack or _FakeSlack()
    log_path = str(tmp_path / "events.jsonl") if tmp_path else "/tmp/test-m12-04-events.jsonl"
    ev = EventLog(log_path, store=store, org_id=DEFAULT_ORG_ID)
    return flow_mod.Flow(
        client,
        "UBOT",
        "BBOT",
        ev,
        store=store,
        org_id=DEFAULT_ORG_ID,
        actor_client=actor_client,
    )


# ---------- classify_trigger matrix ----------


@pytest.mark.parametrize("source", ["slack_mention", "slack_dm", "web", "api_user", "judge"])
@pytest.mark.parametrize(
    "principal",
    [
        None,
        "person",
        {"kind": "person", "user_id": "person-1"},
        ActorResult(mapped=True, is_bot=False, user_id="person-1", role="member", principal_kind="person"),
    ],
)
def test_classify_trigger_human_sources(source, principal):
    assert metering.classify_trigger(source, principal) == "human"


@pytest.mark.parametrize("source", ["slack_mention", "slack_dm", "web", "api_user", "judge"])
@pytest.mark.parametrize(
    "principal",
    [
        "bot",
        "worker",
        "service_account",
        {"kind": "worker"},
        {"is_bot": True},
        ActorResult(mapped=False, is_bot=True, reason="bot"),
    ],
)
def test_classify_trigger_human_sources_reject_non_person_principals(source, principal):
    with pytest.raises(ValueError):
        metering.classify_trigger(source, principal)


@pytest.mark.parametrize("source", ["alert", "schedule"])
@pytest.mark.parametrize("principal", [None, "system", "alert", "schedule", "person"])
def test_classify_trigger_auto_sources(source, principal):
    assert metering.classify_trigger(source, principal) == "auto"


@pytest.mark.parametrize("principal", [None, "worker", {"kind": "worker", "id": "wrk-1"}])
def test_classify_trigger_worker_source(principal):
    assert metering.classify_trigger("worker", principal) == "worker"


@pytest.mark.parametrize("principal", ["person", "bot", "service_account"])
def test_classify_trigger_worker_rejects_non_worker_principals(principal):
    with pytest.raises(ValueError):
        metering.classify_trigger("worker", principal)


def test_classify_trigger_excludes_service_account_and_rejects_unknown():
    with pytest.raises(ValueError, match="service-account"):
        metering.classify_trigger("api_service", None)
    with pytest.raises(ValueError, match="service-account"):
        metering.classify_trigger("alert", {"kind": "service_account"})
    with pytest.raises(ValueError, match="unknown trigger source"):
        metering.classify_trigger("carrier_pigeon", None)


# ---------- Unit constraint & member attribution (in-memory) ----------


def test_unit_uniqueness_rejects_second_unit_in_memory():
    store = MemoryStore()
    inv = investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C_UNIQ",
        thread_ts="",
        trigger_class="auto",
        trigger_source="alert",
    )
    unit = metering.record_investigation_unit(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        trigger_class="auto",
        trigger_source="alert",
    )
    assert unit is not None
    assert unit["investigation_id"] == inv["id"]
    assert unit["trigger_class"] == "auto"
    assert unit["starter_id"] is None
    assert investigations.get_investigation(store, DEFAULT_ORG_ID, inv["id"])["metered"] is True

    # Second unit for the same investigation (even with a different class) must fail.
    with pytest.raises(metering.DuplicateInvestigationUnitError):
        metering.record_investigation_unit(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            trigger_class="human",
            trigger_source="slack_mention",
            starter_id="U_ALICE",
        )


def test_followup_unit_call_writes_nothing():
    store = MemoryStore()
    parent = investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="C_PAR", thread_ts="", trigger_class="auto", trigger_source="alert"
    )
    child = investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C_PAR",
        thread_ts="100.1",
        trigger_class="human",
        trigger_source="slack_mention",
        starter_id="person-alice",
        parent_investigation_id=parent["id"],
    )
    assert metering.record_investigation_unit(
        store,
        DEFAULT_ORG_ID,
        child["id"],
        trigger_class="human",
        trigger_source="slack_mention",
        starter_id="person-alice",
        parent_investigation_id=parent["id"],
    ) is None
    assert metering.get_investigation_unit(store, DEFAULT_ORG_ID, child["id"]) is None
    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "person-alice") == 0


def test_member_counter_counts_only_person_investigations_and_ignores_auto_and_worker():
    store = MemoryStore()
    other_org = create_org(store, "other-org")["id"]

    # Auto (alert + schedule) and Worker investigations have starter_id=None.
    for idx, (cls, src) in enumerate([("auto", "alert"), ("auto", "schedule"), ("worker", "worker")]):
        inv = investigations.create_investigation(
            store,
            DEFAULT_ORG_ID,
            slack_channel_id=f"C_NONHUMAN_{idx}",
            thread_ts="",
            trigger_class=cls,
            trigger_source=src,
            starter_id=metering.resolve_starter_id(cls, {"user_id": "person-alice"}, fallback_starter_id="U_ALICE"),
        )
        assert inv["starter_id"] is None
        metering.record_investigation_unit(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            trigger_class=cls,
            trigger_source=src,
            starter_id=None,
        )

    # Direct attempt to attach starter_id to auto/worker is rejected.
    with pytest.raises(ValueError, match="starter_id"):
        investigations.create_investigation(
            store, DEFAULT_ORG_ID, trigger_class="auto", trigger_source="alert", starter_id="person-alice"
        )
    with pytest.raises(ValueError, match="starter_id"):
        investigations.create_investigation(
            store, DEFAULT_ORG_ID, trigger_class="worker", trigger_source="worker", starter_id="person-alice"
        )

    # Human investigations increment Alice's counter in DEFAULT_ORG_ID only.
    for idx, src in enumerate(["web", "api_user"]):
        inv = investigations.create_investigation(
            store,
            DEFAULT_ORG_ID,
            slack_channel_id=f"C_HUMAN_{idx}",
            thread_ts="",
            trigger_class="human",
            trigger_source=src,
            starter_id="person-alice",
        )
        metering.record_investigation_unit(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            trigger_class="human",
            trigger_source=src,
            starter_id="person-alice",
        )

    # Alice in another org does not leak into DEFAULT_ORG_ID.
    other_inv = investigations.create_investigation(
        store, other_org, trigger_class="human", trigger_source="web", starter_id="person-alice"
    )
    metering.record_investigation_unit(
        store, other_org, other_inv["id"], trigger_class="human", trigger_source="web", starter_id="person-alice"
    )

    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "person-alice") == 2
    assert metering.count_member_investigations(store, other_org, "person-alice") == 1
    assert metering.count_units_by_class(store, DEFAULT_ORG_ID) == {"human": 2, "auto": 2, "worker": 1}


# ---------- Flow integration: run_incident, judge button, and follow-up mentions ----------


def test_flow_alert_run_incident_and_followup_mention_land_tokens_on_parent(tmp_path):
    store = MemoryStore()
    slack = _FakeSlack({"C_INC1": "inc-0001-staleprices"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    # Run background threads synchronously for deterministic testing.
    flow.start = lambda target, *args: target(*args)

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout):
        if turn == "investigate":
            on_line({"type": "system", "subtype": "init", "session_id": "sess-1", "apiKeySource": "none"})
            res = {
                "type": "cinipal_result",
                "ok": True,
                "turn": "investigate",
                "session_id": "sess-1",
                "usage": {"input_tokens": 1000, "output_tokens": 200},
                "num_turns": 2,
                "duration_ms": 1500,
                "result": {
                    "summary": "Prices are stale",
                    "root_cause": {"component": "orders-sync", "detail": "lag"},
                    "fix": {"action": "none", "target": "orders-sync", "reason": "observe"},
                },
            }
            on_line(res)
            return res
        res = {
            "type": "cinipal_result",
            "ok": True,
            "turn": "ask",
            "session_id": "sess-1",
            "usage": {"input_tokens": 400, "output_tokens": 100},
            "num_turns": 1,
            "duration_ms": 800,
            "result": {"answer": "Because the cache expired.", "evidence": []},
        }
        on_line(res)
        return res

    with patch.object(flow_mod, "run_turn", side_effect=fake_run_turn):
        flow.run_incident("C_INC1", "inc-0001-staleprices")

        root_inv = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_INC1", "")
        assert root_inv is not None
        assert root_inv["trigger_class"] == "auto"
        assert root_inv["trigger_source"] == "alert"
        assert root_inv["starter_id"] is None
        assert root_inv["metered"] is True
        assert len(metering.list_investigation_units(store, DEFAULT_ORG_ID)) == 1

        # Follow-up @mention in the incident channel: must NOT write a second unit,
        # must set parent_investigation_id, and must land tokens on root_inv.
        flow.on_mention(
            {"channel": "C_INC1", "ts": "2000.1", "user": "U_ALICE", "text": "<@UBOT> why did this happen?"},
            "slack",
        )

    units = metering.list_investigation_units(store, DEFAULT_ORG_ID)
    assert len(units) == 1
    assert units[0]["investigation_id"] == root_inv["id"]
    assert units[0]["trigger_class"] == "auto"
    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "U_ALICE") == 0

    followup_inv = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_INC1", "2000.1")
    assert followup_inv is not None
    assert followup_inv["parent_investigation_id"] == root_inv["id"]
    assert followup_inv["metered"] is False

    # Tokens from both investigate (1000+200) and ask follow-up (400+100) land on root_inv!
    parent_usage = metering.get_run_usage(store, DEFAULT_ORG_ID, investigation_id=root_inv["id"])
    assert len(parent_usage["events"]) == 2
    assert parent_usage["input_tokens"] == 1400
    assert parent_usage["output_tokens"] == 300
    assert metering.list_usage_events(store, DEFAULT_ORG_ID, investigation_id=followup_inv["id"]) == []


def test_flow_new_mention_without_open_investigation_writes_one_unit_then_followup_writes_none(tmp_path):
    store = MemoryStore()
    slack = _FakeSlack({"C_NEW": "inc-0002-manual"})
    actor_client = MagicMock()
    actor_client.resolve.return_value = ActorResult(
        mapped=True,
        is_bot=False,
        user_id="person-bob",
        org_id=DEFAULT_ORG_ID,
        email="bob@example.com",
        role="member",
        can_approve=True,
        principal_kind="person",
    )
    flow = _make_flow(store, slack=slack, actor_client=actor_client, tmp_path=tmp_path)
    flow.start = lambda target, *args: target(*args)
    flow.sessions["C_NEW"] = "sess-manual"

    def fake_ask_turn(cid, turn, input_obj, on_line, name, timeout):
        res = {
            "type": "cinipal_result",
            "ok": True,
            "turn": "ask",
            "session_id": "sess-manual",
            "usage": {"input_tokens": 300, "output_tokens": 50},
            "num_turns": 1,
            "duration_ms": 500,
            "result": {"answer": "Checked logs.", "evidence": []},
        }
        on_line(res)
        return res

    with patch.object(flow_mod, "run_turn", side_effect=fake_ask_turn):
        # First mention with NO existing investigation in C_NEW -> new human investigation + 1 unit.
        flow.on_mention(
            {"channel": "C_NEW", "ts": "3000.1", "user": "U_BOB", "text": "<@UBOT> check checkout errors"},
            "slack",
        )
        # Second mention in the SAME thread -> follow-up, 0 new units, tokens land on first investigation.
        flow.on_mention(
            {
                "channel": "C_NEW",
                "ts": "3000.2",
                "thread_ts": "3000.1",
                "user": "U_BOB",
                "text": "<@UBOT> what about retries?",
            },
            "slack",
        )

    units = metering.list_investigation_units(store, DEFAULT_ORG_ID)
    assert len(units) == 1
    assert units[0]["trigger_class"] == "human"
    assert units[0]["trigger_source"] == "slack_mention"
    assert units[0]["starter_id"] == "person-bob"
    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "person-bob") == 1

    inv = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_NEW", "3000.1")
    assert inv is not None
    assert inv["metered"] is True
    assert inv["parent_investigation_id"] is None

    usage = metering.get_run_usage(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    assert len(usage["events"]) == 2
    assert usage["input_tokens"] == 600
    assert usage["output_tokens"] == 100


def test_flow_judge_button_incident_classified_as_human(tmp_path):
    store = MemoryStore()
    slack = _FakeSlack({"C_JUDGE": "inc-0003-judge"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.get_judge_starter = lambda cid: "U_JUDGE_USER" if cid == "C_JUDGE" else None

    def fake_investigate(cid, turn, input_obj, on_line, name, timeout):
        on_line({"type": "system", "subtype": "init", "session_id": "sess-j", "apiKeySource": "none"})
        res = {
            "type": "cinipal_result",
            "ok": True,
            "turn": "investigate",
            "session_id": "sess-j",
            "usage": {"input_tokens": 500, "output_tokens": 100},
            "num_turns": 1,
            "duration_ms": 600,
            "result": {
                "summary": "Judge fault",
                "root_cause": {"component": "orders-sync", "detail": "fault"},
                "fix": {"action": "none", "target": "orders-sync", "reason": "none"},
            },
        }
        on_line(res)
        return res

    with patch.object(flow_mod, "run_turn", side_effect=fake_investigate):
        flow.run_incident("C_JUDGE", "inc-0003-judge")

    inv = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_JUDGE", "")
    assert inv is not None
    assert inv["trigger_class"] == "human"
    assert inv["trigger_source"] == "judge"
    assert inv["starter_id"] == "U_JUDGE_USER"
    assert inv["metered"] is True
    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "U_JUDGE_USER") == 1


# ---------- Migration & optional Postgres constraint test ----------


def test_migration_1204_is_registered_and_defines_constraints():
    versions = {ver: path for ver, _name, path in migrate.list_migration_files()}
    assert "1204" in versions
    sql = versions["1204"].read_text(encoding="utf-8")
    assert "ALTER TABLE investigations" in sql
    assert "trigger_class" in sql
    assert "trigger_source" in sql
    assert "starter_id" in sql
    assert "parent_investigation_id" in sql
    assert "metered" in sql
    assert "CREATE TABLE IF NOT EXISTS investigation_units" in sql
    assert "org_id uuid NOT NULL REFERENCES orgs(id)" in sql
    assert "UNIQUE (investigation_id)" in sql
    assert "api_service" not in sql


def test_unit_uniqueness_and_starter_constraint_against_postgres():
    """Run against Postgres when TEST_DATABASE_URL / DATABASE_URL is configured in test compose."""
    db_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not db_url:
        pytest.skip("Postgres not configured in test compose (set TEST_DATABASE_URL or DATABASE_URL)")

    try:
        migrate.apply_migrations(db_url)
    except Exception as exc:
        pytest.skip(f"Postgres unavailable: {exc}")

    store = PostgresStore(db_url)
    inv = investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        trigger_class="human",
        trigger_source="web",
        starter_id="pg-person-1",
    )
    unit = metering.record_investigation_unit(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        trigger_class="human",
        trigger_source="web",
        starter_id="pg-person-1",
    )
    assert unit is not None
    assert investigations.get_investigation(store, DEFAULT_ORG_ID, inv["id"])["metered"] is True

    # Postgres UNIQUE (investigation_id) rejects a second unit.
    with pytest.raises(metering.DuplicateInvestigationUnitError):
        metering.record_investigation_unit(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            trigger_class="auto",
            trigger_source="alert",
        )

    assert metering.count_member_investigations(store, DEFAULT_ORG_ID, "pg-person-1") >= 1

    # Clean up test rows so repeated runs stay tidy.
    with store.connection() as conn:
        conn.execute("DELETE FROM investigation_units WHERE investigation_id = %s", (inv["id"],))
        conn.execute("DELETE FROM investigations WHERE id = %s", (inv["id"],))
