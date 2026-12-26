"""Depth-mode dispatch and metering for alert filters (M08-04)."""

from __future__ import annotations

from typing import Any

from common.alert_filters import (
    DEFAULT_FILTER_MODE,
    FILTER_MODES,
    HANDLE_PAGES_MODE,
    effective_filter_mode,
)

TURN_ASSETS: dict[str, tuple[str, str]] = {
    "triage": ("agent/prompt-triage.md", "agent/schema-triage.json"),
    "investigate": ("agent/prompt-investigate.md", "agent/schema-investigate.json"),
}


def resolve_mode(level: str | None, mode: str | None) -> str:
    """The mode an alert actually runs, after Handle pages forces Always deep."""
    return effective_filter_mode(level, mode)


def starts_with_triage(mode: str) -> bool:
    """Adaptive and Triage start with the triage turn; Always deep skips it."""
    return resolve_mode(None, mode) != HANDLE_PAGES_MODE


def dispatch_for_mode(mode: str, *, escalated: bool = False) -> dict[str, str]:
    """Pick the agent turn, prompt and schema for one depth mode."""
    resolved = mode if mode in FILTER_MODES else DEFAULT_FILTER_MODE
    turn = "investigate" if resolved == HANDLE_PAGES_MODE or escalated else "triage"
    prompt, schema = TURN_ASSETS[turn]
    return {"mode": resolved, "turn": turn, "prompt": prompt, "schema": schema}


def metered_as_for(mode: str, *, escalated: bool = False) -> str:
    """Adaptive and Triage meter as triage until they escalate to a deep investigation."""
    resolved = mode if mode in FILTER_MODES else DEFAULT_FILTER_MODE
    if resolved == HANDLE_PAGES_MODE or escalated:
        return "investigation"
    return "triage"


def triage_should_escalate(result: dict[str, Any] | None) -> bool:
    """True when a triage result asks to continue into a deep investigation.

    M08-05 adds `outcome`. Until that field exists, Adaptive waits for Continue Investigation
    unless the result already names `deeper` or sets `escalate`.
    """
    if not isinstance(result, dict):
        return False
    outcome = str(result.get("outcome") or "").strip().lower()
    if outcome:
        return outcome == "deeper"
    return result.get("escalate") is True
