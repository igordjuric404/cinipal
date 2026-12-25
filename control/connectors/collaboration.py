"""Chat, incident/on-call, and code/ticketing connectors (12 vendors)."""

from __future__ import annotations

from typing import Any

from control.connectors.base import (
    BaseConnector,
    ConnectorError,
    ConnectorMetadata,
    HealthCheckResult,
    check_allowlist,
)


class SlackConnector(BaseConnector):
    """Slack Web API connector for auth checks, channel listing, history, and posting."""

    metadata = ConnectorMetadata(
        vendor="slack",
        display_name="Slack",
        category="chat",
        description="Incident channels, alert routing, thread history, and interactive ChatOps.",
        default_url="https://slack.com/api",
        token_label="Bot token (xoxb-...)",
        scopes=("channels:read", "channels:history", "chat:write", "reactions:write"),
        health_checks=("POST /auth.test", "Channel list probe"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def _slack_call(self, method_name: str, *, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = self._expect_json("POST", f"/{method_name}", json_body=json_body or {})
        if not data.get("ok", False):
            err = data.get("error", "unknown_error")
            status = 401 if err in ("invalid_auth", "token_revoked", "not_authed") else 400
            raise ConnectorError(f"Slack API error ({method_name}): {err}", status_code=status, code="upstream_error")
        return dict(data)

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._slack_call("auth.test")
            return {"team": data.get("team"), "user": data.get("user")}

        return self._timed_health(_probe)

    def list_channels(self, *, limit: int = 100) -> list[dict[str, Any]]:
        data = self._slack_call("conversations.list", json_body={"limit": limit, "exclude_archived": True})
        return list(data.get("channels", []))

    def post_message(self, channel: str, text: str, *, thread_ts: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"channel": channel, "text": text}
        if thread_ts:
            payload["thread_ts"] = thread_ts
        return self._slack_call("chat.postMessage", json_body=payload)


class TeamsConnector(BaseConnector):
    """Microsoft Teams (Graph API) connector for teams, channels, and incident messages."""

    metadata = ConnectorMetadata(
        vendor="teams",
        display_name="Microsoft Teams",
        category="chat",
        description="Microsoft Teams incident channels, thread updates, and Adaptive Card alerts.",
        default_url="https://graph.microsoft.com/v1.0",
        token_label="Graph API bearer token",
        scopes=("Team.ReadBasic.All", "Channel.ReadBasic.All", "ChannelMessage.Read.All"),
        health_checks=("GET /me/joinedTeams",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/me/joinedTeams")
            return {"teams": len(data.get("value", []))}

        return self._timed_health(_probe)

    def list_channels(self, team_id: str) -> list[dict[str, Any]]:
        data = self._expect_json("GET", f"/teams/{team_id}/channels")
        return list(data.get("value", []))

    def send_channel_message(self, team_id: str, channel_id: str, content: str) -> dict[str, Any]:
        return dict(
            self._expect_json(
                "POST",
                f"/teams/{team_id}/channels/{channel_id}/messages",
                json_body={"body": {"content": content}},
            )
        )


class DiscordConnector(BaseConnector):
    """Discord REST API v10 bot connector for incident channels and triage notifications."""

    metadata = ConnectorMetadata(
        vendor="discord",
        display_name="Discord",
        category="chat",
        description="Discord war-room channels, alert notifications, and thread triage updates.",
        default_url="https://discord.com/api/v10",
        token_label="Discord Bot token",
        scopes=("bot", "messages.read", "messages.write"),
        health_checks=("GET /users/@me",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bot {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            me = self._expect_json("GET", "/users/@me")
            return {"username": me.get("username"), "id": me.get("id")}

        return self._timed_health(_probe)

    def list_guild_channels(self, guild_id: str) -> list[dict[str, Any]]:
        return list(self._expect_json("GET", f"/guilds/{guild_id}/channels"))

    def post_message(self, channel_id: str, content: str) -> dict[str, Any]:
        return dict(self._expect_json("POST", f"/channels/{channel_id}/messages", json_body={"content": content}))


class MattermostConnector(BaseConnector):
    """Mattermost v4 API connector for self-hosted ChatOps incident channels."""

    metadata = ConnectorMetadata(
        vendor="mattermost",
        display_name="Mattermost",
        category="chat",
        description="Self-hosted Mattermost incident channels, war-room posts, and thread sync.",
        default_url="https://mattermost.internal.example",
        token_label="Personal access / Bot token",
        scopes=("channels:read", "posts:read", "posts:write"),
        health_checks=("GET /api/v4/users/me",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            me = self._expect_json("GET", "/api/v4/users/me")
            return {"username": me.get("username"), "id": me.get("id")}

        return self._timed_health(_probe)

    def create_post(self, channel_id: str, message: str, *, root_id: str = "") -> dict[str, Any]:
        payload: dict[str, Any] = {"channel_id": channel_id, "message": message}
        if root_id:
            payload["root_id"] = root_id
        return dict(self._expect_json("POST", "/api/v4/posts", json_body=payload))


class PagerDutyConnector(BaseConnector):
    """PagerDuty REST API v2 read-only incidents, schedules, and on-call lookup connector."""

    metadata = ConnectorMetadata(
        vendor="pagerduty",
        display_name="PagerDuty",
        category="incident",
        description="On-call schedules, escalation policies, and active incident metadata.",
        default_url="https://api.pagerduty.com",
        token_label="REST API token",
        scopes=("incidents:read", "schedules:read", "oncalls:read", "services:read"),
        health_checks=("GET /abilities", "GET /oncalls"),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Token token={self.config.token}"
        headers["Accept"] = "application/vnd.pagerduty+json;version=2"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/abilities")
            return {"abilities": len(data.get("abilities", []))}

        return self._timed_health(_probe)

    def list_incidents(self, *, statuses: tuple[str, ...] = ("triggered", "acknowledged")) -> list[dict[str, Any]]:
        data = self._expect_json("GET", "/incidents", params={"statuses[]": list(statuses)})
        return list(data.get("incidents", []))

    def list_oncalls(self) -> list[dict[str, Any]]:
        data = self._expect_json("GET", "/oncalls")
        return list(data.get("oncalls", []))


class OpsgenieConnector(BaseConnector):
    """Opsgenie v2 API read-only alerts and on-call schedules connector."""

    metadata = ConnectorMetadata(
        vendor="opsgenie",
        display_name="Opsgenie",
        category="incident",
        description="Alert feeds, on-call rotations, responder teams, and timeline enrichment.",
        default_url="https://api.opsgenie.com",
        token_label="GenieKey API token",
        scopes=("alerts:read", "schedules:read", "teams:read"),
        health_checks=("GET /v2/schedules",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"GenieKey {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/v2/schedules")
            return {"schedules": len(data.get("data", []))}

        return self._timed_health(_probe)

    def list_alerts(self, *, query: str = "status: open", limit: int = 25) -> list[dict[str, Any]]:
        data = self._expect_json("GET", "/v2/alerts", params={"query": query, "limit": limit})
        return list(data.get("data", []))


class IncidentIoConnector(BaseConnector):
    """incident.io v2 API read-only incidents, schedules, and escalation paths connector."""

    metadata = ConnectorMetadata(
        vendor="incidentio",
        display_name="incident.io",
        category="incident",
        description="Active incidents, severities, on-call schedules, and escalation paths.",
        default_url="https://api.incident.io",
        token_label="incident.io API key",
        scopes=("incidents:read", "schedules:read", "escalation_paths:read"),
        health_checks=("GET /v2/incidents",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/v2/incidents", params={"page_size": 1})
            return {"incidents_visible": len(data.get("incidents", []))}

        return self._timed_health(_probe)

    def list_incidents(self, *, page_size: int = 25) -> list[dict[str, Any]]:
        data = self._expect_json("GET", "/v2/incidents", params={"page_size": page_size})
        return list(data.get("incidents", []))


class RootlyConnector(BaseConnector):
    """Rootly v1 API read-only incidents, services, and postmortems connector."""

    metadata = ConnectorMetadata(
        vendor="rootly",
        display_name="Rootly",
        category="incident",
        description="Incident lifecycle metadata, service catalog, and postmortem history.",
        default_url="https://api.rootly.com",
        token_label="Rootly API key",
        scopes=("incidents:read", "services:read", "post_mortems:read"),
        health_checks=("GET /v1/incidents",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._expect_json("GET", "/v1/incidents", params={"page[size]": 1})
            return {"incidents_visible": len(data.get("data", []))}

        return self._timed_health(_probe)

    def list_services(self) -> list[dict[str, Any]]:
        data = self._expect_json("GET", "/v1/services")
        return list(data.get("data", []))


class GitHubConnector(BaseConnector):
    """GitHub REST API read-only commits, deployments, and PRs connector with repo allowlist."""

    metadata = ConnectorMetadata(
        vendor="github",
        display_name="GitHub",
        category="code_ticketing",
        description="Read-only commits, deployments, and pull requests with repo allowlist guards.",
        default_url="https://api.github.com",
        token_label="Fine-grained PAT",
        scopes=("contents:read", "deployments:read", "pull_requests:read"),
        health_checks=("GET /user", "Repository allowlist enforcement"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            me = self._expect_json("GET", "/user")
            return {"login": me.get("login")}

        return self._timed_health(_probe)

    def list_deployments(self, repo: str, *, per_page: int = 10) -> list[dict[str, Any]]:
        allowed_repo = check_allowlist(repo, self.config, resource_kind="GitHub repository")
        return list(self._expect_json("GET", f"/repos/{allowed_repo}/deployments", params={"per_page": per_page}))

    def list_commits(self, repo: str, *, per_page: int = 20) -> list[dict[str, Any]]:
        allowed_repo = check_allowlist(repo, self.config, resource_kind="GitHub repository")
        return list(self._expect_json("GET", f"/repos/{allowed_repo}/commits", params={"per_page": per_page}))


class GitLabConnector(BaseConnector):
    """GitLab v4 REST API read-only deployments and merge requests with project allowlist."""

    metadata = ConnectorMetadata(
        vendor="gitlab",
        display_name="GitLab",
        category="code_ticketing",
        description="Read-only GitLab deployments, pipelines, and merge requests for change correlation.",
        default_url="https://gitlab.com",
        token_label="Project / Personal access token",
        scopes=("read_api", "read_repository"),
        health_checks=("GET /api/v4/user", "Project allowlist check"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["PRIVATE-TOKEN"] = self.config.token
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            me = self._expect_json("GET", "/api/v4/user")
            return {"username": me.get("username")}

        return self._timed_health(_probe)

    def list_deployments(self, project_id: str, *, per_page: int = 10) -> list[dict[str, Any]]:
        allowed = check_allowlist(project_id, self.config, resource_kind="GitLab project")
        return list(self._expect_json("GET", f"/api/v4/projects/{allowed}/deployments", params={"per_page": per_page}))


class JiraConnector(BaseConnector):
    """Jira Cloud REST API v3 read-only issue search with project allowlist."""

    metadata = ConnectorMetadata(
        vendor="jira",
        display_name="Jira",
        category="code_ticketing",
        description="Read-only Jira incident tickets, change issues, and JQL search per allowed project.",
        default_url="https://example.atlassian.net",
        token_label="Jira API token",
        scopes=("read:jira-work", "read:jira-user"),
        health_checks=("GET /rest/api/3/myself", "Project allowlist check"),
        supports_allowlist=True,
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = f"Bearer {self.config.token}"
        return headers

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            me = self._expect_json("GET", "/rest/api/3/myself")
            return {"account_id": me.get("accountId"), "display_name": me.get("displayName")}

        return self._timed_health(_probe)

    def search_project_issues(self, project_key: str, *, jql_extra: str = "", max_results: int = 20) -> list[dict[str, Any]]:
        allowed_project = check_allowlist(project_key, self.config, resource_kind="Jira project")
        jql = f"project = {allowed_project}"
        if jql_extra:
            jql = f"{jql} AND ({jql_extra})"
        payload = self._expect_json(
            "POST",
            "/rest/api/3/search/jql",
            json_body={"jql": jql, "maxResults": max_results},
        )
        return list(payload.get("issues", []))


class LinearConnector(BaseConnector):
    """Linear GraphQL API read-only viewer, teams, and issues connector."""

    metadata = ConnectorMetadata(
        vendor="linear",
        display_name="Linear",
        category="code_ticketing",
        description="Read-only Linear issues, triage queues, and engineering team context.",
        default_url="https://api.linear.app",
        token_label="Linear API key",
        scopes=("read",),
        health_checks=("POST /graphql viewer probe",),
    )

    def _default_headers(self) -> dict[str, str]:
        headers = super()._default_headers()
        headers["Authorization"] = self.config.token
        return headers

    def _graphql(self, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        data = self._expect_json("POST", "/graphql", json_body={"query": query, "variables": variables or {}})
        if data.get("errors"):
            first = data["errors"][0].get("message", "GraphQL error")
            raise ConnectorError(f"Linear GraphQL error: {first}", code="upstream_error")
        return dict(data.get("data", {}))

    def health_check(self) -> HealthCheckResult:
        def _probe() -> dict[str, Any]:
            data = self._graphql("{ viewer { id name email } }")
            return {"viewer": data.get("viewer", {})}

        return self._timed_health(_probe)

    def list_issues(self, *, first: int = 20) -> list[dict[str, Any]]:
        data = self._graphql(
            "query($first: Int!) { issues(first: $first) { nodes { id identifier title state { name } } } }",
            {"first": first},
        )
        return list(data.get("issues", {}).get("nodes", []))


COLLABORATION_CONNECTORS: tuple[type[BaseConnector], ...] = (
    SlackConnector,
    TeamsConnector,
    DiscordConnector,
    MattermostConnector,
    PagerDutyConnector,
    OpsgenieConnector,
    IncidentIoConnector,
    RootlyConnector,
    GitHubConnector,
    GitLabConnector,
    JiraConnector,
    LinearConnector,
)

__all__ = [
    "COLLABORATION_CONNECTORS",
    "DiscordConnector",
    "GitHubConnector",
    "GitLabConnector",
    "IncidentIoConnector",
    "JiraConnector",
    "LinearConnector",
    "MattermostConnector",
    "OpsgenieConnector",
    "PagerDutyConnector",
    "RootlyConnector",
    "SlackConnector",
    "TeamsConnector",
]
