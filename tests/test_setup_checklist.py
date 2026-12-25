"""Unit tests for M10-15: setup-checklist gate and connection health."""

from app import setup_checklist as S
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store import events as store_events
from app.store import knowledge as store_knowledge
from connectors.store import InMemoryConnectionStore
from conftest import ROOT

ORG = DEFAULT_ORG_ID


class FakeSlackClient:
    def __init__(self):
        self.posted = []
        self.ephemerals = []
        self.joined = []

    def chat_postMessage(self, **kwargs):
        ts = f"1700000000.{len(self.posted) + 1:06d}"
        self.posted.append({**kwargs, "ts": ts})
        return {"ts": ts}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}

    def chat_update(self, **_kwargs):
        return {"ok": True}

    def conversations_join(self, *, channel):
        self.joined.append(channel)
        return {"ok": True}

    def conversations_info(self, *, channel):
        return {"channel": {"id": channel, "name": "inc-0001-staleprices"}}

    def users_info(self, *, user):
        return {"user": {"id": user, "is_bot": False, "team_id": "T1"}}


def make_flow(tmp_path, connection_store=None, required=("orders-sync",)):
    store = MemoryStore()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store)
    client = FakeSlackClient()
    flow = Flow(
        client,
        "UBOT",
        "BBOT",
        events,
        store=store,
        connection_store=connection_store,
        setup_required_integrations=required,
    )
    return flow, client, store


def make_connection(connections, name, plugin="orders-sync", status="healthy"):
    row = connections.create_connection(ORG, name, plugin, (), {"base_url": "http://orders-sync:8080"})
    if status != "unverified":
        connections.record_health(
            ORG,
            row.id,
            ok=status == "healthy",
            detail_redacted="checked",
            latency_ms=3,
            status=status,
        )
        row = connections.get_connection(row.id, org_id=ORG)
    return row


def connect_accessories(blocks):
    return [
        block["accessory"] for block in blocks
        if (block.get("accessory") or {}).get("action_id") == "connect_integration"
    ]


def test_gate_decision_table_for_required_integrations_and_indexing():
    rows = [
        {"integration": "slack", "status": "healthy"},
        {"integration": "orders-sync", "status": "healthy"},
    ]
    ready = S.evaluate(rows, True, required=("slack", "orders-sync"))
    assert ready["ready"] is True
    assert ready["missing"] == []

    disconnected = S.evaluate(
        [rows[0], {"integration": "orders-sync", "status": "unverified"}],
        True,
        required=("slack", "orders-sync"),
    )
    assert disconnected["ready"] is False
    assert disconnected["missing"][0]["integration"] == "orders-sync"
    assert disconnected["missing"][0]["status"] == "not_connected"

    attention = S.evaluate(
        [rows[0], {"integration": "orders-sync", "status": "unhealthy"}],
        True,
        required=("slack", "orders-sync"),
    )
    assert attention["missing"][0]["status"] == "needs_attention"

    one_good_instance = S.evaluate(
        [rows[0], rows[1], {"integration": "orders-sync", "status": "unverified"}],
        True,
        required=("slack", "orders-sync"),
    )
    assert one_good_instance["integrations"]["orders-sync"]["status"] == "connected"

    still_indexing = S.evaluate(rows, False, required=("slack", "orders-sync"))
    assert still_indexing["ready"] is False
    assert still_indexing["missing"] == []


def test_open_checklist_closes_only_when_indexing_is_done():
    store = MemoryStore()
    connections = InMemoryConnectionStore()
    make_connection(connections, "orders-sync-main")
    S.put_state(store, ORG, "open")

    first = S.refresh_checklist(
        store,
        ORG,
        connection_store=connections,
        required=("orders-sync",),
        indexing_complete=False,
    )
    assert first["open"] is True
    assert first["ready"] is False
    assert first["indexing_complete"] is False

    second = S.refresh_checklist(
        store,
        ORG,
        connection_store=connections,
        required=("orders-sync",),
        indexing_complete=True,
    )
    assert second["ready"] is True
    assert second["state"] == "closed"
    assert second["open"] is False
    assert second["closed_at"] is not None


def test_alert_channel_gets_checklist_and_no_investigation_starts(tmp_path):
    connections = InMemoryConnectionStore()
    make_connection(connections, "orders-sync-main", status="unverified")
    flow, slack, store = make_flow(tmp_path, connections)
    S.put_state(store, ORG, "open")
    started = []
    flow.start = lambda target, *args: started.append((target, args))

    flow.on_channel_created({"id": "C-SETUP", "name": "inc-0001-staleprices"})

    assert started == []
    assert slack.joined == ["C-SETUP"]
    assert len(slack.posted) == 1
    posted = slack.posted[0]
    assert "Setup is not complete" in posted["text"]
    assert connect_accessories(posted["blocks"])
    refused = store_events.list_events(store, ORG, incident_id="C-SETUP", event_type="investigation_refused")
    assert len(refused) == 1
    assert refused[0]["data"]["reason"] == "setup_checklist_open"
    assert refused[0]["data"]["missing_integrations"] == ["orders-sync"]


def test_closed_checklist_lets_next_alert_start(tmp_path):
    connections = InMemoryConnectionStore()
    make_connection(connections, "orders-sync-main")
    flow, _slack, store = make_flow(tmp_path, connections)
    S.put_state(store, ORG, "open")
    store_knowledge.put_document_version(store, ORG, path="runbooks/test.md", body="# Test\n\nBody.")
    decision = S.refresh_checklist(store, ORG, connection_store=connections, required=("orders-sync",))
    assert decision["state"] == "closed"
    started = []
    flow.start = lambda target, *args: started.append((target, args))

    flow.on_channel_created({"id": "C-READY", "name": "inc-0002-staleprices"})

    assert started == [(flow.run_incident, ("C-READY", "inc-0002-staleprices"))]


