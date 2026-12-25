"""M17-05: Gateway and connector liveness (/healthz) and readiness (/readyz) probes (REQ-DEP-041)."""

from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from app.store import MemoryStore
from fastapi.testclient import TestClient

from gateway.health import check_readiness, create_health_app, resolve_http_port, sanitize_detail


class _FailingPostgresStore:
    is_memory = False

    @contextmanager
    def connection(self):
        raise ConnectionError("postgresql://cinipal:super-secret-pg-pass@postgres:5432/cinipal refused")
        yield  # pragma: no cover


class _HealthyPostgresStore:
    is_memory = False

    @contextmanager
    def connection(self):
        class _Conn:
            def execute(self, sql: str):
                assert sql == "SELECT 1"

        yield _Conn()


def test_http_port_defaults_to_8080_and_reads_env():
    assert resolve_http_port({}) == 8080
    assert resolve_http_port({"HTTP_PORT": "9091"}) == 9091
    with pytest.raises(ValueError):
        resolve_http_port({"HTTP_PORT": "70000"})


def test_healthz_returns_200_even_when_dependencies_are_down():
    app = create_health_app(
        slack_connected=lambda: False,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=_FailingPostgresStore(),
        http_probe=lambda url, timeout: (False, "connection refused"),
    )
    client = TestClient(app)

    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_readyz_returns_200_when_all_dependencies_are_reachable():
    probed: list[tuple[str, float]] = []

    def _ok_probe(url: str, timeout_s: float) -> tuple[bool, str]:
        probed.append((url, timeout_s))
        return True, "ok"

    app = create_health_app(
        slack_connected=lambda: True,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=_HealthyPostgresStore(),
        timeout_s=1.5,
        http_probe=_ok_probe,
    )
    client = TestClient(app)

    res = client.get("/readyz")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["checks"]["slack"]["ok"] is True
    assert body["checks"]["loki"]["ok"] is True
    assert body["checks"]["prometheus"]["ok"] is True
    assert body["checks"]["postgres"]["ok"] is True
    assert probed == [("http://lgtm:3100/ready", 1.5), ("http://lgtm:9090/-/ready", 1.5)]


def test_readyz_returns_503_when_slack_is_disconnected():
    app = create_health_app(
        slack_connected=lambda: False,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=MemoryStore(),
        http_probe=lambda url, timeout: (True, "ok"),
    )
    client = TestClient(app)

    res = client.get("/readyz")
    assert res.status_code == 503
    body = res.json()
    assert body["ok"] is False
    assert body["checks"]["slack"]["ok"] is False
    assert body["checks"]["loki"]["ok"] is True


def test_readyz_returns_503_when_loki_is_unreachable():
    def _loki_down(url: str, timeout_s: float) -> tuple[bool, str]:
        if ":3100" in url:
            return False, "TimeoutError: timed out"
        return True, "ok"

    app = create_health_app(
        slack_connected=lambda: True,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=MemoryStore(),
        http_probe=_loki_down,
    )
    client = TestClient(app)

    res = client.get("/readyz")
    assert res.status_code == 503
    body = res.json()
    assert body["ok"] is False
    assert body["checks"]["loki"]["ok"] is False
    assert body["checks"]["prometheus"]["ok"] is True


def test_readyz_returns_503_when_postgres_is_unreachable():
    app = create_health_app(
        slack_connected=lambda: True,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=_FailingPostgresStore(),
        http_probe=lambda url, timeout: (True, "ok"),
    )
    client = TestClient(app)

    res = client.get("/readyz")
    assert res.status_code == 503
    body = res.json()
    assert body["ok"] is False
    assert body["checks"]["postgres"]["ok"] is False
    assert "super-secret-pg-pass" not in json.dumps(body)


def test_readyz_never_leaks_tokens_in_response_body(monkeypatch):
    slack_token = "xoxb-111222333444-555666777888-SecretSlackTokenValueXYZ"
    monkeypatch.setenv("SLACK_BOT_TOKEN", slack_token)
    planted = [
        slack_token,
        "xapp-1-A0123456789-9999999999999-abcdef1234567890abcdef1234567890",
        "sk-ant-api03-abcdefghijklmnop1234567890",
        "crsr_abcdefghijklmnop1234567890",
        "super-secret-bearer-xyz",
        "secret-query-token-999",
        "super-secret-pg-pass",
    ]

    def _leaky_slack():
        raise RuntimeError(f"auth failed with {slack_token} and Bearer super-secret-bearer-xyz")

    def _leaky_probe(url: str, timeout_s: float) -> tuple[bool, str]:
        if ":3100" in url:
            raise RuntimeError(
                "GET https://svc:pw123@loki.internal:3100/ready?token=secret-query-token-999 "
                "failed: sk-ant-api03-abcdefghijklmnop1234567890"
            )
        return False, f"err {planted[1]} {planted[3]}"

    app = create_health_app(
        slack_connected=_leaky_slack,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=_FailingPostgresStore(),
        http_probe=_leaky_probe,
    )
    client = TestClient(app)

    res = client.get("/readyz")
    assert res.status_code == 503
    raw = res.text
    for secret in planted:
        assert secret not in raw, f"leaked {secret!r} in /readyz response"
    assert "pw123" not in raw


def test_check_readiness_and_sanitize_detail_directly():
    ok, body = check_readiness(
        slack_connected=lambda: True,
        loki_url="http://lgtm:3100",
        prometheus_url="http://lgtm:9090",
        store=MemoryStore(),
        http_probe=lambda url, timeout: (True, "ok"),
    )
    assert ok is True
    assert body["ok"] is True
    assert "secret-token" not in sanitize_detail("Authorization: Bearer secret-token")
