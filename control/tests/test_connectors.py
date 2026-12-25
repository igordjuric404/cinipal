"""Unit tests for all 24 read-only connectors and the ConnectorRegistry."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pytest

from control.connectors import (
    DEFAULT_REGISTRY,
    AllowlistError,
    ConnectorConfig,
    ConnectorError,
    HttpResponse,
    redact_secrets,
    validate_base_url,
)
from control.connectors.collaboration import (
    DiscordConnector,
    GitHubConnector,
    GitLabConnector,
    IncidentIoConnector,
    JiraConnector,
    LinearConnector,
    MattermostConnector,
    OpsgenieConnector,
    PagerDutyConnector,
    RootlyConnector,
    SlackConnector,
    TeamsConnector,
)
from control.connectors.observability import (
    CloudWatchConnector,
    DatadogConnector,
    DynatraceConnector,
    ElasticsearchConnector,
    GrafanaConnector,
    HoneycombConnector,
    JaegerConnector,
    LokiConnector,
    NewRelicConnector,
    PrometheusConnector,
    SentryConnector,
    SplunkConnector,
)


@dataclass
class RecordedCall:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None


@dataclass
class FakeTransport:
    routes: dict[str, tuple[int, Any]] = field(default_factory=dict)
    calls: list[RecordedCall] = field(default_factory=list)
    default_status: int = 200
    default_payload: Any = field(default_factory=dict)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout_s: float = 10.0,
    ) -> HttpResponse:
        self.calls.append(RecordedCall(method=method, url=url, headers=dict(headers or {}), body=body))
        for key, (status, payload) in self.routes.items():
            if key in url:
                raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
                return HttpResponse(status=status, body=raw)
        raw = json.dumps(self.default_payload).encode("utf-8")
        return HttpResponse(status=self.default_status, body=raw)


def test_default_registry_exposes_all_24_connectors() -> None:
    assert len(DEFAULT_REGISTRY) == 24
    expected = {
        "prometheus",
        "loki",
        "grafana",
        "datadog",
        "newrelic",
        "splunk",
        "elasticsearch",
        "honeycomb",
        "dynatrace",
        "sentry",
        "jaeger",
        "cloudwatch",
        "slack",
        "teams",
        "discord",
        "mattermost",
        "pagerduty",
        "opsgenie",
        "incidentio",
        "rootly",
        "github",
        "gitlab",
        "jira",
        "linear",
    }
    assert set(DEFAULT_REGISTRY.vendors()) == expected
    assert len(DEFAULT_REGISTRY.list_metadata(category="chat")) == 4
    assert len(DEFAULT_REGISTRY.list_metadata(category="incident")) == 4
    assert len(DEFAULT_REGISTRY.list_metadata(category="code_ticketing")) == 4


def test_url_validation_and_secret_redaction() -> None:
    assert validate_base_url("https://example.test/") == "https://example.test"
    with pytest.raises(ConnectorError):
        validate_base_url("ftp://example.test")
    with pytest.raises(ConnectorError):
        validate_base_url("https://user:pass@example.test")

    cfg = ConnectorConfig(base_url="https://example.test", token="super-secret-123", secondary_token="app-key-999")
    redacted = redact_secrets("failed with super-secret-123 and app-key-999", cfg)
    assert "super-secret-123" not in redacted
    assert "app-key-999" not in redacted
    assert redacted.count("[REDACTED]") == 2


def test_auth_error_never_leaks_credentials() -> None:
    secret = "glsa_never_leak_this_token"
    transport = FakeTransport(default_status=401, default_payload={"error": f"invalid token {secret}"})
    conn = GrafanaConnector(ConnectorConfig(base_url="http://localhost:3000", token=secret), transport=transport)
    res = conn.health_check()
    assert not res.ok
    assert res.status_code == 401
    assert secret not in res.message


def test_observability_connectors_health_and_queries() -> None:
    # Prometheus
    prom_t = FakeTransport(
        routes={
            "/api/v1/status/runtimeinfo": (200, {"status": "success", "data": {"storageRetention": "15d"}}),
            "/api/v1/query": (200, {"status": "success", "data": {"result": [{"value": [1, "42"]}]}}),
            "/api/v1/alerts": (200, {"status": "success", "data": {"alerts": [{"state": "firing"}]}}),
        }
    )
    prom = PrometheusConnector(
        ConnectorConfig(base_url="http://prom:9090", token="t-prom", extra={"tenant_id": "org-1"}),
        transport=prom_t,
    )
    assert prom.health_check().ok
    assert prom.query("up")["status"] == "success"
    assert len(prom.list_alerts()) == 1
    assert prom_t.calls[0].headers["X-Scope-OrgID"] == "org-1"

    # Loki
    loki_t = FakeTransport(
        routes={
            "/loki/api/v1/labels": (200, {"status": "success", "data": ["service_name", "env"]}),
            "/loki/api/v1/query_range": (200, {"status": "success", "data": {"result": []}}),
        }
    )
    loki = LokiConnector(ConnectorConfig(base_url="http://loki:3100", token="t-loki"), transport=loki_t)
    assert loki.health_check().ok
    assert loki.list_labels() == ["service_name", "env"]
    assert loki.query_range('{service_name="orders-sync"}', start="1", end="2")["status"] == "success"

    # Grafana
    graf_t = FakeTransport(
        routes={
            "/api/health": (200, {"version": "11.0.0"}),
            "/api/datasources": (200, [{"id": 1, "type": "prometheus"}]),
            "/api/search": (200, [{"uid": "dash-1", "title": "Orders"}]),
            "/api/v1/provisioning/alert-rules": (200, [{"uid": "rule-1"}]),
        }
    )
    graf = GrafanaConnector(ConnectorConfig(base_url="http://grafana:3000", token="t-graf"), transport=graf_t)
    assert graf.health_check().details["datasources"] == 1
    assert len(graf.search_dashboards("Orders")) == 1
    assert len(graf.list_alert_rules()) == 1

    # Datadog
    dd_t = FakeTransport(
        routes={
            "/api/v1/validate": (200, {"valid": True}),
            "/api/v1/query": (200, {"series": []}),
            "/api/v1/monitor": (200, [{"id": 7}]),
            "/api/v2/logs/events/search": (200, {"data": [{"id": "log-1"}]}),
        }
    )
    dd = DatadogConnector(
        ConnectorConfig(base_url="https://api.datadoghq.com", token="dd-api", secondary_token="dd-app"),
        transport=dd_t,
    )
    assert dd.health_check().ok
    assert dd_t.calls[0].headers["DD-API-KEY"] == "dd-api"
    assert dd_t.calls[0].headers["DD-APPLICATION-KEY"] == "dd-app"
    assert len(dd.list_monitors()) == 1
    assert len(dd.search_logs("service:orders", from_iso="now-15m", to_iso="now")) == 1

    # New Relic
    nr_t = FakeTransport(
        routes={
            "/graphql": (
                200,
                {
                    "data": {
                        "actor": {
                            "user": {"email": "sre@example.test"},
                            "account": {"nrql": {"results": [{"count": 9}]}},
                        }
                    }
                },
            )
        }
    )
    nr = NewRelicConnector(ConnectorConfig(base_url="https://api.newrelic.com", token="nr-key"), transport=nr_t)
    assert nr.health_check().ok
    assert nr.nrql_query(12345, "SELECT count(*) FROM Transaction") == [{"count": 9}]

    # Honeycomb, Dynatrace, Sentry, Jaeger
    hc = HoneycombConnector(
        ConnectorConfig(base_url="https://api.honeycomb.io", token="hc-key"),
        transport=FakeTransport(
            routes={"/1/auth": (200, {"team": {"name": "SRE"}}), "/1/datasets": (200, [{"name": "prod"}])}
        ),
    )
    assert hc.health_check().ok
    assert len(hc.list_datasets()) == 1

    dt = DynatraceConnector(
        ConnectorConfig(base_url="https://env.live.dynatrace.com", token="dt-key"),
        transport=FakeTransport(
            routes={
                "/api/v1/time": (200, 1700000000),
                "/api/v2/problems": (200, {"problems": [{"problemId": "P-1"}]}),
                "/api/v2/metrics/query": (200, {"result": [{"metricId": "builtin:host.cpu.usage"}]}),
            }
        ),
    )
    assert dt.health_check().ok
    assert len(dt.list_problems()) == 1
    assert len(dt.query_metrics("builtin:host.cpu.usage")) == 1

    sentry = SentryConnector(
        ConnectorConfig(base_url="https://sentry.io", token="sntrys_key"),
        transport=FakeTransport(
            routes={
                "/api/0/projects/": (200, [{"slug": "orders-sync"}]),
                "/api/0/organizations/acme/issues/": (200, [{"id": "42"}]),
                "/api/0/issues/42/events/latest/": (200, {"eventID": "evt-1"}),
            }
        ),
    )
    assert sentry.health_check().details["projects"] == 1
    assert sentry.get_latest_event("42")["eventID"] == "evt-1"

    jaeger = JaegerConnector(
        ConnectorConfig(base_url="http://jaeger:16686", token="j-key"),
        transport=FakeTransport(
            routes={"/api/services": (200, {"data": ["orders-sync"]}), "/api/traces": (200, {"data": [{"traceID": "t1"}]})}
        ),
    )
    assert jaeger.health_check().ok
    assert len(jaeger.find_traces("orders-sync")) == 1


def test_allowlist_enforced_for_splunk_elasticsearch_cloudwatch_code_and_jira() -> None:
    # Splunk
    splunk = SplunkConnector(
        ConnectorConfig(base_url="https://splunk.test:8089", token="sp-tok", allowlist=("prod_orders",)),
        transport=FakeTransport(
            routes={
                "/services/server/info": (200, {"entry": [{"content": {"version": "9.2"}}]}),
                "/services/search/jobs": (200, {"results": [{"_raw": "err"}]}),
            }
        ),
    )
    assert splunk.health_check().ok
    assert splunk.search_index("prod_orders", "status=500")["results"]
    with pytest.raises(AllowlistError):
        splunk.search_index("pci_secrets", "status=500")

    # Elasticsearch (empty allowlist denies by default)
    es_denied = ElasticsearchConnector(
        ConnectorConfig(base_url="https://es.test:9200", token="es-tok"),
        transport=FakeTransport(routes={"/_cluster/health": (200, {"cluster_name": "prod", "status": "green"})}),
    )
    assert es_denied.health_check().ok
    with pytest.raises(AllowlistError):
        es_denied.search("logs-orders", {"query": {"match_all": {}}})

    es_allowed = ElasticsearchConnector(
        ConnectorConfig(base_url="https://es.test:9200", token="es-tok", allowlist=("logs-orders",)),
        transport=FakeTransport(routes={"/logs-orders/_search": (200, {"hits": {"hits": [{"_id": "1"}]}})}),
    )
    assert len(es_allowed.search("logs-orders", {"query": {"match_all": {}}})) == 1

    # CloudWatch
    cw = CloudWatchConnector(
        ConnectorConfig(base_url="https://monitoring.us-east-1.amazonaws.com", token="sts", allowlist=("/aws/ecs/orders",)),
        transport=FakeTransport(
            routes={"/alarms": (200, {"MetricAlarms": []}), "/logs/filter": (200, {"events": [{"message": "timeout"}]})}
        ),
    )
    assert cw.health_check().ok
    assert len(cw.filter_log_events("/aws/ecs/orders")) == 1
    with pytest.raises(AllowlistError):
        cw.filter_log_events("/aws/rds/finance")

    # GitHub, GitLab, Jira allowlists
    gh = GitHubConnector(
        ConnectorConfig(base_url="https://api.github.com", token="ghp_x", allowlist=("acme/orders-sync",)),
        transport=FakeTransport(
            routes={"/user": (200, {"login": "cinipal-bot"}), "/repos/acme/orders-sync/deployments": (200, [{"id": 1}])}
        ),
    )
    assert gh.health_check().ok
    assert len(gh.list_deployments("acme/orders-sync")) == 1
    with pytest.raises(AllowlistError):
        gh.list_deployments("acme/private-hr")

    gl = GitLabConnector(
        ConnectorConfig(base_url="https://gitlab.com", token="glpat-x", allowlist=("42",)),
        transport=FakeTransport(
            routes={"/api/v4/user": (200, {"username": "bot"}), "/api/v4/projects/42/deployments": (200, [{"id": 2}])}
        ),
    )
    assert gl.health_check().ok
    assert len(gl.list_deployments("42")) == 1
    with pytest.raises(AllowlistError):
        gl.list_deployments("999")

    jira = JiraConnector(
        ConnectorConfig(base_url="https://acme.atlassian.net", token="j-tok", allowlist=("SRE",)),
        transport=FakeTransport(
            routes={
                "/rest/api/3/myself": (200, {"accountId": "1", "displayName": "Cinipal"}),
                "/rest/api/3/search/jql": (200, {"issues": [{"key": "SRE-12"}]}),
            }
        ),
    )
    assert jira.health_check().ok
    assert jira.search_project_issues("SRE")[0]["key"] == "SRE-12"
    with pytest.raises(AllowlistError):
        jira.search_project_issues("SEC")


def test_chat_incident_and_linear_connectors() -> None:
    slack = SlackConnector(
        ConnectorConfig(base_url="https://slack.com/api", token="xoxb-1"),
        transport=FakeTransport(
            routes={
                "/auth.test": (200, {"ok": True, "team": "Acme", "user": "cinipal"}),
                "/conversations.list": (200, {"ok": True, "channels": [{"id": "C1"}]}),
                "/chat.postMessage": (200, {"ok": True, "ts": "123.456"}),
            }
        ),
    )
    assert slack.health_check().ok
    assert len(slack.list_channels()) == 1
    assert slack.post_message("C1", "Investigating")["ts"] == "123.456"

    teams = TeamsConnector(
        ConnectorConfig(base_url="https://graph.microsoft.com/v1.0", token="ms-tok"),
        transport=FakeTransport(
            routes={
                "/messages": (201, {"id": "m1"}),
                "/me/joinedTeams": (200, {"value": [{"id": "t1"}]}),
                "/teams/t1/channels": (200, {"value": [{"id": "ch1"}]}),
            }
        ),
    )
    assert teams.health_check().ok
    assert len(teams.list_channels("t1")) == 1
    assert teams.send_channel_message("t1", "ch1", "RCA ready")["id"] == "m1"

    discord = DiscordConnector(
        ConnectorConfig(base_url="https://discord.com/api/v10", token="disc-tok"),
        transport=FakeTransport(
            routes={
                "/users/@me": (200, {"id": "1", "username": "cinipal"}),
                "/guilds/g1/channels": (200, [{"id": "c1"}]),
                "/channels/c1/messages": (200, {"id": "m2"}),
            }
        ),
    )
    assert discord.health_check().ok
    assert len(discord.list_guild_channels("g1")) == 1
    assert discord.post_message("c1", "Alert")["id"] == "m2"

    mm = MattermostConnector(
        ConnectorConfig(base_url="https://mm.internal.test", token="mm-tok"),
        transport=FakeTransport(routes={"/api/v4/users/me": (200, {"id": "u1", "username": "cinipal"}), "/api/v4/posts": (201, {"id": "p1"})}),
    )
    assert mm.health_check().ok
    assert mm.create_post("c1", "Investigating")["id"] == "p1"

    pd = PagerDutyConnector(
        ConnectorConfig(base_url="https://api.pagerduty.com", token="pd-tok"),
        transport=FakeTransport(
            routes={"/abilities": (200, {"abilities": ["teams"]}), "/incidents": (200, {"incidents": [{"id": "P1"}]}), "/oncalls": (200, {"oncalls": [{"user": {"summary": "Ada"}}]})}
        ),
    )
    assert pd.health_check().ok
    assert len(pd.list_incidents()) == 1
    assert len(pd.list_oncalls()) == 1

    og = OpsgenieConnector(
        ConnectorConfig(base_url="https://api.opsgenie.com", token="og-tok"),
        transport=FakeTransport(routes={"/v2/schedules": (200, {"data": [{"id": "s1"}]}), "/v2/alerts": (200, {"data": [{"id": "a1"}]})}),
    )
    assert og.health_check().ok
    assert len(og.list_alerts()) == 1

    inc = IncidentIoConnector(
        ConnectorConfig(base_url="https://api.incident.io", token="inc-tok"),
        transport=FakeTransport(routes={"/v2/incidents": (200, {"incidents": [{"id": "i1"}]})}),
    )
    assert inc.health_check().ok
    assert len(inc.list_incidents()) == 1

    rootly = RootlyConnector(
        ConnectorConfig(base_url="https://api.rootly.com", token="r-tok"),
        transport=FakeTransport(routes={"/v1/incidents": (200, {"data": [{"id": "r1"}]}), "/v1/services": (200, {"data": [{"id": "svc1"}]})}),
    )
    assert rootly.health_check().ok
    assert len(rootly.list_services()) == 1

    linear = LinearConnector(
        ConnectorConfig(base_url="https://api.linear.app", token="lin_api_x"),
        transport=FakeTransport(
            routes={
                "/graphql": (
                    200,
                    {"data": {"viewer": {"id": "v1"}, "issues": {"nodes": [{"identifier": "ENG-7"}]}}},
                )
            }
        ),
    )
    assert linear.health_check().ok
    assert linear.list_issues()[0]["identifier"] == "ENG-7"
