"""Grafana, Loki, and Mimir read-only connection with Viewer token, tenant header, and dashboard reader (M09-02).

Covers:
- REQ-INT-211: Uses Viewer service account token for all reads (Editor token stored only for future M03 writes)
  and requires a bare base Grafana URL with no path beyond `/`, no `/api`, and no query string.
- REQ-INT-105: Sends `X-Scope-OrgID: <org_id>` on every Loki and Mimir request when `org_id` is set,
  and omits the header when unset.
- REQ-KNW-007 (Grafana): Reads dashboards via `/api/search` and `/api/dashboards/uid/<uid>` with the Viewer
  token and returns structured panel/query/datasource summaries.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlparse


class GrafanaConfigError(ValueError):
    """Raised when Grafana/Loki/Mimir connection configuration is invalid."""


@dataclass(frozen=True)
class GrafanaToolSpec:
    name: str
    description: str
    read_only: bool = True


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["url", "secret_ref", "environment"],
        "properties": {
            "url": {"type": "string", "minLength": 8},
            "secret_ref": {"type": "string", "minLength": 1, "description": "Viewer service account token ref"},
            "write_secret_ref": {
                "type": ["string", "null"],
                "description": "Optional Editor token ref; never used by read paths.",
            },
            "org_id": {"type": ["string", "null"], "description": "Loki/Mimir X-Scope-OrgID tenant"},
            "loki_url": {"type": ["string", "null"]},
            "mimir_url": {"type": ["string", "null"]},
            "environment": {"type": "string", "minLength": 1},
        },
    }


def validate_grafana_base_url(url: str) -> str:
    """REQ-INT-211: Accept base Grafana URL only (no path beyond `/`, no `/api`, no query/fragment)."""
    raw = (url or "").strip()
    if not raw:
        raise GrafanaConfigError("Grafana base url is required (REQ-INT-211)")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise GrafanaConfigError(f"Grafana url {raw!r} must include http(s) scheme and host (REQ-INT-211)")
    if parsed.path not in ("", "/"):
        raise GrafanaConfigError(
            f"Grafana url {raw!r} must be the base URL with no path beyond '/' (REQ-INT-211)"
        )
    if parsed.query or parsed.fragment:
        raise GrafanaConfigError(f"Grafana url {raw!r} must not contain query parameters or fragments (REQ-INT-211)")
    return f"{parsed.scheme}://{parsed.netloc}"


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        raise GrafanaConfigError("Grafana config must be a mapping")
    url = validate_grafana_base_url(str(cfg.get("url") or ""))
    secret_ref = str(cfg.get("secret_ref") or "").strip()
    environment = str(cfg.get("environment") or "").strip()
    if not secret_ref or not environment:
        raise GrafanaConfigError("secret_ref (Viewer token) and environment are required (REQ-INT-211)")

    write_secret_ref = str(cfg.get("write_secret_ref") or "").strip() or None
    org_id = str(cfg.get("org_id") or "").strip() or None
    loki_url = str(cfg.get("loki_url") or url).strip().rstrip("/")
    mimir_url = str(cfg.get("mimir_url") or url).strip().rstrip("/")
    return {
        "url": url,
        "secret_ref": secret_ref,
        "write_secret_ref": write_secret_ref,
        "org_id": org_id,
        "loki_url": loki_url,
        "mimir_url": mimir_url,
        "environment": environment,
    }


def summarize_dashboard(payload: dict[str, Any]) -> dict[str, Any]:
    """Extract a clean guidance summary (title, folder, panels with queries & datasources) from Grafana JSON."""
    meta = payload.get("meta") or {}
    dash = payload.get("dashboard") or payload

    flat_panels: list[dict[str, Any]] = []
    for panel in dash.get("panels") or []:
        if not isinstance(panel, dict):
            continue
        if panel.get("type") == "row" and isinstance(panel.get("panels"), list):
            flat_panels.extend(p for p in panel["panels"] if isinstance(p, dict))
        else:
            flat_panels.append(panel)

    summaries: list[dict[str, Any]] = []
    for p in flat_panels:
        ds = p.get("datasource")
        ds_name = ds.get("uid") or ds.get("type") if isinstance(ds, dict) else (str(ds) if ds else None)
        queries: list[str] = []
        for target in p.get("targets") or []:
            if not isinstance(target, dict):
                continue
            expr = target.get("expr") or target.get("rawSql") or target.get("query")
            if expr:
                queries.append(str(expr))
        summaries.append({
            "title": str(p.get("title") or ""),
            "datasource": ds_name,
            "queries": queries,
        })

    return {
        "uid": str(dash.get("uid") or ""),
        "title": str(dash.get("title") or ""),
        "folder": str(meta.get("folderTitle") or "General"),
        "panels": summaries,
    }


class GrafanaReadConnector:
    """Read-only Grafana / Loki / Mimir connector using Viewer token and optional `X-Scope-OrgID`."""

    plugin_type = "grafana"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        secret_provider: Callable[[str], str],
        http_get: Callable[[str, dict[str, str], dict[str, Any]], Any],
    ) -> None:
        self.config = validate_config(config)
        self._secret_provider = secret_provider
        self._http_get = http_get

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[GrafanaToolSpec]:
        return [
            GrafanaToolSpec("grafana_list_dashboards", "List Grafana dashboards via /api/search."),
            GrafanaToolSpec("grafana_get_dashboard", "Read and summarize a Grafana dashboard by UID."),
            GrafanaToolSpec("loki_query_range", "Query Loki logs with optional X-Scope-OrgID."),
            GrafanaToolSpec("mimir_query", "Query Mimir/Prometheus metrics with optional X-Scope-OrgID."),
        ]

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _viewer_headers(self, *, include_tenant: bool = False) -> dict[str, str]:
        """Always fetches ONLY the Viewer token (`secret_ref`); never touches `write_secret_ref`."""
        viewer_token = (self._secret_provider(self.config["secret_ref"]) or "").strip()
        if not viewer_token:
            raise GrafanaConfigError("Viewer service account token is empty (REQ-INT-211)")
        headers = {
            "Authorization": f"Bearer {viewer_token}",
            "Accept": "application/json",
        }
        if include_tenant and self.config["org_id"]:
            headers["X-Scope-OrgID"] = self.config["org_id"]
        return headers

    def list_dashboards(self) -> Any:
        return self._http_get(f"{self.config['url']}/api/search", self._viewer_headers(), {"type": "dash-db"})

    def get_dashboard_summary(self, uid: str) -> dict[str, Any]:
        raw = self._http_get(f"{self.config['url']}/api/dashboards/uid/{uid}", self._viewer_headers(), {})
        return summarize_dashboard(raw)

    def loki_query(self, query: str) -> Any:
        return self._http_get(
            f"{self.config['loki_url']}/loki/api/v1/query",
            self._viewer_headers(include_tenant=True),
            {"query": query},
        )

    def loki_query_range(self, query: str, *, start: str, end: str) -> Any:
        return self._http_get(
            f"{self.config['loki_url']}/loki/api/v1/query_range",
            self._viewer_headers(include_tenant=True),
            {"query": query, "start": start, "end": end},
        )

    def loki_labels(self) -> Any:
        return self._http_get(
            f"{self.config['loki_url']}/loki/api/v1/labels",
            self._viewer_headers(include_tenant=True),
            {},
        )

    def mimir_query(self, query: str) -> Any:
        return self._http_get(
            f"{self.config['mimir_url']}/prometheus/api/v1/query",
            self._viewer_headers(include_tenant=True),
            {"query": query},
        )

    def mimir_series(self, match: str) -> Any:
        return self._http_get(
            f"{self.config['mimir_url']}/prometheus/api/v1/series",
            self._viewer_headers(include_tenant=True),
            {"match[]": match},
        )
