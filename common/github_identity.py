"""GitHub write identity: approver tokens, 8-hour expiry, and write App permissions (M03-15).

A GitHub write runs as the approver's own GitHub user token. The shared connection
credential is never used as a fallback. Tokens last at most 8 hours and are not refreshed.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import urlencode

TOKEN_TTL = timedelta(hours=8)
PROVIDER_GITHUB = "github"
CONNECT_GITHUB_MESSAGE = "Connect GitHub to approve this action"
WRITE_APP_PERMISSIONS: dict[str, str] = {
    "contents": "write",
    "pull_requests": "write",
    "actions": "write",
}
GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_REFRESH_URL = "https://github.com/login/oauth/access_token"
PURPOSE_USER_OAUTH_TOKEN = "user_oauth_token"


class GitHubIdentityError(PermissionError):
    """Raised when a GitHub write cannot run as the approver."""


class GitHubPermissionError(PermissionError):
    """Raised when a GitHub App used for writes lacks the required permissions."""


class GitHubOAuthClient(Protocol):
    """GitHub user-token client. Tests inject a fake; production talks to GitHub."""

    calls: list[tuple[str, str]]

    def authorize_url(self, *, state: str, redirect_uri: str) -> str: ...

    def exchange_code(self, code: str, *, redirect_uri: str) -> dict[str, Any]: ...

    def refresh_token(self, refresh_token: str) -> dict[str, Any]: ...


def _now(clock=None) -> datetime:
    if clock is None:
        return datetime.now(timezone.utc)
    value = clock() if callable(clock) else clock
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def token_expires_at(issued_at: datetime | None = None, *, clock=None) -> datetime:
    """WF-091: a user token lasts at most 8 hours from issue and is not refreshed."""
    start = issued_at if issued_at is not None else _now(clock)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    return start + TOKEN_TTL


def is_github_write(
    *,
    tool_id: str | None = None,
    action: str | None = None,
    plugin: str | None = None,
    target: str | None = None,
    connection_plugin: str | None = None,
) -> bool:
    """True when the request is a GitHub write that must run as the approver."""
    names = [
        str(value).strip().lower()
        for value in (tool_id, action, plugin, target, connection_plugin)
        if value
    ]
    for name in names:
        if name == "github" or name.startswith("github_") or name.startswith("github."):
            return True
    return False


def is_github_write_request(row: Mapping[str, Any] | None) -> bool:
    if not row:
        return False
    args = row.get("args") if isinstance(row.get("args"), dict) else {}
    return is_github_write(
        tool_id=row.get("tool_id"),
        action=row.get("action") or args.get("action"),
        plugin=row.get("plugin"),
        target=row.get("target") or args.get("target"),
        connection_plugin=row.get("connection_plugin"),
    )


def _permission_rank(level: str) -> int:
    return {"none": 0, "read": 1, "write": 2, "admin": 3}.get(level, -1)


def validate_write_app_permissions(permissions: Mapping[str, Any] | None) -> dict[str, str]:
    """WF-133: write tools need Read and write on Contents, Pull requests and Actions."""
    norm = {str(k).strip().lower(): str(v).strip().lower() for k, v in (permissions or {}).items()}
    missing = []
    for name, required in WRITE_APP_PERMISSIONS.items():
        got = norm.get(name, "none")
        if _permission_rank(got) < _permission_rank(required):
            missing.append(f"{name}:{required}")
    if missing:
        raise GitHubPermissionError(
            "GitHub App for write tools requires Read and write on Contents, Pull requests "
            f"and Actions; missing {', '.join(missing)} (REQ-WF-133)"
        )
    return {name: norm[name] for name in WRITE_APP_PERMISSIONS}


def write_connection_permissions(connection: Mapping[str, Any] | None) -> dict[str, Any]:
    block = dict(connection or {})
    perms = block.get("permissions") or block.get("app_permissions") or block.get("required_write_permissions")
    return dict(perms) if isinstance(perms, Mapping) else {}


def check_github_write_connection(
    *,
    integration_type: str,
    disable_writes: bool,
    connection: Mapping[str, Any] | None,
) -> None:
    """Refuse a GitHub write connection whose App permissions are below the write manifest."""
    if str(integration_type).strip().lower() != "github" or disable_writes:
        return
    validate_write_app_permissions(write_connection_permissions(connection))


def github_signin_path(request_id: str) -> str:
    return f"/auth/github/login?{urlencode({'return_to': f'/approve/{request_id}'})}"


class LiveGitHubOAuthClient:
    """Production GitHub OAuth client. Refresh exists only so callers can prove it is unused."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        http=None,
        authorize_base: str = GITHUB_AUTHORIZE_URL,
        token_url: str = GITHUB_TOKEN_URL,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self._http = http
        self._authorize_base = authorize_base
        self._token_url = token_url
        self.calls: list[tuple[str, str]] = []

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        query = urlencode({
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "allow_signup": "false",
        })
        return f"{self._authorize_base}?{query}"

    def exchange_code(self, code: str, *, redirect_uri: str) -> dict[str, Any]:
        self.calls.append(("exchange", code))
        return self._token_request({
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
        })

    def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        self.calls.append(("refresh", refresh_token))
        return self._token_request({
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        })

    def _token_request(self, payload: dict[str, str]) -> dict[str, Any]:
        if self._http is None:
            import httpx
            client = httpx.Client(timeout=10.0)
            close = True
        else:
            client = self._http
            close = False
        try:
            response = client.post(
                self._token_url,
                data=payload,
                headers={"Accept": "application/json"},
            )
        finally:
            if close:
                client.close()
        if response.status_code != 200:
            raise GitHubIdentityError("GitHub token exchange failed")
        data = response.json()
        if not isinstance(data, dict) or not data.get("access_token"):
            raise GitHubIdentityError("GitHub token exchange returned no access token")
        return data


class FakeGitHubOAuthClient:
    """In-memory GitHub client for unit tests. Records every call; never talks to the network."""

    def __init__(self, tokens: Mapping[str, str] | None = None) -> None:
        self.tokens = dict(tokens or {})
        self.calls: list[tuple[str, str]] = []
        self.refresh_calls = 0

    def authorize_url(self, *, state: str, redirect_uri: str) -> str:
        self.calls.append(("authorize", state))
        return f"https://github.test/login/oauth/authorize?{urlencode({'state': state, 'redirect_uri': redirect_uri})}"

    def exchange_code(self, code: str, *, redirect_uri: str) -> dict[str, Any]:
        self.calls.append(("exchange", code))
        token = self.tokens.get(code, f"ghu_synthetic_{code}")
        return {"access_token": token, "token_type": "bearer", "expires_in": 28800}

    def refresh_token(self, refresh_token: str) -> dict[str, Any]:
        self.calls.append(("refresh", refresh_token))
        self.refresh_calls += 1
        raise GitHubIdentityError("GitHub user tokens are not refreshed (REQ-WF-091)")
