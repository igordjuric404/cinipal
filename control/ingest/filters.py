"""Ordered alert-filter evaluation for ingestion and Slack routing (M05-03)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from common.alert_filters import DEFAULT_CHANNEL_PATTERN, conditions_match, effective_filter_mode, filter_matches

from .store import AlertConnection, AlertFilter

SEVERITY_PRIORITY = {"info": 0, "warning": 1, "critical": 2}


@dataclass(frozen=True)
class AlertFilterDecision:
    filter: AlertFilter | None
    auto_investigate: bool
    investigable: bool
    slack_channel_pattern: str
    matched: bool
    defaulted: bool = False
    level: str | None = None
    matched_ids: tuple[str, ...] = ()
    mode: str | None = None


def evaluate_alert_filters(
    filters: list[AlertFilter],
    connection: AlertConnection,
    *,
    labels: dict[str, Any],
    source_id: str = "",
) -> AlertFilterDecision:
    """Count every match but route on the first one in position order."""
    ordered = sorted(
        filters,
        key=lambda f: (f.position, f.created_at.isoformat() if f.created_at else "", f.id),
    )
    severity = str(labels.get("severity") or "warning").strip().lower()
    severity = {"warn": "warning", "fatal": "critical", "informational": "info"}.get(severity, severity)
    eligible = SEVERITY_PRIORITY.get(severity, 0) >= SEVERITY_PRIORITY[connection.min_severity]
    source = connection.source or connection.kind
    if source == "custom" and connection.kind not in ("generic", "channel"):
        # Rows created before M05-02 have source='custom' even when their kind names the source.
        source = connection.kind
    matched = [
        filt for filt in ordered
        if (
            conditions_match(filt.conditions, labels=labels, name=source_id)
            if filt.conditions is not None
            else filter_matches(filt.match, labels=labels, name=source_id, source=source)
        )
    ]
    if matched:
        first = matched[0]
        level = first.level
        return AlertFilterDecision(
            filter=first,
            auto_investigate=eligible and level != "off",
            investigable=not eligible or level == "off",
            slack_channel_pattern=first.slack_channel_pattern or DEFAULT_CHANNEL_PATTERN,
            matched=True,
            level=level,
            matched_ids=tuple(filt.id for filt in matched),
            mode=effective_filter_mode(level, first.mode) if level != "off" else None,
        )

    defaulted = not any(filt.conditions is None for filt in filters)
    auto = eligible and defaulted and connection.auto_investigate
    return AlertFilterDecision(
        filter=None,
        auto_investigate=auto,
        investigable=not auto,
        slack_channel_pattern=DEFAULT_CHANNEL_PATTERN,
        matched=False,
        defaulted=defaulted,
        level="investigate" if auto else None,
        mode=effective_filter_mode("investigate", None) if auto else None,
    )
