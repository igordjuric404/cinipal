"""Single source of truth for Cinipal Slack bot scopes and auto-join config (M11-05)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

import yaml

# Fixed bot scope list shared by slack/cinipal.manifest.yaml, preflight, and health checks.
SLACK_BOT_SCOPES: tuple[str, ...] = (
    "app_mentions:read",
    "channels:read",
    "channels:join",
    "channels:history",
    "channels:write.topic",
    "groups:read",
    "groups:history",
    "im:read",
    "im:history",
    "im:write",
    "mpim:read",
    "mpim:history",
    "chat:write",
    "chat:write.public",
    "commands",
    "reactions:write",
    "reactions:read",
    "pins:write",
    "pins:read",
    "files:write",
    "files:read",
    "links:read",
    "links:write",
    "users:read",
    "users:read.email",
)

SLACK_OPTIONAL_SCOPES: frozenset[str] = frozenset({"channels:join"})

DEFAULT_MANIFEST_PATH = Path(__file__).resolve().parents[2] / "slack" / "cinipal.manifest.yaml"


def load_manifest_bot_scopes(manifest_path: Path | None = None) -> list[str]:
    """Load the oauth_config.scopes.bot list from the Slack app manifest."""
    path = manifest_path or DEFAULT_MANIFEST_PATH
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    scopes = data.get("oauth_config", {}).get("scopes", {}).get("bot", [])
    return [str(s) for s in scopes]


def slack_auto_join_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Return True when SLACK_AUTO_JOIN is enabled (default '1')."""
    source = os.environ if env is None else env
    raw = str(source.get("SLACK_AUTO_JOIN", "1")).strip().lower()
    return raw not in ("0", "false", "no", "off")
