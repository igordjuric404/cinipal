"""Unit tests for M09-06 Sentry read-only connection (REQ-INT-192, REQ-INT-193)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from control.connectors.sentry_readonly import (
    REQUIRED_SENTRY_SCOPES,
    SENTRY_READ_AREAS,
    SentryConfigError,
    SentryReadConnector,
    SentryScopeError,
    config_schema,
    validate_config,
    validate_token_scopes,
)
from mocks.app import DEFAULT_TOKENS, create_vendor_app


@pytest.mark.parametrize("missing_area", sorted(SENTRY_READ_AREAS))
def test_token_missing_any_required_read_area_is_refused(missing_area: str):
    incomplete = sorted(REQUIRED_SENTRY_SCOPES - {f"{missing_area}:read"})
    with pytest.raises(SentryScopeError) as exc:
        validate_token_scopes(incomplete)
    assert f"{missing_area}:read" in str(exc.value)


@pytest.mark.parametrize("area", sorted(SENTRY_READ_AREAS))
@pytest.mark.parametrize("level", ["write", "admin"])
def test_token_with_write_or_admin_scope_is_refused(area: str, level: str):
    scopes = sorted(REQUIRED_SENTRY_SCOPES | {f"{area}:{level}"})
    with pytest.raises(SentryScopeError) as exc:
        validate_token_scopes(scopes)
    assert f"{area}:{level}" in str(exc.value)


def test_exact_seven_read_scopes_pass():
    validated = validate_token_scopes(REQUIRED_SENTRY_SCOPES)
    assert set(validated) == REQUIRED_SENTRY_SCOPES


def test_config_schema_has_no_dsn_and_dsn_is_refused():
    schema = config_schema()
    props = {k.lower() for k in schema["properties"]}
    assert not any("dsn" in p for p in props)

    with pytest.raises(SentryConfigError):
        validate_config({
            "org": "acme",
            "secret_ref": "sentry-token",
            "environment": "prod",
            "dsn": "https://abc123@o1.ingest.sentry.io/42",
        })

    with pytest.raises(SentryConfigError):
        validate_config({
            "org": "acme",
            "secret_ref": "sentry-token",
            "environment": "prod",
            "base_url": "https://abc123@o1.ingest.sentry.io/42",
        })

    conn = SentryReadConnector(
        {"org": "acme", "secret_ref": "sentry-token", "environment": "prod"},
        token_provider=lambda _ref: "https://abc123@o1.ingest.sentry.io/42",
    )
    with pytest.raises(SentryConfigError):
        conn.health(token_scopes=REQUIRED_SENTRY_SCOPES)


def test_every_read_tool_is_tagged_with_allowed_scope_area():
    tools = SentryReadConnector.tools()
    assert len(tools) == 7
    seen_areas: set[str] = set()
    for tool in tools:
        assert tool.read_only is True
        assert tool.scope_area in SENTRY_READ_AREAS
        seen_areas.add(tool.scope_area)
    assert seen_areas == SENTRY_READ_AREAS


def test_sentry_connector_reads_issues_against_m09_15_mock():
    mock_client = TestClient(create_vendor_app("sentry"))

    def http_get(url: str, headers: dict[str, str]):
        path = url.replace("https://sentry.mock", "")
        resp = mock_client.get(path, headers=headers)
        assert resp.status_code == 200
        return resp.json()

    conn = SentryReadConnector(
        {
            "org": "cinipal-demo",
            "secret_ref": "sentry-prod-api-token",
            "environment": "prod",
            "base_url": "https://sentry.mock",
        },
        token_provider=lambda _ref: DEFAULT_TOKENS["sentry"],
        http_get=http_get,
    )
    status = conn.health(token_scopes=REQUIRED_SENTRY_SCOPES)
    assert status["ok"] is True
    issues = conn.list_issues()
    assert isinstance(issues, list)
    assert len(issues) >= 1
