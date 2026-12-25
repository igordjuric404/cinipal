"""Monitoring, observability, tracing, and error-tracking connectors (12 vendors)."""

from __future__ import annotations

from typing import Any

from control.connectors.base import (
    BaseConnector,
    ConnectorConfig,
    ConnectorError,
    ConnectorMetadata,
    HealthCheckResult,
    check_allowlist,
)


class PrometheusConnector(BaseConnector):
    """Prometheus / Thanos / Mimir read-only PromQL & alerts connector."""

    metadata = ConnectorMetadata(
        vendor="prometheus",
        display_name="Prometheus",
        category="monitoring",
        description="Read-only PromQL instant/range queries, active alerts, and target health.",
        default_url="http://localhost:9090",
        token_label="Bearer token (optional for local)",
        scopes=("metrics:query", "alerts:read", "targets:read"),
        health_checks=("HTTP /api/v1/status/runtimeinfo", "PromQL instant query probe"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        tenant = self.config.extra.get("tenant_id")
        if tenant:
            headers["X-Scope-OrgID"] = str(tenant)
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/api/v1/status/runtimeinfo")
            if data.get("status") != "success":
                raise ConnectorError("Prometheus runtimeinfo did not return status=success.")
            return {"status": data.get("status"), "data": data.get("data", {})}

        return self._timed_health(_probe)

    def query(self, expr: str, *, time_iso: str | None = None) -> dict[str, Any]:
        return self._expect_json("GET", "/api/v1/query", params={"query": expr, "time": time_iso})

    def query_range(self, expr: str, *, start: str, end: str, step: str = "60s") -> dict[str, Any]:
        return self._expect_json(
            "GET",
            "/api/v1/query_range",
            params={"query": expr, "start": start, "end": end, "step": step},
        )

    def list_alerts(self) -> list[dict[str, Any]]:
        payload = self._expect_json("GET", "/api/v1/alerts")
        return list(payload.get("data", {}).get("alerts", []))


class LokiConnector(BaseConnector):
    """Grafana Loki read-only LogQL & label discovery connector."""

    metadata = ConnectorMetadata(
        vendor="loki",
        display_name="Grafana Loki",
        category="observability",
        description="Read-only LogQL range queries, label discovery, and multi-tenant log search.",
        default_url="http://localhost:3100",
        token_label="Bearer token",
        scopes=("logs:query", "labels:read"),
        health_checks=("GET /loki/api/v1/labels", "Tenant header validation"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        tenant = self.config.extra.get("tenant_id")
        if tenant:
            headers["X-Scope-OrgID"] = str(tenant)
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/loki/api/v1/labels")
            return {"label_count": len(data.get("data", []))}

        return self._timed_health(_probe)

    def query_range(
        self,
        logql: str,
        *,
        start: str,
        end: str,
        limit: int = 200,
        direction: str = "backward",
    ) -> dict[str, Any]:
        return self._expect_json(
            "GET",
            "/loki/api/v1/query_range",
            params={"query": logql, "start": start, "end": end, "limit": limit, "direction": direction},
        )

    def list_labels(self) -> list[str]:
        payload = self._expect_json("GET", "/loki/api/v1/labels")
        return list(payload.get("data", []))


class GrafanaConnector(BaseConnector):
    """Grafana read-only health, datasources, dashboards, and alert rules connector."""

    metadata = ConnectorMetadata(
        vendor="grafana",
        display_name="Grafana",
        category="monitoring",
        description="Read-only Grafana datasources, dashboards, and provisioned alert rules.",
        default_url="http://localhost:3000",
        token_label="Service account token",
        scopes=("datasources:read", "dashboards:read", "alerts:read"),
        health_checks=("GET /api/health", "Service account auth via /api/datasources"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            health = self._expect_json("GET", "/api/health")
            datasources = self._expect_json("GET", "/api/datasources")
            return {"version": health.get("version"), "datasources": len(datasources)}

        return self._timed_health(_probe)

    def list_datasources(self) -> list[dict[str, Any]]:
        return list(self._expect_json("GET", "/api/datasources"))

    def search_dashboards(self, query: str = "") -> list[dict[str, Any]]:
        return list(self._expect_json("GET", "/api/search", params={"type": "dash-db", "query": query or None}))

    def list_alert_rules(self) -> list[dict[str, Any]]:
        return list(self._expect_json("GET", "/api/v1/provisioning/alert-rules"))


class DatadogConnector(BaseConnector):
    """Datadog read-only metrics, monitors, and log search connector."""

    metadata = ConnectorMetadata(
        vendor="datadog",
        display_name="Datadog",
        category="observability",
        description="Read-only Datadog metrics, monitor states, and log search across regional sites.",
        default_url="https://api.datadoghq.com",
        token_label="DD-API-KEY (plus DD-APPLICATION-KEY)",
        scopes=("metrics_read", "logs_read_data", "monitors_read", "apm_read"),
        health_checks=("GET /api/v1/validate", "Monitor read probe"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["DD-API-KEY"] = self.config.token
        if self.config.secondary_token:
            headers["DD-APPLICATION-KEY"] = self.config.secondary_token
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/api/v1/validate")
            if not data.get("valid", False):
                raise ConnectorError("Datadog rejected the API key.", status_code=401, code="auth_failed")
            return {"valid": True}

        return self._timed_health(_probe)

    def query_metrics(self, query: str, *, from_ts: int, to_ts: int) -> dict[str, Any]:
        return self._expect_json("GET", "/api/v1/query", params={"query": query, "from": from_ts, "to": to_ts})

    def list_monitors(self, *, group_states: str = "alert,warn") -> list[dict[str, Any]]:
        return list(self._expect_json("GET", "/api/v1/monitor", params={"group_states": group_states}))

    def search_logs(self, query: str, *, from_iso: str, to_iso: str, limit: int = 50) -> list[dict[str, Any]]:
        payload = self._expect_json(
            "POST",
            "/api/v2/logs/events/search",
            json_body={"filter": {"query": query, "from": from_iso, "to": to_iso}, "page": {"limit": limit}},
        )
        return list(payload.get("data", []))


class NewRelicConnector(BaseConnector):
    """New Relic NerdGraph GraphQL read-only NRQL & entity search connector."""

    metadata = ConnectorMetadata(
        vendor="newrelic",
        display_name="New Relic",
        category="observability",
        description="Read-only NerdGraph NRQL queries, APM entity search, and alert issues.",
        default_url="https://api.newrelic.com",
        token_label="User API key",
        scopes=("nerdgraph:read", "nrql:query", "entities:read"),
        health_checks=("POST /graphql actor.user probe",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["API-Key"] = self.config.token
        return headers

    def _graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        data = self._expect_json("POST", "/graphql", json_body={"query": query, "variables": variables or {}})
        if data.get("errors"):
            first = data["errors"][0].get("message", "GraphQL error")
            raise ConnectorError(f"New Relic NerdGraph error: {first}", code="upstream_error")
        return dict(data.get("data", {}))

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._graphql("{ actor { user { email name } } }")
            return {"user": data.get("actor", {}).get("user", {})}

        return self._timed_health(_probe)

    def nrql_query(self, account_id: int, nrql: str) -> list[dict[str, Any]]:
        q = (
            "query($id: Int!, $nrql: Nrql!) { "
            "actor { account(id: $id) { nrql(query: $nrql) { results } } } }"
        )
        data = self._graphql(q, {"id": account_id, "nrql": nrql})
        return list(data.get("actor", {}).get("account", {}).get("nrql", {}).get("results", []))


class SplunkConnector(BaseConnector):
    """Splunk Enterprise / Cloud read-only search connector with index allowlist."""

    metadata = ConnectorMetadata(
        vendor="splunk",
        display_name="Splunk",
        category="observability",
        description="Read-only SPL log searches and saved alert inspection with strict index allowlists.",
        default_url="https://splunk.internal.example:8089",
        token_label="Splunk bearer token",
        scopes=("search:read", "indexes:list"),
        health_checks=("GET /services/server/info", "Index allowlist enforcement"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/services/server/info", params={"output_mode": "json"})
            entries = data.get("entry", [])
            version = entries[0].get("content", {}).get("version") if entries else None
            return {"version": version}

        return self._timed_health(_probe)

    def search_index(self, index: str, spl_filter: str, *, earliest: str = "-1h", latest: str = "now") -> dict[str, Any]:
        allowed_index = check_allowlist(index, self.config, resource_kind="Splunk index")
        query = f"search index={allowed_index} {spl_filter}".strip()
        return self._expect_json(
            "POST",
            "/services/search/jobs",
            params={"output_mode": "json"},
            json_body={"search": query, "earliest_time": earliest, "latest_time": latest, "exec_mode": "oneshot"},
        )


class ElasticsearchConnector(BaseConnector):
    """Elasticsearch / OpenSearch read-only cluster health & search with strict index allowlist."""

    metadata = ConnectorMetadata(
        vendor="elasticsearch",
        display_name="Elasticsearch / OpenSearch",
        category="observability",
        description="Read-only log and event searches with fail-safe index allowlist enforcement.",
        default_url="https://es.internal.example:9200",
        token_label="API key",
        scopes=("cluster:monitor/health", "indices:data/read/search"),
        health_checks=("GET /_cluster/health", "Index allowlist check"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"ApiKey {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/_cluster/health")
            return {"cluster_name": data.get("cluster_name"), "status": data.get("status")}

        return self._timed_health(_probe)

    def search(self, index: str, body: dict[str, Any], *, size: int = 50) -> list[dict[str, Any]]:
        allowed_index = check_allowlist(index, self.config, resource_kind="Elasticsearch index")
        payload = self._expect_json("POST", f"/{allowed_index}/_search", params={"size": size}, json_body=body)
        return list(payload.get("hits", {}).get("hits", []))


class HoneycombConnector(BaseConnector):
    """Honeycomb read-only auth, datasets, and SLO/board inspection connector."""

    metadata = ConnectorMetadata(
        vendor="honeycomb",
        display_name="Honeycomb",
        category="observability",
        description="Read-only distributed tracing datasets, SLOs, and high-cardinality telemetry.",
        default_url="https://api.honeycomb.io",
        token_label="Honeycomb API key",
        scopes=("datasets:read", "queries:run", "slos:read"),
        health_checks=("GET /1/auth", "GET /1/datasets"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["X-Honeycomb-Team"] = self.config.token
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            auth = self._expect_json("GET", "/1/auth")
            return {"team": auth.get("team", {}).get("name"), "environment": auth.get("environment", {}).get("name")}

        return self._timed_health(_probe)

    def list_datasets(self) -> list[dict[str, Any]]:
        return list(self._expect_json("GET", "/1/datasets"))


class DynatraceConnector(BaseConnector):
    """Dynatrace read-only metrics and Davis AI problems connector."""

    metadata = ConnectorMetadata(
        vendor="dynatrace",
        display_name="Dynatrace",
        category="observability",
        description="Read-only Dynatrace v2 metric queries, Davis problems, and entity topology.",
        default_url="https://example.live.dynatrace.com",
        token_label="Dynatrace API token",
        scopes=("metrics.read", "problems.read", "entities.read"),
        health_checks=("GET /api/v1/time", "Problems v2 read probe"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Api-Token {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/api/v1/time")
            return {"server_time": data}

        return self._timed_health(_probe)

    def list_problems(self, *, status: str = "OPEN") -> list[dict[str, Any]]:
        payload = self._expect_json("GET", "/api/v2/problems", params={"problemSelector": f'status("{status}")'})
        return list(payload.get("problems", []))

    def query_metrics(self, metric_selector: str, *, from_window: str = "now-1h") -> list[dict[str, Any]]:
        payload = self._expect_json(
            "GET",
            "/api/v2/metrics/query",
            params={"metricSelector": metric_selector, "from": from_window},
        )
        return list(payload.get("result", []))


class SentryConnector(BaseConnector):
    """Sentry read-only projects, issues, and stacktrace events connector."""

    metadata = ConnectorMetadata(
        vendor="sentry",
        display_name="Sentry",
        category="tracing_errors",
        description="Read-only issue groups, stack traces, breadcrumbs, and release health.",
        default_url="https://sentry.io",
        token_label="Sentry auth token",
        scopes=("project:read", "event:read", "org:read", "releases:read"),
        health_checks=("GET /api/0/projects/",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            projects = self._expect_json("GET", "/api/0/projects/")
            return {"projects": len(projects)}

        return self._timed_health(_probe)

    def list_issues(self, org_slug: str, *, query: str = "is:unresolved", limit: int = 25) -> list[dict[str, Any]]:
        return list(
            self._expect_json(
                "GET",
                f"/api/0/organizations/{org_slug}/issues/",
                params={"query": query, "limit": limit},
            )
        )

    def get_latest_event(self, issue_id: str) -> dict[str, Any]:
        return dict(self._expect_json("GET", f"/api/0/issues/{issue_id}/events/latest/"))


class JaegerConnector(BaseConnector):
    """Jaeger / Grafana Tempo read-only distributed tracing connector."""

    metadata = ConnectorMetadata(
        vendor="jaeger",
        display_name="Jaeger / Tempo",
        category="tracing_errors",
        description="Read-only distributed trace lookup, service operations, and latency span inspection.",
        default_url="http://localhost:16686",
        token_label="Bearer token",
        scopes=("traces:read", "services:read"),
        health_checks=("GET /api/services",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/api/services")
            return {"services": len(data.get("data", []))}

        return self._timed_health(_probe)

    def find_traces(self, service: str, *, limit: int = 20, lookback: str = "1h") -> list[dict[str, Any]]:
        payload = self._expect_json(
            "GET",
            "/api/traces",
            params={"service": service, "limit": limit, "lookback": lookback},
        )
        return list(payload.get("data", []))


class CloudWatchConnector(BaseConnector):
    """AWS CloudWatch read-only metrics & log group inspection with region/log-group allowlist."""

    metadata = ConnectorMetadata(
        vendor="cloudwatch",
        display_name="AWS CloudWatch",
        category="cloud_infra",
        description="Read-only CloudWatch metrics, alarms, and log group filtering with allowlist guards.",
        default_url="https://monitoring.us-east-1.amazonaws.com",
        token_label="STS session / IAM role token",
        scopes=("cloudwatch:GetMetricData", "cloudwatch:DescribeAlarms", "logs:FilterLogEvents"),
        health_checks=("DescribeAlarms read-only probe", "Log-group allowlist enforcement"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        region = self.config.extra.get("region", "us-east-1")
        headers["X-Amz-Region"] = str(region)
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/alarms", params={"StateValue": "ALARM", "MaxRecords": 10})
            return {"active_alarms": len(data.get("MetricAlarms", []))}

        return self._timed_health(_probe)

    def filter_log_events(
        self,
        log_group: str,
        *,
        filter_pattern: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        allowed_group = check_allowlist(log_group, self.config, resource_kind="CloudWatch log group")
        payload = self._expect_json(
            "POST",
            "/logs/filter",
            json_body={"logGroupName": allowed_group, "filterPattern": filter_pattern, "limit": limit},
        )
        return list(payload.get("events", []))


OBSERVABILITY_CONNECTORS: tuple[type[BaseConnector], ...] = (
    PrometheusConnector,
    LokiConnector,
    GrafanaConnector,
    DatadogConnector,
    NewRelicConnector,
    SplunkConnector,
    ElasticsearchConnector,
    HoneycombConnector,
    DynatraceConnector,
    SentryConnector,
    JaegerConnector,
    CloudWatchConnector,
)

__all__ = [
    "CloudWatchConnector",
    "ConnectorConfig",
    "DatadogConnector",
    "DynatraceConnector",
    "ElasticsearchConnector",
    "GrafanaConnector",
    "HoneycombConnector",
    "JaegerConnector",
    "LokiConnector",
    "NewRelicConnector",
    "OBSERVABILITY_CONNECTORS",
    "PrometheusConnector",
    "SentryConnector",
    "SplunkConnector",
]
