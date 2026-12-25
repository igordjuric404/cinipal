"""Datadog read-only connection with site validation, 10-scope check, and timeseries gate (M09-05).

Covers:
- REQ-INT-204: Requires API key, application key, and site domain; timeseries queries require
  `metrics_read` and `timeseries_query`.
- REQ-KNW-178: Enforces all 10 required Datadog application key scopes at connect time.
- REQ-KNW-179: Accepts `site` as a domain only (e.g. `datadoghq.com`, `datadoghq.eu`) and
  rejects full URLs, paths, slashes, or ports.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable

log = logging.getLogger("cinipal.datadog")

REQUIRED_DATADOG_SCOPES: frozenset[str] = frozenset({
    "apm_service_catalog_read",
    "apm_api_catalog_read",
    "apm_pipelines_read",
    "apm_read",
    "dashboards_read",
    "metrics_read",
    "monitors_read",
    "timeseries_query",
    "logs_read_data",
    "events_read",
})

TIMESERIES_REQUIRED_SCOPES: frozenset[str] = frozenset({"metrics_read", "timeseries_query"})

_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


class DatadogConfigError(ValueError):
    """Raised when Datadog connection configuration or site domain is invalid."""


class DatadogScopeError(PermissionError):
    """Raised when a Datadog application key is missing required scopes."""


@dataclass(frozen=True)
class DatadogToolSpec:
    name: str
    description: str
    required_scopes: tuple[str, ...]
    read_only: bool = True


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["site", "api_key_ref", "app_key_ref", "environment"],
        "properties": {
            "site": {"type": "string", "minLength": 3},
            "api_key_ref": {"type": "string", "minLength": 1},
            "app_key_ref": {"type": "string", "minLength": 1},
            "environment": {"type": "string", "minLength": 1},
        },
    }


def validate_site(site: str) -> str:
    """REQ-KNW-179: Accept a domain only (e.g. `datadoghq.com`), reject scheme/slash/port/path."""
    raw = (site or "").strip()
    if not raw:
        raise DatadogConfigError("Datadog site domain is required (REQ-INT-204)")
    if "://" in raw or "/" in raw or ":" in raw or " " in raw or "?" in raw or "#" in raw:
        raise DatadogConfigError(
            f"Datadog site {raw!r} must be a bare domain (e.g. 'datadoghq.com'), not a URL or path (REQ-KNW-179)"
        )
    labels = raw.lower().split(".")
    if len(labels) < 2 or not all(_DOMAIN_LABEL_RE.match(lbl) for lbl in labels):
        raise DatadogConfigError(f"Datadog site {raw!r} is not a valid domain name (REQ-KNW-179)")
    return raw.lower()


def validate_config(cfg: dict[str, Any]) -> dict[str, str]:
    if not isinstance(cfg, dict):
        raise DatadogConfigError("config must be a mapping")
    site = validate_site(str(cfg.get("site") or ""))
    api_key_ref = str(cfg.get("api_key_ref") or cfg.get("api_key") or "").strip()
    app_key_ref = str(cfg.get("app_key_ref") or cfg.get("app_key") or "").strip()
    environment = str(cfg.get("environment") or "").strip()
    if not api_key_ref:
        raise DatadogConfigError("Datadog api_key_ref is required (REQ-INT-204)")
    if not app_key_ref:
        raise DatadogConfigError("Datadog app_key_ref is required (REQ-INT-204)")
    if not environment:
        raise DatadogConfigError("Datadog environment is required")
    return {
        "site": site,
        "api_key_ref": api_key_ref,
        "app_key_ref": app_key_ref,
        "environment": environment,
    }


def validate_app_key_scopes(scopes: Iterable[str]) -> list[str]:
    """REQ-KNW-178: Refuse unless all 10 required read scopes are present, naming any missing."""
    present = {str(s).strip().lower() for s in scopes if str(s).strip()}
    missing = sorted(REQUIRED_DATADOG_SCOPES - present)
    if missing:
        raise DatadogScopeError(
            f"Datadog application key is missing required scopes: {', '.join(missing)} (REQ-KNW-178)"
        )
    return sorted(present)


def _scrub(text: str, *secrets: str) -> str:
    out = text
    for sec in secrets:
        if sec:
            out = out.replace(sec, "[REDACTED]")
    return out


class DatadogConnector:
    """Read-only Datadog connector backed by `datadog-api-client` (or injected transport for mocks)."""

    plugin_type = "datadog"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        secret_provider: Callable[[str], str],
        http_get: Callable[[str, dict[str, str], dict[str, Any]], Any] | None = None,
    ) -> None:
        self.config = validate_config(config)
        self._secret_provider = secret_provider
        self._http_get = http_get

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[DatadogToolSpec]:
        return [
            DatadogToolSpec(
                name="datadog_query_timeseries",
                description="Query Datadog metric timeseries values.",
                required_scopes=("metrics_read", "timeseries_query"),
            ),
            DatadogToolSpec(
                name="datadog_search_logs",
                description="Read Datadog logs.",
                required_scopes=("logs_read_data",),
            ),
            DatadogToolSpec(
                name="datadog_list_monitors",
                description="Read Datadog monitors.",
                required_scopes=("monitors_read",),
            ),
            DatadogToolSpec(
                name="datadog_list_events",
                description="Read Datadog events.",
                required_scopes=("events_read",),
            ),
        ]

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _resolve_keys(self) -> tuple[str, str]:
        api_key = (self._secret_provider(self.config["api_key_ref"]) or "").strip()
        app_key = (self._secret_provider(self.config["app_key_ref"]) or "").strip()
        if not api_key or not app_key:
            raise DatadogConfigError("Datadog API key and application key must both be non-empty (REQ-INT-204)")
        return api_key, app_key

    def health(self, *, app_key_scopes: Iterable[str]) -> dict[str, Any]:
        self._resolve_keys()
        validated = validate_app_key_scopes(app_key_scopes)
        log.info(
            "datadog connection health ok: site=%s env=%s scopes=%d",
            self.config["site"],
            self.config["environment"],
            len(validated),
        )
        return {
            "ok": True,
            "site": self.config["site"],
            "environment": self.config["environment"],
            "scopes": validated,
        }

    def query_timeseries(
        self,
        query: str,
        *,
        from_ts: int,
        to_ts: int,
        app_key_scopes: Iterable[str],
    ) -> Any:
        """REQ-INT-204: Return timeseries values only when `metrics_read` and `timeseries_query` are present."""
        present = {str(s).strip().lower() for s in app_key_scopes if str(s).strip()}
        missing = sorted(TIMESERIES_REQUIRED_SCOPES - present)
        if missing:
            raise DatadogScopeError(
                f"timeseries query refused: application key lacks {', '.join(missing)} (REQ-INT-204)"
            )
        api_key, app_key = self._resolve_keys()
        headers = {
            "DD-API-KEY": api_key,
            "DD-APPLICATION-KEY": app_key,
            "Accept": "application/json",
        }
        try:
            if self._http_get is not None:
                url = f"https://api.{self.config['site']}/api/v1/query"
                return self._http_get(url, headers, {"from": from_ts, "to": to_ts, "query": query})
            from datadog_api_client import ApiClient, Configuration  # type: ignore[import-not-found]
            from datadog_api_client.v1.api.metrics_api import MetricsApi  # type: ignore[import-not-found]

            dd_cfg = Configuration(
                api_key={"apiKeyAuth": api_key, "appKeyAuth": app_key},
                server_variables={"site": self.config["site"]},
            )
            with ApiClient(dd_cfg) as api_client:
                return MetricsApi(api_client).query_metrics(_from=from_ts, to=to_ts, query=query).to_dict()
        except Exception as exc:
            safe_msg = _scrub(str(exc), api_key, app_key)
            log.warning("datadog timeseries query failed: site=%s err=%s", self.config["site"], safe_msg)
            raise RuntimeError(f"datadog timeseries query failed: {safe_msg}") from None
