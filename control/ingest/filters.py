"""Ordered alert-filter evaluation for ingestion and Slack routing (M05-03)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from common.alert_filters import DEFAULT_CHANNEL_PATTERN, filter_matches

from .store import AlertConnection, AlertFilter


@dataclass(frozen=True)
class AlertFilterDecision:
    filter: AlertFilter | None
    auto_investigate: bool
    investigable: bool
    slack_channel_pattern: str
    matched: bool
    defaulted: bool = False


def evaluate_alert_filters(
    filters: list[AlertFilter],
    connection: AlertConnection,
    *,
    labels: dict[str, Any],
    source_id: str = "",
) -> AlertFilterDecision:
    """Apply the first matching filter in position order.

    With no configured filters, the connection's M05-02 `auto_investigate` boolean remains
    the backward-compatible default (true for the demo connection). Once any filter exists,
    an alert matching none of them is manual-only (`investigable`). A matching filter with
    `auto_investigate = false` is manual-only too.
    """
    if not filters:
        auto = bool(connection.auto_investigate)
        return AlertFilterDecision(
            filter=None,
            auto_investigate=auto,
            investigable=not auto,
            slack_channel_pattern=DEFAULT_CHANNEL_PATTERN,
            matched=False,
            defaulted=True,
        )

    ordered = sorted(
        filters,
        key=lambda f: (f.position, f.created_at.isoformat() if f.created_at else "", f.id),
    )
    source = connection.source or connection.kind
    if source == "custom" and connection.kind not in ("generic", "channel"):
        # Rows created before M05-02 have source='custom' even when their kind names the source.
        source = connection.kind
    for filt in ordered:
        if filter_matches(
            filt.match,
            labels=labels,
            name=source_id,
            source=source,
        ):
            auto = bool(filt.auto_investigate)
            return AlertFilterDecision(
                filter=filt,
                auto_investigate=auto,
                investigable=not auto,
                slack_channel_pattern=filt.slack_channel_pattern or DEFAULT_CHANNEL_PATTERN,
                matched=True,
            )

    return AlertFilterDecision(
        filter=None,
        auto_investigate=False,
        investigable=True,
        slack_channel_pattern=DEFAULT_CHANNEL_PATTERN,
        matched=False,
    )