def test_mention_posts_checklist_instead_of_starting_a_question(tmp_path):
    connections = InMemoryConnectionStore()
    make_connection(connections, "orders-sync-main", status="unverified")
    flow, slack, store = make_flow(tmp_path, connections)
    S.put_state(store, ORG, "open")
    flow.channel_name = lambda cid: "inc-0001-staleprices"
    started = []
    flow.start = lambda target, *args: started.append((target, args))

    flow.on_mention(
        {"channel": "C-SETUP", "ts": "1700000000.000100", "user": "U-HUMAN", "text": "<@UBOT> why?"},
        "test",
    )

    assert started == []
    assert len(slack.posted) == 1
    assert slack.posted[0]["thread_ts"] == "1700000000.000100"
    assert connect_accessories(slack.posted[0]["blocks"])
    refused = store_events.list_events(store, ORG, incident_id="C-SETUP", event_type="investigation_refused")
    assert refused[0]["data"]["reason"] == "setup_checklist_open"
    assert refused[0]["data"]["ts"] == "1700000000.000100"


def test_connection_health_counts_and_detail_redaction():
    store = MemoryStore()
    connections = InMemoryConnectionStore()
    healthy = make_connection(connections, "orders-sync-main")
    unhealthy = make_connection(connections, "orders-sync-eu", status="unhealthy")
    connections.record_health(
        ORG,
        unhealthy.id,
        ok=False,
        detail_redacted="remote rejected xoxb-1234-abcd-token",
        latency_ms=8,
        status="unhealthy",
    )
    assert healthy.status == "healthy"

    counts, details = S.connection_health_view(store, ORG, connection_store=connections)

    assert counts["orders-sync"] == {"connected": 1, "needs_attention": 1}
    rendered = str(details)
    assert "xoxb-1234-abcd-token" not in rendered
    assert "[redacted]" in rendered


def test_health_view_does_not_double_count_a_real_row_matching_a_synthetic_row():
    store = MemoryStore()
    connections = InMemoryConnectionStore()
    make_connection(connections, "slack-main", plugin="slack")
    synthetic = {"id": "slack", "name": "slack", "integration": "slack", "status": "healthy"}

    counts, details = S.connection_health_view(store, ORG, connection_store=connections, extra_rows=(synthetic,))

    assert counts["slack"] == {"connected": 1, "needs_attention": 0}
    assert len(details) == 1


def test_migration_contains_setup_checklist_shape():
    sql = (ROOT / "db" / "migrations" / "1015_setup_checklist.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.split()).lower()
    assert "create table if not exists setup_checklist" in compact
    assert "org_id uuid not null primary key references orgs(id)" in compact
    assert "check (state in ('open', 'closed'))" in compact
    assert "closed_at timestamptz" in compact


def test_connect_click_replies_ephemerally_without_starting_work(tmp_path):
    flow, slack, _store = make_flow(tmp_path, InMemoryConnectionStore())
    flow.on_connect_click({
        "actions": [{"value": "orders-sync"}],
        "user": {"id": "U-HUMAN"},
        "channel": {"id": "C-SETUP"},
    })
    assert slack.ephemerals
    assert "orders-sync" in slack.ephemerals[0]["text"]


class FakeBoltApp:
    def __init__(self, *, token):
        self.token = token
        self.client = FakeSlackClient()

    def event(self, *_args):
        return lambda fn: fn

    def action(self, *_args):
        return lambda fn: fn

    def view(self, *_args):
        return lambda fn: fn

    def command(self, *_args):
        return lambda fn: fn

    def dispatch(self, *_args):
        raise AssertionError("not used by the health endpoint test")


class FakeSocketClient:
    def is_connected(self):
        return True


class FakeSocketModeHandler:
    def __init__(self, *_args):
        self.client = FakeSocketClient()


def test_healthz_default_shape_is_unchanged_and_connections_detail_adds_counts(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main as main_mod

    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-test")
    monkeypatch.setenv("SLACK_TEAM_DOMAIN", "test")
    monkeypatch.setenv("KNOWLEDGE_SEARCH_TOKEN", "test-token-test-token")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))
    monkeypatch.setattr(main_mod, "App", FakeBoltApp)
    monkeypatch.setattr(main_mod, "SocketModeHandler", FakeSocketModeHandler)

    connections = InMemoryConnectionStore()
    make_connection(connections, "orders-sync-main")
    make_connection(connections, "orders-sync-eu", status="unhealthy")
    _handler, api, _judge = main_mod.build(
        {"user_id": "UBOT", "bot_id": "BBOT"},
        store=MemoryStore(),
        connection_store=connections,
    )
    client = TestClient(api)

    plain = client.get("/healthz")
    assert plain.status_code == 200
    assert set(plain.json()) == {"ok", "socket_mode", "bot_user_id", "team_domain"}

    detailed = client.get("/healthz", params={"detail": "connections"})
    assert detailed.status_code == 200
    body = detailed.json()
    assert set(body) == {"ok", "socket_mode", "bot_user_id", "team_domain", "connections", "connection_details"}
    assert body["connections"]["slack"] == {"connected": 1, "needs_attention": 0}
    assert body["connections"]["orders-sync"] == {"connected": 1, "needs_attention": 1}

