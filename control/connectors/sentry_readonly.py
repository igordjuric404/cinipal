"""Sentry read-only connector enforcing minimal read scopes and no-DSN reads (M09-06).

Covers:
- REQ-INT-192: Only read scopes for event, project, releases, org, member, team, and alerts;
  any missing read scope or any `:write`/`:admin` scope on those areas is refused at connect.
- REQ-INT-193: No DSN field in config schema and no read call ever uses a Sentry DSN.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable

SENTRY_READ_AREAS: frozenset[str] = frozenset({
    "event",
    "project",
    "releases",
    "org",
    "member",
    "team",
    "alerts",
})

REQUIRED_SENTRY_SCOPES: frozenset[str] = frozenset(f"{area}:read" for area in SENTRY_READ_AREAS)
_FORBIDDEN_LEVELS: frozenset[str] = frozenset({"write", "admin"})
_DSN_RE = re.compile(r"^https?://[^/@]+@[^/]*sentry\.io/\d+", re.IGNORECASE)


class SentryConfigError(ValueError):
    """Raised when Sentry connector config is invalid or contains a forbidden DSN."""


class SentryScopeError(PermissionError):
    """Raised when a Sentry API token lacks required read scopes or holds write/admin scopes."""


@dataclass(frozen=True)
class SentryToolSpec:
    name: str
    description: str
    scope_area: str
    read_only: bool = True


def config_schema() -> dict[str, Any]:
    """Config schema for the Sentry read-only connection (intentionally omits DSN; REQ-INT-193)."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["org", "secret_ref", "environment"],
        "properties": {
            "org": {"type": "string", "minLength": 1},
            "secret_ref": {"type": "string", "minLength": 1},
            "environment": {"type": "string", "minLength": 1},
            "base_url": {"type": "string", "default": "https://sentry.io"},
        },
    }


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate Sentry connection config and refuse any DSN key or DSN-shaped URL."""
    if not isinstance(cfg, dict):
        raise SentryConfigError("config must be a mapping")
    for k in cfg:
        if "dsn" in str(k).lower():
            raise SentryConfigError(
                "Sentry DSN is an ingest key and is forbidden in read connector config (REQ-INT-193)"
            )
    org = str(cfg.get("org") or "").strip()
    secret_ref = str(cfg.get("secret_ref") or "").strip()
    environment = str(cfg.get("environment") or "").strip()
    base_url = str(cfg.get("base_url") or "https://sentry.io").strip().rstrip("/")
    if not org or not secret_ref or not environment:
        raise SentryConfigError("org, secret_ref, and environment are required")
    if _DSN_RE.match(base_url) or "@" in base_url.split("://", 1)[-1].split("/", 1)[0]:
        raise SentryConfigError("base_url must be a Sentry API origin, never a DSN (REQ-INT-193)")
    return {
        "org": org,
        "secret_ref": secret_ref,
        "environment": environment,
        "base_url": base_url,
    }


def validate_token_scopes(scopes: Iterable[str]) -> list[str]:
    """Enforce REQ-INT-192: all 7 read areas present, zero `:write`/`:admin` scopes on those areas."""
    normalized = {str(s).strip().lower() for s in scopes if str(s).strip()}

    forbidden: list[str] = []
    for scope in sorted(normalized):
        if ":" not in scope:
            continue
        area, level = scope.split(":", 1)
        if area in SENTRY_READ_AREAS and level in _FORBIDDEN_LEVELS:
            forbidden.append(scope)
    if forbidden:
        raise SentryScopeError(
            f"Sentry token carries disallowed write/admin scopes: {', '.join(forbidden)} (REQ-INT-192)"
        )

    missing = sorted(REQUIRED_SENTRY_SCOPES - normalized)
    if missing:
        raise SentryScopeError(
            f"Sentry token is missing required read scopes: {', '.join(missing)} (REQ-INT-192)"
        )
    return sorted(normalized)


SENTRY_TOOLS: tuple[SentryToolSpec, ...] = (
    SentryToolSpec(
        name="sentry_list_issues",
        description="List issues and recent events for a Sentry organization.",
        scope_area="event",
    ),
    SentryToolSpec(
        name="sentry_list_projects",
        description="List projects in a Sentry organization.",
        scope_area="project",
    ),
    SentryToolSpec(
        name="sentry_list_releases",
        description="List releases deployed in a Sentry organization.",
        scope_area="releases",
    ),
    SentryToolSpec(
        name="sentry_get_organization",
        description="Read Sentry organization metadata.",
        scope_area="org",
    ),
    SentryToolSpec(
        name="sentry_list_members",
        description="List members of a Sentry organization.",
        scope_area="member",
    ),
    SentryToolSpec(
        name="sentry_list_teams",
        description="List teams in a Sentry organization.",
        scope_area="team",
    ),
    SentryToolSpec(
        name="sentry_list_alert_rules",
        description="List alert rules configured in a Sentry organization.",
        scope_area="alerts",
    ),
)


class SentryReadConnector:
    """M02-style read-only Sentry connector plugin."""

    plugin_type = "sentry"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        token_provider: Callable[[str], str],
        http_get: Callable[[str, dict[str, str]], Any] | None = None,
    ) -> None:
        self.config = validate_config(config)
        self._token_provider = token_provider
        self._http_get = http_get

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[SentryToolSpec]:
        return list(SENTRY_TOOLS)

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _auth_headers(self) -> dict[str, str]:
        token = self._token_provider(self.config["secret_ref"])
        if not token or _DSN_RE.match(token):
            raise SentryConfigError("Sentry API token is missing or looks like a DSN (REQ-INT-193)")
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    def health(self, *, token_scopes: Iterable[str], project: str = "orders-sync") -> dict[str, Any]:
        validated = validate_token_scopes(token_scopes)
        headers = self._auth_headers()
        if self._http_get is not None:
            url = f"{self.config['base_url']}/api/0/projects/{self.config['org']}/{project}/issues/"
            self._http_get(url, headers)
        return {
            "ok": True,
            "org": self.config["org"],
            "environment": self.config["environment"],
            "scopes": validated,
        }

    def list_issues(self, project: str = "orders-sync") -> Any:
        if self._http_get is None:
            raise RuntimeError("http_get transport is not configured")
        url = f"{self.config['base_url']}/api/0/projects/{self.config['org']}/{project}/issues/"
        return self._http_get(url, self._auth_headers())
