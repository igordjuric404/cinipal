"""Agent environment isolation checks for M02-05 tool server boundary."""

from __future__ import annotations

import json
import pathlib
import subprocess
from unittest import mock

import pytest

from connector.app import agent
from tools.tokens import verify_turn_token

REPO = pathlib.Path(__file__).resolve().parent.parent

ALLOWED_AGENT_ENV = {
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CURSOR_API_KEY",
    "AGENT_BACKEND",
    "AGENT_MODEL",
    "AGENT_MODE",
    "CINIPAL_TOOLS_URL",
    "CINIPAL_TOOLS_TOKEN",
    "CALL_TIMEOUT_TOOL_S",
    "CALL_RETRIES_TOOL",
}

FORBIDDEN_AGENT_ENV = {
    "LOKI_URL",
    "PROM_URL",
    "GRAFANA_URL",
    "SLACK_BOT_TOKEN",
    "SLACK_APP_TOKEN",
    "DATABASE_URL",
    "CINIPAL_KEK_FILE",
    "TOOLS_TOKEN_SECRET",
    "ORDERS_SYNC_URL",
    "CINIPAL_CONNECTOR_SERVICE_KEY",
}


def test_agent_docker_command_has_only_model_token_and_tools_boundary():
    cmd = agent.docker_command("C999", "investigate", "cinipal-agent-C999-investigate-1")
    env_names = {cmd[i + 1] for i, part in enumerate(cmd) if part == "-e"}
    assert env_names == ALLOWED_AGENT_ENV
    assert env_names.isdisjoint(FORBIDDEN_AGENT_ENV)


def test_agent_compose_has_no_direct_connector_urls_or_secrets():
    text = (REPO / "agent" / "compose.yml").read_text(encoding="utf-8")
    for forbidden in FORBIDDEN_AGENT_ENV:
        assert forbidden not in text


def test_tools_compose_is_internal_only_and_holds_upstream_urls():
    text = (REPO / "tools" / "compose.yml").read_text(encoding="utf-8")
    assert "container_name: cinipal-tools" in text
    assert "expose:" in text
    assert "\n    ports:" not in text
    assert "LOKI_URL:" in text
    assert "PROM_URL:" in text
    assert "GRAFANA_URL:" in text
    assert "cap_drop:" in text
    assert "no-new-privileges:true" in text


def test_agent_bin_keeps_deny_rules_and_thin_helpers():
    wrapper = (REPO / "agent" / "bin" / "cinipal-agent").read_text(encoding="utf-8")
    assert "Bash(cinipal-logs *)" in wrapper
    assert "Bash(cinipal-metrics *)" in wrapper
    assert "--disallowedTools" in wrapper

    logs_helper = (REPO / "agent" / "bin" / "cinipal-logs").read_text(encoding="utf-8")
    metrics_helper = (REPO / "agent" / "bin" / "cinipal-metrics").read_text(encoding="utf-8")
    assert "LOKI_URL" not in logs_helper
    assert "PROM_URL" not in metrics_helper
    assert "CINIPAL_TOOLS_URL" in logs_helper
    assert "CINIPAL_TOOLS_TOKEN" in logs_helper
    assert "CINIPAL_TOOLS_URL" in metrics_helper
    assert "CINIPAL_TOOLS_TOKEN" in metrics_helper


def test_run_turn_mints_investigation_bound_turn_token():
    captured_env: dict[str, str] = {}

    class _FakeProc:
        def __init__(self, cmd, env, **_kwargs):
            captured_env.update(env)
            self.stdin = mock.MagicMock()
            self.stdout = [json.dumps({"type": "cinipal_result", "ok": True}) + "\n"]
            self.stderr = []
            self.returncode = 0

        def wait(self):
            return 0

        def kill(self):
            pass

    org_id = "00000000-0000-0000-0000-000000000001"
    inv_id = "11111111-1111-1111-1111-111111111111"
    with (
        mock.patch.object(subprocess, "run"),
        mock.patch.object(subprocess, "Popen", side_effect=_FakeProc),
    ):
        res = agent.run_turn(
            "C123",
            "investigate",
            {"alert": "test"},
            lambda _obj: None,
            "cinipal-agent-C123-investigate-1",
            org_id=org_id,
            investigation_id=inv_id,
        )

    assert res["ok"] is True
    assert captured_env["CINIPAL_TOOLS_URL"] == "http://tools:8075"
    claims = verify_turn_token(
        captured_env["CINIPAL_TOOLS_TOKEN"],
        expected_org_id=org_id,
        expected_investigation_id=inv_id,
    )
    assert claims.org_id == org_id
    assert claims.investigation_id == inv_id
    assert claims.turn == "investigate"


@pytest.mark.parametrize("turn", ["investigate", "verify", "ask", "runbook", "review"])
def test_agent_docker_command_has_no_connector_credentials(turn: str):
    """M17-03 (REQ-DEP-201): agent container launch env never includes connector credentials."""
    forbidden = {
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "DD_API_KEY",
        "DD_APP_KEY",
        "DATADOG_API_KEY",
        "SENTRY_AUTH_TOKEN",
        "GITHUB_TOKEN",
        "GH_TOKEN",
        "GRAFANA_TOKEN",
        "GRAFANA_API_KEY",
        "KUBECONFIG",
        "DATABASE_URL",
        "POSTGRES_PASSWORD",
        "SLACK_BOT_TOKEN",
        "SLACK_APP_TOKEN",
        "PAGERDUTY_API_KEY",
        "OPSGENIE_API_KEY",
    }
    cmd = agent.docker_command("C123", turn, f"cinipal-agent-C123-{turn}")
    env_names = set()
    for idx, arg in enumerate(cmd):
        if arg == "-e" and idx + 1 < len(cmd):
            env_names.add(cmd[idx + 1].split("=", 1)[0])
        elif arg.startswith("-e") and len(arg) > 2:
            env_names.add(arg[2:].split("=", 1)[0])
    assert sorted(env_names & forbidden) == []
    assert "CINIPAL_TOOLS_TOKEN" in env_names
