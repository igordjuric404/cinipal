"""Shared alert-filter and Slack channel-pattern matching helpers (M05-03)."""

from __future__ import annotations

import re
from typing import Any

DEFAULT_CHANNEL_PATTERN = "inc-*"
FILTER_ROUTE_BLOCK = "cinipal_alert_filter"
FILTER_LEVELS = frozenset({"off", "investigate", "handle_pages"})
FILTER_MODES = frozenset({"triage", "adaptive", "always_deep"})
DEFAULT_FILTER_MODE = "adaptive"
HANDLE_PAGES_MODE = "always_deep"


def wildcard_to_regex(pattern: str) -> str:
    """Convert a Slack channel wildcard pattern to an anchored regex string.

    Only `*` (any number of characters) and `?` (exactly one character) are special;
    every regex metacharacter in the pattern is escaped and therefore literal.
    """
    out: list[str] = ["^"]
    for char in str(pattern or ""):
        if char == "*":
            out.append(".*")
        elif char == "?":
            out.append(".")
        else:
            out.append(re.escape(char))
    out.append("$")
    return "".join(out)


def channel_pattern_matches(pattern: str, channel_name: str) -> bool:
    """True when `channel_name` matches the `*`/`?` wildcard pattern exactly."""
    return re.match(wildcard_to_regex(pattern), str(channel_name or "")) is not None


def default_channel_pattern(prefix: str) -> str:
    """The wildcard pattern equivalent of the legacy incident-channel prefix."""
    prefix = str(prefix or "")
    return prefix if "*" in prefix or "?" in prefix else f"{prefix}*"


def _scalar_matches(expected: Any, actual: Any) -> bool:
    if isinstance(expected, (list, tuple, set)):
        return any(_scalar_matches(item, actual) for item in expected)
    if actual is None:
        return False
    if isinstance(expected, str):
        return str(actual) == expected
    return actual == expected


def filter_matches(
    match: dict[str, Any] | None,
    *,
    labels: dict[str, Any],
    name: str = "",
    source: str = "",
) -> bool:
    """True when an alert matches one filter's `match` object.

    Supported keys are `labels` (a subset match), `name`, `severity`, and `source`.
    Scalars compare exactly; a list value means any of its entries. An empty or missing
    match object matches every alert.
    """
    if not match:
        return True
    if not isinstance(match, dict):
        return False

    expected_labels = match.get("labels")
    if expected_labels is not None:
        if not isinstance(expected_labels, dict):
            return False
        for key, expected in expected_labels.items():
            if not _scalar_matches(expected, labels.get(key)):
                return False

    if "name" in match and match.get("name") is not None:
        alert_name = str(labels.get("alertname") or name or "")
        if not _scalar_matches(match.get("name"), alert_name):
            return False

    if "severity" in match and match.get("severity") is not None:
        if not _scalar_matches(match.get("severity"), labels.get("severity")):
            return False

    if "source" in match and match.get("source") is not None:
        if not _scalar_matches(match.get("source"), source):
            return False

    return True


def effective_filter_mode(level: str | None, mode: str | None) -> str:
    """Handle pages always run deep; Investigate uses the stored mode, defaulting to Adaptive."""
    if level == "handle_pages":
        return HANDLE_PAGES_MODE
    if mode in FILTER_MODES:
        return str(mode)
    return DEFAULT_FILTER_MODE


def conditions_match(conditions: dict[str, Any], *, labels: dict[str, Any], name: str = "") -> bool:
    """Match an explicit condition set without allowing a vacuous match."""
    if not conditions or conditions.keys() - {"name", "labels", "severity"}:
        return False
    if "labels" in conditions and not isinstance(conditions["labels"], dict):
        return False
    active = {key: value for key, value in conditions.items() if value is not None and value != {}}
    return bool(active) and filter_matches(active, labels=labels, name=name)
