"""Unit tests for M09-02 Grafana, Loki, and Mimir connection (REQ-INT-211, 105, REQ-KNW-007)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.grafana_loki_mimir import (
    GrafanaConfigError,
    GrafanaReadConnector,
    validate_grafana_base_url,
)

RECORDED_DASHBOARD_FIXTURE: dict[str, Any] = {
    "meta": {"folderTitle": "Checkout"},
    "dashboard": {
        "uid": "acme-overview",
        "title": "Acme Orders Overview",
        "panels": [
            {
                "title": "Sync Error Rate",
                "datasource": {"type": "prometheus", "uid": "mimir-prod"},
                "targets": [{"expr": "rate(orders_sync_errors_total[5m])"}],
            },
            {
                "type": "row",
                "title": "Logs",
                "panels": [
                    {
                        "title": "Recent Error Logs",
                        "datasource": {"type": "loki", "uid": "loki-prod"},
                        "targets": [{"expr": '{service="orders-sync"} |= "ERROR"'}],
                    }
                ],
            },
        ],
    },
}


@pytest.mark.parametrize(
    ("raw_url", "expected"),
    [
        ("https://grafana.example.com", "https://grafana.example.com"),
        ("https://grafana.example.com/", "https://grafana.example.com"),
        ("http://lgtm:3000", "http://lgtm:3000"),
    ],
)
def test_base_url_validation_accepts_base_urls(raw_url: str, expected: str):
    assert validate_grafana_base_url(raw_url) == expected


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "https://host/grafana/d/x",
        "https://host/api",
        "https://host/api/search",
        "https://host/?orgId=1",
        "grafana.example.com",
    ],
)
def test_base_url_validation_rejects_paths_api_and_queries(bad_url: str):
    with pytest.raises(GrafanaConfigError):
        validate_grafana_base_url(bad_url)


def test_every_read_uses_viewer_token_and_never_touches_editor_token():
    recorded: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def secret_provider(ref: str) -> str:
        if ref == "grafana-editor-token":
            raise AssertionError("Editor token must never be read by any read path (REQ-INT-211)")
        return "glsa_viewer_token_123"

    def http_get(url: str, headers: dict[str, str], params: dict[str, Any]) -> Any:
        recorded.append((url, headers, params))
        if "/api/dashboards/uid/" in url:
            return RECORDED_DASHBOARD_FIXTURE
        return {"status": "success", "data": []}

    conn = GrafanaReadConnector(
        {
            "url": "https://grafana.internal",
            "secret_ref": "grafana-viewer-token",
            "write_secret_ref": "grafana-editor-token",
            "org_id": "tenant-acme",
            "environment": "prod",
        },
        secret_provider=secret_provider,
        http_get=http_get,
    )

    conn.list_dashboards()
    summary = conn.get_dashboard_summary("acme-overview")
    conn.loki_query('{service="orders-sync"}')
    conn.loki_query_range('{service="orders-sync"}', start="1", end="2")
    conn.loki_labels()
    conn.mimir_query("up")
    conn.mimir_series('up{job="orders-sync"}')

    assert len(recorded) == 7
    assert all(h["Authorization"] == "Bearer glsa_viewer_token_123" for _, h, _ in recorded)

    # Dashboard reader summary (REQ-KNW-007)
    assert summary["uid"] == "acme-overview"
    assert summary["folder"] == "Checkout"
    assert [p["title"] for p in summary["panels"]] == ["Sync Error Rate", "Recent Error Logs"]
    assert summary["panels"][0]["queries"] == ["rate(orders_sync_errors_total[5m])"]
    assert summary["panels"][1]["datasource"] == "loki-prod"


def test_tenant_header_sent_on_every_loki_and_mimir_call_when_set_and_omitted_when_unset():
    headers_with_tenant: list[dict[str, str]] = []
    conn_with = GrafanaReadConnector(
        {
            "url": "http://lgtm:3000",
            "secret_ref": "viewer",
            "org_id": "tenant-eu",
            "environment": "prod",
        },
        secret_provider=lambda _ref: "viewer-tok",
        http_get=lambda _u, h, _p: headers_with_tenant.append(dict(h)) or {},
    )
    conn_with.loki_query("up")
    conn_with.loki_query_range("up", start="0", end="1")
    conn_with.loki_labels()
    conn_with.mimir_query("up")
    conn_with.mimir_series("up")
    assert len(headers_with_tenant) == 5
    assert all(h.get("X-Scope-OrgID") == "tenant-eu" for h in headers_with_tenant)

    headers_without_tenant: list[dict[str, str]] = []
    conn_without = GrafanaReadConnector(
        {
            "url": "http://lgtm:3000",
            "secret_ref": "viewer",
            "environment": "prod",
        },
        secret_provider=lambda _ref: "viewer-tok",
        http_get=lambda _u, h, _p: headers_without_tenant.append(dict(h)) or {},
    )
    conn_without.loki_query("up")
    conn_without.loki_query_range("up", start="0", end="1")
    conn_without.loki_labels()
    conn_without.mimir_query("up")
    conn_without.mimir_series("up")
    assert len(headers_without_tenant) == 5
    assert all("X-Scope-OrgID" not in h for h in headers_without_tenant)
