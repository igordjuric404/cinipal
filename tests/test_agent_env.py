"""Unit test verifying agent container launch env contains no connector credentials (M17-03, REQ-DEP-201)."""

from __future__ import annotations

import pytest

from connector.app.agent import docker_command

FORBIDDEN_CONNECTOR_CREDENTIAL_ENVS = frozenset({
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
})


@pytest.mark.parametrize("turn", ["investigate", "verify", "ask", "runbook", "review"])
def test_agent_docker_command_has_no_connector_credentials(turn: str):
    cmd = docker_command("C123", turn, f"cinipal-agent-C123-{turn}")
    env_names = set()
    for idx, arg in enumerate(cmd):
        if arg == "-e" and idx + 1 < len(cmd):
            env_names.add(cmd[idx + 1].split("=", 1)[0])
        elif arg.startswith("-e") and len(arg) > 2:
            env_names.add(arg[2:].split("=", 1)[0])

    leaked = sorted(env_names & FORBIDDEN_CONNECTOR_CREDENTIAL_ENVS)
    assert leaked == [], f"connector credentials leaked into agent container env: {leaked}"
    # Tool server bearer token is passed, never raw connector secrets
    assert "CINIPAL_TOOLS_TOKEN" in env_names
