"""M02 connector plugin wrapper around a paging adapter."""

from __future__ import annotations

from typing import Any, Mapping

from connectors.base import ConnectorPlugin, HealthResult, SecretValues, ToolDef

from .adapter import PagingAdapter
from .pagerduty import PagerDutyAdapter


class PagingPlugin(ConnectorPlugin):
    """Health is the adapter connection test. Writes stay on the paging adapter, not plugin tools."""

    plugin_id = "pagerduty"
    scope_text = "Read incidents, on-call and services; write incidents only with write access."
    config_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "base_url": {"type": "string"},
            "service_id": {"type": "string"},
        },
    }

    def __init__(self, adapter: PagingAdapter | None = None):
        self._adapter = adapter

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        adapter = self._adapter
        if adapter is None:
            token = secrets.get("TOKEN") or secrets.get("token") or ""
            if isinstance(token, bytes):
                token = token.decode("utf-8")
            adapter = PagerDutyAdapter(
                str(token),
                base_url=str(config.get("base_url") or "https://api.pagerduty.com"),
                service_id=str(config.get("service_id") or "") or None,
            )
        result = adapter.test_connection()
        return HealthResult(ok=result.ok, detail=result.detail)

    def tools(self) -> list[ToolDef]:
        return [
            ToolDef(name="pagerduty_on_call", kind="read", description="Current primary on-call"),
            ToolDef(name="pagerduty_page_state", kind="read", description="State of one page"),
        ]
