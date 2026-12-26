"""Setup probes for the built-in telemetry connections."""

from __future__ import annotations

import time
from typing import Any, Mapping

import httpx

from .base import ConnectorPlugin, HealthResult, SecretValues, ToolDef

PROM_INSTANT_TOOL = "prom_query_instant"
LOKI_INSTANT_TOOL = "loki_query_instant"
PROM_ALERTS_TOOL = "alerts_list"


class TelemetryPlugin(ConnectorPlugin):
    config_schema = {
        "type": "object",
        "properties": {"base_url": {"type": "string", "pattern": "^https?://[^/?#]+/?$"}},
        "required": ["base_url"],
        "additionalProperties": False,
    }
    ready_path: str
    test_tool: str
    query: str

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        started = time.monotonic()
        token = secrets.get("read", b"")
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = httpx.get(
                str(config["base_url"]).rstrip("/") + self.ready_path,
                headers=headers, timeout=5, follow_redirects=False,
            )
            ok, detail = response.is_success, f"health endpoint returned HTTP {response.status_code}"
        except httpx.HTTPError:
            ok, detail = False, "health endpoint request failed"
        return HealthResult(ok, detail, int((time.monotonic() - started) * 1000))

    def tools(self) -> list[ToolDef]:
        return [ToolDef(name=self.test_tool, input_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "enum": [self.query]}},
            "required": ["query"],
            "additionalProperties": False,
        })]

    def test_query(self) -> tuple[str, dict]:
        return self.test_tool, {"query": self.query}


class PrometheusPlugin(TelemetryPlugin):
    plugin_id = "prometheus"
    ready_path = "/-/ready"
    test_tool = PROM_INSTANT_TOOL
    query = "up"

    def tools(self) -> list[ToolDef]:
        return [*super().tools(), ToolDef(name=PROM_ALERTS_TOOL, input_schema={
            "type": "object", "properties": {"cursor": {"type": "object"}}, "additionalProperties": False,
        })]


class LokiPlugin(TelemetryPlugin):
    plugin_id = "loki"
    ready_path = "/ready"
    test_tool = LOKI_INSTANT_TOOL
    query = 'sum(count_over_time({service_name="orders-sync"}[1m]))'
