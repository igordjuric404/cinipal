"""Unit tests for M05-05: Sentry, pulled alerts, and CloudWatch alert sources."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID, MemoryStore
from connectors.base import ConnectorPlugin, HealthResult, ToolDef
from connectors.store import InMemoryConnectionStore
from control.app import create_app
from control.ingest.cloudwatch import (
    CLOUDWATCH_DISABLED_MESSAGE,
    cloudwatch_transition_from_alarm,
    cloudwatch_transitions_from_payload,
)
from control.ingest.poller import poll_connection
from control.ingest.store import MemoryAlertStore, generate_ingest_token, hash_ingest_token
from control.settings import Settings
from control.store import MemoryAuthStore
from tools.registry import InMemoryToolRegistry
from tools.server import ConnectorReadOutput, ToolServer

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_client(tmp_path: Path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    alert_store = MemoryAlertStore()
    app = create_app(settings, MemoryAuthStore(), DEFAULT_ORG_ID, alert_store=alert_store)
    return TestClient(app, base_url=settings.public_url), alert_store, app


class FakePullConnector:
    def __init__(self, responses: list[dict]):
        self.responses = list(responses)
        self.calls: list[tuple[str, dict]] = []

    def tools(self):
        return [{"name": "alerts_list", "kind": "read"}]

    def read(self, tool: str, arguments: dict):
        self.calls.append((tool, dict(arguments)))
        if not self.responses:
            raise AssertionError("unexpected poll read")
        return self.responses.pop(0)


POLL_TEMPLATE = {
    "items_path": "alerts",
    "id": "id",
    "fingerprint": "fingerprint",
    "time": "time",
    "action": "action",
    "action_map": {"firing": "fire", "resolved": "resolve"},
    "labels": "labels",
    "annotations": "annotations",
}


def poll_alert(alert_id: str, fingerprint: str, time: str, action: str = "firing") -> dict:
    return {
        "id": alert_id,
        "fingerprint": fingerprint,
        "time": time,
        "action": action,
        "labels": {"alertname": "PulledAlert", "service": "orders-sync"},
        "annotations": {"summary": "pulled synthetic alert"},
    }


def make_poll_connection(store: MemoryAlertStore, **kwargs):
    return store.create_connection(
        DEFAULT_ORG_ID,
        name=kwargs.pop("name", "pulled-source"),
        kind=kwargs.pop("kind", "poller"),
        template=kwargs.pop("template", POLL_TEMPLATE),
        token_hash=hash_ingest_token("poll-token"),
        poll_every_s=kwargs.pop("poll_every_s", 60),
        poll_config=kwargs.pop("poll_config", {"tool": "alerts_list", "arguments": {"project": "orders"}}),
        **kwargs,
    )


def test_migration_0504_poll_columns_and_alert_poll_task_kind() -> None:
    sql = (ROOT / "db" / "migrations" / "0504_additional_alert_sources.sql").read_text(encoding="utf-8").lower()
    assert "poll_every_s integer" in sql
    assert "poll_cursor jsonb" in sql
    assert "poll_config jsonb" in sql
    assert "'alert_poll'" in sql
    assert "tasks_kind_check" in sql


def test_sentry_internal_integration_manifest_and_template() -> None:
    manifest = json.loads((ROOT / "control" / "integrations" / "sentry.json").read_text(encoding="utf-8"))
    assert manifest["cinipal"]["kind"] == "sentry"
    assert manifest["cinipal"]["alert_rule_action_enabled"] is True
    assert manifest["cinipal"]["endpoint_template"] == "/hooks/alerts/{connection_id}"
    elements = manifest["schema"]["elements"]
    assert any(element["type"] == "alert-rule-action" for element in elements)
    template = manifest["cinipal"]["template"]
    assert template["action_map"]["created"] == "fire"
    assert template["action_map"]["resolved"] == "resolve"
    assert "data.issue.id" in template["fingerprint"]


def test_sentry_created_and_resolved_payloads_share_fingerprint(tmp_path: Path) -> None:
    client, alert_store, _app = make_client(tmp_path)
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name="sentry-internal",
        kind="sentry",
        token_hash=hash_ingest_token(token),
    )
    created = {
        "action": "created",
        "data": {
            "issue": {
                "id": "sentry-issue-42",
                "title": "TypeError in checkout",
                "lastSeen": "2026-12-20T14:00:00Z",
            }
        },
    }
    resolved = {
        "action": "resolved",
        "data": {
            "issue": {
                "id": "sentry-issue-42",
                "title": "TypeError in checkout",
                "lastSeen": "2026-12-20T15:00:00Z",
            }
        },
    }
    headers = {"Authorization": f"Bearer {token}"}
    first = client.post(f"/hooks/alerts/{conn.id}", json=created, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["alerts"][0]["action"] == "fire"
    second = client.post(f"/hooks/alerts/{conn.id}", json=resolved, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["alerts"][0]["action"] == "resolve"

    rows = alert_store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
    assert len(rows) == 2
    assert {row.action for row in rows} == {"fire", "resolve"}
    assert {row.fingerprint for row in rows} == {"sentry-issue-42"}


def test_sentry_metric_alert_epoch_timestamp_maps_to_fire() -> None:
    from control.ingest.alerts import render_alert_payload

    payload = {
        "action": "triggered",
        "data": {
            "metric_alert": {
                "id": "metric-7",
                "date_detected": "2026-12-20T14:10:00Z",
            },
            "event": {
                "event_id": "event-9",
                "issue_id": "issue-7",
                "timestamp": 1797756600.0,
            },
        },
    }
    alerts = render_alert_payload(payload, None, kind="sentry")
    assert len(alerts) == 1
    assert alerts[0].source_id == "metric-7"
    assert alerts[0].fingerprint == "metric-7"
    assert alerts[0].action == "fire"
    assert alerts[0].alert_time.isoformat().startswith("2026-12-20T14:10:00")


def test_poll_with_no_new_alerts_writes_nothing_and_does_not_advance_cursor() -> None:
    store = MemoryAlertStore()
    conn = make_poll_connection(store)
    reader = FakePullConnector([{"alerts": []}])

    outcome = poll_connection(store, DEFAULT_ORG_ID, conn, reader)

    assert outcome.status == "ok"
    assert outcome.received == 0
    assert outcome.stored == 0
    assert outcome.cursor_advanced is False
    assert store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id) == []
    assert store.get_connection(DEFAULT_ORG_ID, conn.id).poll_cursor == {}
    assert reader.calls[0][0] == "alerts_list"


def test_poll_two_new_alerts_writes_two_rows_and_advances_cursor_once() -> None:
    class CountingStore(MemoryAlertStore):
        def __init__(self):
            super().__init__()
            self.cursor_updates = 0

        def update_poll_cursor(self, org_id, connection_id, cursor):
            self.cursor_updates += 1
            return super().update_poll_cursor(org_id, connection_id, cursor)

    store = CountingStore()
    conn = make_poll_connection(store)
    reader = FakePullConnector([
        {
            "alerts": [
                poll_alert("pull-1", "fp-pull", "2026-12-20T12:00:00Z"),
                poll_alert("pull-2", "fp-pull", "2026-12-20T12:01:00Z", "resolved"),
            ]
        }
    ])

    outcome = poll_connection(store, DEFAULT_ORG_ID, conn, reader)

    assert outcome.received == 2
    assert outcome.stored == 2
    assert outcome.duplicates == 0
    assert outcome.cursor_advanced is True
    assert store.cursor_updates == 1
    rows = store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
    assert len(rows) == 2
    assert {row.action for row in rows} == {"fire", "resolve"}
    updated = store.get_connection(DEFAULT_ORG_ID, conn.id)
    assert updated.poll_cursor["time"] == "2026-12-20T12:01:00+00:00"


def test_timestamp_overlap_preserves_late_and_same_time_alerts() -> None:
    store = MemoryAlertStore()
    connection = make_poll_connection(store)
    original = poll_alert("first", "first", "2026-12-20T12:00:00Z")
    reader = FakePullConnector([
        {"alerts": [original]},
        {"alerts": [original, poll_alert("same", "same", "2026-12-20T12:00:00Z"),
                    poll_alert("late", "late", "2026-12-20T11:58:00Z")]},
    ])
    assert poll_connection(store, DEFAULT_ORG_ID, connection, reader).stored == 1
    connection = store.get_connection(DEFAULT_ORG_ID, connection.id)
    second = poll_connection(store, DEFAULT_ORG_ID, connection, reader)
    assert (second.stored, second.duplicates, second.cursor_advanced) == (2, 1, False)
    assert reader.calls[-1][1]["cursor"]["time"] == "2026-12-20T11:50:00+00:00"


def test_retried_poll_after_crash_does_not_duplicate_rows() -> None:
    class CrashOnceStore(MemoryAlertStore):
        def __init__(self):
            super().__init__()
            self.fail_cursor_update = True

        def update_poll_cursor(self, org_id, connection_id, cursor):
            if self.fail_cursor_update:
                raise RuntimeError("simulated worker kill before cursor commit")
            return super().update_poll_cursor(org_id, connection_id, cursor)

    store = CrashOnceStore()
    conn = make_poll_connection(store)
    response = {
        "alerts": [
            poll_alert("pull-1", "fp-pull", "2026-12-20T12:00:00Z"),
            poll_alert("pull-2", "fp-pull", "2026-12-20T12:01:00Z"),
        ]
    }

    with pytest.raises(RuntimeError, match="simulated worker kill"):
        poll_connection(store, DEFAULT_ORG_ID, conn, FakePullConnector([dict(response)]))
    assert len(store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)) == 2
    assert store.get_connection(DEFAULT_ORG_ID, conn.id).poll_cursor == {}

    store.fail_cursor_update = False
    retry = poll_connection(store, DEFAULT_ORG_ID, conn, FakePullConnector([dict(response)]))
    assert retry.stored == 0
    assert retry.duplicates == 2
    assert retry.cursor_advanced is True
    assert len(store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)) == 2


def test_cloudwatch_describe_alarm_transitions_from_fixtures() -> None:
    alarm = cloudwatch_transition_from_alarm(fixture("cloudwatch_alarm.json"))
    assert alarm is not None
    assert alarm.action == "fire"
    assert alarm.labels["alertname"] == "OrdersSyncErrors"
    assert alarm.labels["service"] == "orders-sync"
    assert alarm.fingerprint == "cloudwatch:OrdersSyncErrors"

    ok = cloudwatch_transition_from_alarm(fixture("cloudwatch_ok.json"))
    assert ok is not None
    assert ok.action == "resolve"
    assert ok.fingerprint == alarm.fingerprint

    insufficient = cloudwatch_transition_from_alarm(fixture("cloudwatch_insufficient_data.json"))
    assert insufficient is None


def test_cloudwatch_eventbridge_transition_fixture() -> None:
    transitions = cloudwatch_transitions_from_payload(fixture("cloudwatch_eventbridge_alarm.json"))
    assert len(transitions) == 1
    item = transitions[0]
    assert item.action == "fire"
    assert item.source_id == "c4c1c1c9-6542-e61b-6ef0-8c4d36933a92"
    assert item.labels["alertname"] == "ServerCpuTooHigh"
    assert item.labels["service"] == "orders-sync"
    assert item.alert_time.isoformat().startswith("2026-12-20T15:05:00")


class FakeConnectionStore:
    def __init__(self, rows):
        self.rows = list(rows)

    def list_connections(self, org_id):
        return list(self.rows)


def test_cloudwatch_poll_disabled_with_clear_message_without_aws_connector() -> None:
    store = MemoryAlertStore()
    conn = make_poll_connection(
        store,
        name="cloudwatch-alarms",
        kind="cloudwatch",
        template={},
        poll_config={"tool": "cloudwatch_describe_alarms", "arguments": {}},
    )

    def forbidden_reader(*args):
        raise AssertionError("reader must not be called when AWS is disconnected")

    outcome = poll_connection(
        store,
        DEFAULT_ORG_ID,
        conn,
        forbidden_reader,
        connection_store=FakeConnectionStore([]),
    )
    assert outcome.status == "disabled"
    assert outcome.message == CLOUDWATCH_DISABLED_MESSAGE
    updated = store.get_connection(DEFAULT_ORG_ID, conn.id)
    assert updated.last_health_status == "unhealthy"
    assert CLOUDWATCH_DISABLED_MESSAGE in updated.last_health_errors


def test_cloudwatch_poll_writes_alarm_transition_when_aws_is_connected() -> None:
    store = MemoryAlertStore()
    conn = make_poll_connection(
        store,
        name="cloudwatch-alarms",
        kind="cloudwatch",
        template={},
        poll_config={"tool": "cloudwatch_describe_alarms", "arguments": {}},
    )
    aws_row = SimpleNamespace(plugin="aws", status="healthy", disabled_at=None, config={})

    class CloudWatchReader:
        def tools(self):
            return [SimpleNamespace(name="cloudwatch_describe_alarms", read_only=True)]

        def read(self, tool, arguments):
            assert tool == "cloudwatch_describe_alarms"
            return {"MetricAlarms": [fixture("cloudwatch_alarm.json")]}

    outcome = poll_connection(
        store,
        DEFAULT_ORG_ID,
        conn,
        CloudWatchReader(),
        connection_store=FakeConnectionStore([aws_row]),
    )
    assert outcome.status == "ok"
    assert outcome.stored == 1
    rows = store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
    assert len(rows) == 1
    assert rows[0].action == "fire"
    assert rows[0].labels["alertname"] == "OrdersSyncErrors"


def test_no_unauthenticated_cloudwatch_or_poller_ingest_routes(tmp_path: Path) -> None:
    from fastapi.routing import iter_route_contexts

    _client, _store, app = make_client(tmp_path)
    post_routes = [
        route.path
        for route in iter_route_contexts(app.routes)
        if "POST" in set(getattr(route, "methods", ()) or ())
    ]
    source_specific = [
        path for path in post_routes
        if ("cloudwatch" in path.lower() or "poll" in path.lower()) and not path.startswith("/hooks/alerts/")
    ]
    assert source_specific == []
    assert "/hooks/alerts/{connection_id}" in post_routes


class StubPlugin(ConnectorPlugin):
    plugin_id = "stub"
    config_schema = {"type": "object"}

    def health(self, config, secrets):
        return HealthResult(ok=True)

    def tools(self):
        return [ToolDef(name="alerts_list", kind="read", input_schema={"type": "object"})]


def test_tool_server_read_for_job_uses_declared_read_tool_without_turn_token() -> None:
    org = DEFAULT_ORG_ID
    evidence_store = MemoryStore()
    registry = InMemoryToolRegistry()
    connections = InMemoryConnectionStore()
    conn = connections.create_connection(
        org,
        "stub-api",
        "stub",
        (),
        {"base_url": "http://stub.local/alerts"},
    )
    conn = connections.update_connection(
        conn.id,
        org,
        name=conn.name,
        plugin=conn.plugin,
        environments=conn.environments,
        config=conn.config,
        status="healthy",
    )
    connections.add_destination(org, conn.id, host="stub.local", port=80, scheme="http", approved_by="test")
    calls = []

    def handler(ctx):
        calls.append((ctx.tool, dict(ctx.arguments)))
        return ConnectorReadOutput(text=json.dumps({"alerts": []}), row_count=0)

    server = ToolServer(
        tool_registry=registry,
        evidence_store=evidence_store,
        connection_store=connections,
        connectors={"alerts_list": handler},
        plugins={"stub": StubPlugin()},
    )
    output = server.read_for_job(org, conn.id, "alerts_list", {"cursor": {"time": "2026-12-20T00:00:00Z"}})
    assert json.loads(output.text) == {"alerts": []}
    assert calls == [("alerts_list", {"cursor": {"time": "2026-12-20T00:00:00Z"}})]

    with pytest.raises(Exception, match="not a declared read tool"):
        server.read_for_job(org, conn.id, "alerts_delete", {})


def test_alert_poll_task_kind_and_reschedule_keep_recurring_job_open() -> None:
    from datetime import datetime, timezone

    from app.store import tasks as store_tasks

    store = MemoryStore()
    wake = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    row = store_tasks.upsert_alert_poll_task(store, DEFAULT_ORG_ID, "conn-1", wake_at=wake)
    assert row["kind"] == "alert_poll"
    assert row["state"] == "standby"
    assert "alert_poll" in store_tasks.TASK_KINDS

    running = store_tasks.transition_task(store, DEFAULT_ORG_ID, row["id"], "running", workflow_id="run-wf")
    assert running is not None
    later = datetime(2026, 12, 20, 12, 5, tzinfo=timezone.utc)
    rescheduled = store_tasks.reschedule_open_task(
        store,
        DEFAULT_ORG_ID,
        row["id"],
        wake_at=later,
        payload={"last_poll": {"status": "ok"}},
    )
    assert rescheduled is not None
    assert rescheduled["state"] == "standby"
    assert rescheduled["wake_at"] == later
    assert rescheduled["workflow_id"] is None
    assert rescheduled["payload"]["last_poll"] == {"status": "ok"}


def test_task_manager_alert_poll_execution_reschedules_instead_of_finishing() -> None:
    from datetime import datetime, timedelta, timezone

    from app.store import tasks as store_tasks
    from app.tasks import TaskManager

    alert_store = MemoryAlertStore()
    conn = make_poll_connection(alert_store)
    store = MemoryStore()
    clock_value = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    class Service:
        def __init__(self):
            self.alert_store = alert_store
            self.calls = 0

        def execute_task(self, task):
            self.calls += 1
            assert task["payload"]["connection_id"] == conn.id
            return {"status": "ok", "stored": 0, "poll_every_s": 60}

    service = Service()
    flow = SimpleNamespace(
        store=store,
        org_id=DEFAULT_ORG_ID,
        workflow=SimpleNamespace(use_dbos=False),
        alert_polls=service,
    )
    manager = TaskManager(flow, clock=lambda: clock_value)
    task = store_tasks.upsert_alert_poll_task(
        store,
        DEFAULT_ORG_ID,
        conn.id,
        wake_at=clock_value,
        payload={"poll_every_s": 60},
    )
    assert manager.begin(task["id"], "run-wf") is not None

    outcome = manager.execute_alert_poll(task["id"])

    assert outcome["continue"] is True
    assert service.calls == 1
    row = store_tasks.get_task(store, DEFAULT_ORG_ID, task["id"])
    assert row["state"] == "standby"
    assert row["workflow_id"] is None
    assert row["wake_at"] == clock_value + timedelta(seconds=60)
    assert row["payload"]["last_poll"]["status"] == "ok"


def test_describe_alarms_reader_uses_sts_session_and_paginates_without_network() -> None:
    from control.ingest.cloudwatch import DescribeAlarmsReader

    class FakeSts:
        def __init__(self):
            self.assume_calls = []

        def assume_role(self, **kwargs):
            self.assume_calls.append(kwargs)
            return {"Credentials": {
                "AccessKeyId": "ASIAFAKESESSION0000",
                "SecretAccessKey": "session-secret",
                "SessionToken": "session-token",
            }}

    class FakeCloudWatch:
        def __init__(self):
            self.calls = []

        def describe_alarms(self, **kwargs):
            self.calls.append(kwargs)
            if "NextToken" not in kwargs:
                return {"MetricAlarms": [fixture("cloudwatch_alarm.json")], "NextToken": "page-2"}
            assert kwargs["NextToken"] == "page-2"
            return {"MetricAlarms": [fixture("cloudwatch_ok.json")]}

    sts = FakeSts()
    cloudwatch = FakeCloudWatch()
    factory_calls = []

    def factory(service, **kwargs):
        factory_calls.append((service, kwargs))
        return cloudwatch

    reader = DescribeAlarmsReader(
        {
            "account_id": "123456789012",
            "read_role_arn": "arn:aws:iam::123456789012:role/cinipal-read",
            "external_id": "cinipal:test-org",
            "region": "us-east-1",
            "environment": "test",
        },
        sts_client=sts,
        boto3_client_factory=factory,
    )
    assert reader.tools()[0].name == "cloudwatch_describe_alarms"
    result = reader.read("cloudwatch_describe_alarms", {})
    assert len(result["MetricAlarms"]) == 2
    assert len(sts.assume_calls) == 1
    assert sts.assume_calls[0]["ExternalId"] == "cinipal:test-org"
    assert factory_calls[0][0] == "cloudwatch"
    assert factory_calls[0][1]["aws_session_token"] == "session-token"
    assert len(cloudwatch.calls) == 2


def test_source_check_is_self_contained_for_the_e2e_image() -> None:
    text = (ROOT / "scripts" / "source_check.py").read_text(encoding="utf-8")
    assert "cinipal-connector:latest" in text
    assert "docker" in text and "POLL_SNIPPET" in text
    top_level = text.split('sys.path.insert(0, "/app/e2e")', 1)[0]
    assert "import psycopg" not in top_level
    assert "from app.store" not in top_level
    assert "from control.ingest" not in top_level


def test_alert_poll_supervisor_sync_creates_due_standby_task() -> None:
    from datetime import datetime, timezone

    from app.alert_poller import AlertPollSupervisor
    from app.store import tasks as store_tasks

    alert_store = MemoryAlertStore()
    conn = make_poll_connection(alert_store)
    store = MemoryStore()
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    class Manager:
        def __init__(self):
            self.parked = []
            self.ran = []

        def park_id(self, task_id):
            self.parked.append(task_id)

        def run_local(self, task_id):
            self.ran.append(task_id)

    manager = Manager()
    supervisor = AlertPollSupervisor(
        store,
        DEFAULT_ORG_ID,
        alert_store,
        manager,
        clock=lambda: now,
    )
    rows = supervisor.sync_once()
    assert len(rows) == 1
    assert rows[0]["kind"] == "alert_poll"
    assert rows[0]["payload"]["connection_id"] == conn.id
    assert manager.parked == [rows[0]["id"]]

    supervisor.sync_once()
    assert manager.ran == [rows[0]["id"]]
    row = store_tasks.get_task(store, DEFAULT_ORG_ID, rows[0]["id"])
    assert row["state"] == "standby"
