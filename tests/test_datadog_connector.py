"""Unit tests for M09-05 Datadog connection (REQ-INT-204, REQ-KNW-178, REQ-KNW-179)."""

from __future__ import annotations

import logging

import pytest

from control.connectors.datadog_connection import (
    REQUIRED_DATADOG_SCOPES,
    DatadogConfigError,
    DatadogConnector,
    DatadogScopeError,
    validate_app_key_scopes,
    validate_config,
    validate_site,
)
from mocks.app import DEFAULT_TOKENS


@pytest.mark.parametrize("good_site", ["datadoghq.com", "datadoghq.eu", "us5.datadoghq.com"])
def test_site_validator_accepts_bare_domains(good_site: str):
    assert validate_site(good_site) == good_site


@pytest.mark.parametrize(
    "bad_site",
    [
        "",
        "https://api.datadoghq.com",
        "http://datadoghq.com",
        "api.datadoghq.com/",
        "datadoghq.com:443",
        "datadoghq.com/api/v1",
        "localhost",
    ],
)
def test_site_validator_rejects_urls_paths_and_ports(bad_site: str):
    with pytest.raises(DatadogConfigError):
        validate_site(bad_site)


def test_missing_api_key_app_key_or_site_is_refused():
    with pytest.raises(DatadogConfigError):
        validate_config({"app_key_ref": "app", "environment": "prod"})
    with pytest.raises(DatadogConfigError):
        validate_config({"site": "datadoghq.com", "app_key_ref": "app", "environment": "prod"})
    with pytest.raises(DatadogConfigError):
        validate_config({"site": "datadoghq.com", "api_key_ref": "api", "environment": "prod"})

    # Empty runtime key values also refused
    conn = DatadogConnector(
        {"site": "datadoghq.com", "api_key_ref": "api", "app_key_ref": "app", "environment": "prod"},
        secret_provider=lambda ref: "" if ref == "api" else "valid-app-key",
    )
    with pytest.raises(DatadogConfigError):
        conn.health(app_key_scopes=REQUIRED_DATADOG_SCOPES)


@pytest.mark.parametrize("missing_scope", sorted(REQUIRED_DATADOG_SCOPES))
def test_missing_any_of_the_ten_scopes_is_refused_and_named(missing_scope: str):
    incomplete = sorted(REQUIRED_DATADOG_SCOPES - {missing_scope})
    with pytest.raises(DatadogScopeError) as exc:
        validate_app_key_scopes(incomplete)
    assert missing_scope in str(exc.value)


def test_timeseries_gate_enforces_metrics_read_and_timeseries_query():
    recorded: list[tuple[str, dict[str, str], dict]] = []

    def http_get(url: str, headers: dict[str, str], params: dict):
        recorded.append((url, headers, params))
        return {"status": "ok", "series": [{"metric": "orders.sync.errors", "pointlist": [[1700000000000, 12.0]]}]}

    conn = DatadogConnector(
        {"site": "datadoghq.com", "api_key_ref": "dd-api", "app_key_ref": "dd-app", "environment": "prod"},
        secret_provider=lambda ref: DEFAULT_TOKENS["datadog_api"] if ref == "dd-api" else DEFAULT_TOKENS["datadog_app"],
        http_get=http_get,
    )

    # Without metrics_read or timeseries_query -> refused and no HTTP request sent
    with pytest.raises(DatadogScopeError) as exc_no_ts:
        conn.query_timeseries("avg:orders.sync.errors{*}", from_ts=1700000000, to_ts=1700003600, app_key_scopes=["metrics_read"])
    assert "timeseries_query" in str(exc_no_ts.value)

    with pytest.raises(DatadogScopeError) as exc_no_mr:
        conn.query_timeseries("avg:orders.sync.errors{*}", from_ts=1700000000, to_ts=1700003600, app_key_scopes=["timeseries_query"])
    assert "metrics_read" in str(exc_no_mr.value)
    assert recorded == []

    # With both scopes -> succeeds and calls https://api.datadoghq.com/api/v1/query
    data = conn.query_timeseries(
        "avg:orders.sync.errors{*}",
        from_ts=1700000000,
        to_ts=1700003600,
        app_key_scopes=REQUIRED_DATADOG_SCOPES,
    )
    assert data["series"][0]["metric"] == "orders.sync.errors"
    assert len(recorded) == 1
    assert recorded[0][0] == "https://api.datadoghq.com/api/v1/query"


def test_keys_never_appear_in_logs_or_errors(caplog):
    fake_api = "dd-api-secret-9999888877776666"
    fake_app = "dd-app-secret-1111222233334444"

    def failing_get(url: str, headers: dict[str, str], params: dict):
        raise RuntimeError(f"upstream rejected {headers['DD-API-KEY']} and {headers['DD-APPLICATION-KEY']}")

    conn = DatadogConnector(
        {"site": "datadoghq.eu", "api_key_ref": "api", "app_key_ref": "app", "environment": "prod"},
        secret_provider=lambda ref: fake_api if ref == "api" else fake_app,
        http_get=failing_get,
    )
    with caplog.at_level(logging.INFO, logger="cinipal.datadog"):
        conn.health(app_key_scopes=REQUIRED_DATADOG_SCOPES)
        with pytest.raises(RuntimeError) as exc:
            conn.query_timeseries("avg:cpu{*}", from_ts=1, to_ts=2, app_key_scopes=REQUIRED_DATADOG_SCOPES)

    assert fake_api not in str(exc.value)
    assert fake_app not in str(exc.value)
    assert fake_api not in caplog.text
    assert fake_app not in caplog.text
