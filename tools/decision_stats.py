"""Read-only decision_stats tool and deterministic chat routing (M12-12, REQ-VIS-018).

Answers chat questions about how many pages/alerts were closed and escalated over a
stated time window (and optional team) directly from the decision store, with zero
model-generated counts. When no time window is stated, asks a clarifying question
rather than guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

VALID_OUTCOMES: frozenset[str] = frozenset({"closed", "escalated"})
CLARIFYING_WINDOW_QUESTION = (
    "Which time window should I count closed and escalated decisions over "
    "(for example, last 7 days or last 24 hours)?"
)
EMPTY_STORE_NOTE = "No triage decisions are recorded in the decision store yet (M08)."

_DECISION_Q_RE = re.compile(
    r"\b(?:how many|count|number of|total)\b.*\b(?:close[ds]?|escalat(?:e[ds]?|ion[s]?))\b"
    r"|\b(?:close[ds]?|escalat(?:e[ds]?|ion[s]?))\b.*\b(?:how many|count|stats?)\b",
    re.IGNORECASE,
)

_WINDOW_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:last|past)\s+(\d+)\s*(days?|d)\b", re.IGNORECASE), "d"),
    (re.compile(r"\b(?:last|past)\s+(\d+)\s*(hours?|hrs?|h)\b", re.IGNORECASE), "h"),
    (re.compile(r"\b(?:last|past)\s+(\d+)\s*(weeks?|wks?|w)\b", re.IGNORECASE), "w"),
    (re.compile(r"\b(\d+)\s*(days?|d)\b", re.IGNORECASE), "d"),
    (re.compile(r"\b(\d+)\s*(hours?|hrs?|h)\b", re.IGNORECASE), "h"),
    (re.compile(r"\b(\d+)\s*(weeks?|wks?|w)\b", re.IGNORECASE), "w"),
)

_NAMED_WINDOWS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:last|past)\s+week\b", re.IGNORECASE), "7d"),
    (re.compile(r"\b(?:last|past)\s+day\b|\byesterday\b|\btoday\b", re.IGNORECASE), "24h"),
    (re.compile(r"\b(?:last|past)\s+month\b", re.IGNORECASE), "30d"),
)

_TEAM_RE = re.compile(
    r"\b(?:for|on|in)\s+team\s+([a-zA-Z0-9_-]+)\b|\bteam[:\s]+([a-zA-Z0-9_-]+)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DecisionRecord:
    org_id: str
    alert_id: str
    outcome: str
    decided_at: datetime
    team: str | None = None

    def __post_init__(self) -> None:
        if self.outcome not in VALID_OUTCOMES:
            raise ValueError(f"outcome must be one of {sorted(VALID_OUTCOMES)}, got {self.outcome!r}")
        if self.decided_at.tzinfo is None:
            raise ValueError("decided_at must be timezone-aware UTC")


class DecisionStore:
    """In-memory decision store (interim until M08-09 persists decisions to Postgres)."""

    def __init__(self, records: list[DecisionRecord] | None = None) -> None:
        self._records: list[DecisionRecord] = list(records or [])

    def add(self, record: DecisionRecord) -> None:
        self._records.append(record)

    def list_for_org(self, org_id: str) -> list[DecisionRecord]:
        return [r for r in self._records if r.org_id == org_id]


def parse_window(window: str, *, now: datetime | None = None) -> tuple[datetime, datetime, str]:
    """Parse a window string like '7d', '24h', 'last 7 days' into (start, end, canonical_label)."""
    raw = (window or "").strip()
    if not raw:
        raise ValueError("time window is required")
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

    for pat, canonical in _NAMED_WINDOWS:
        if pat.search(raw):
            raw = canonical
            break

    for pat, unit in _WINDOW_PATTERNS:
        m = pat.search(raw)
        if m:
            amount = int(m.group(1))
            if amount <= 0:
                raise ValueError(f"window duration must be positive: {window!r}")
            if unit == "d":
                delta = timedelta(days=amount)
                label = f"last {amount} day" if amount == 1 else f"last {amount} days"
            elif unit == "h":
                delta = timedelta(hours=amount)
                label = f"last {amount} hour" if amount == 1 else f"last {amount} hours"
            else:
                delta = timedelta(weeks=amount)
                label = f"last {amount} week" if amount == 1 else f"last {amount} weeks"
            return end - delta, end, label

    raise ValueError(f"unrecognized time window: {window!r}")


def decision_stats(
    store: DecisionStore | None,
    org_id: str,
    window: str,
    *,
    team: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read tool returning counts by outcome for the given org, window, and optional team."""
    start, end, label = parse_window(window, now=now)
    records = store.list_for_org(org_id) if store is not None else []
    closed = 0
    escalated = 0
    team_norm = team.strip().lower() if team else None
    for rec in records:
        if team_norm is not None and (rec.team or "").strip().lower() != team_norm:
            continue
        ts = rec.decided_at.astimezone(timezone.utc)
        if start <= ts <= end:
            if rec.outcome == "closed":
                closed += 1
            elif rec.outcome == "escalated":
                escalated += 1
    out: dict[str, Any] = {
        "window": label,
        "closed": closed,
        "escalated": escalated,
        "total": closed + escalated,
    }
    if team:
        out["team"] = team
    if not records:
        out["note"] = EMPTY_STORE_NOTE
    return out


def is_decision_count_question(question: str) -> bool:
    return bool(_DECISION_Q_RE.search(question or ""))


def extract_window(question: str) -> str | None:
    text = question or ""
    for pat, canonical in _NAMED_WINDOWS:
        if pat.search(text):
            return canonical
    for pat, unit in _WINDOW_PATTERNS:
        m = pat.search(text)
        if m:
            return f"{m.group(1)}{unit}"
    return None


def extract_team(question: str) -> str | None:
    m = _TEAM_RE.search(question or "")
    if not m:
        return None
    return (m.group(1) or m.group(2) or "").strip() or None


def format_decision_stats_answer(stats: dict[str, Any]) -> str:
    """Format a deterministic chat answer directly from decision_stats tool output."""
    scope = f" for team {stats['team']}" if stats.get("team") else ""
    base = (
        f"In the {stats['window']}{scope}: "
        f"{stats['closed']} closed, {stats['escalated']} escalated "
        f"({stats['total']} total)."
    )
    if stats.get("note"):
        return f"{base} {stats['note']}"
    return base


def verify_answer_matches_stats(answer: str, stats: dict[str, Any]) -> bool:
    """Verify every outcome count stated in the answer equals the decision_stats tool output."""
    m_closed = re.search(r"(\d+)\s+closed\b", answer, re.IGNORECASE)
    m_esc = re.search(r"(\d+)\s+escalated\b", answer, re.IGNORECASE)
    m_total = re.search(r"(\d+)\s+total\b", answer, re.IGNORECASE)
    if not m_closed or not m_esc:
        return False
    if int(m_closed.group(1)) != int(stats["closed"]):
        return False
    if int(m_esc.group(1)) != int(stats["escalated"]):
        return False
    if m_total is not None and int(m_total.group(1)) != int(stats["total"]):
        return False
    return True


def answer_decision_count_question(
    question: str,
    *,
    store: DecisionStore | None,
    org_id: str,
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """Route a chat decision-count question to decision_stats or ask for the missing window."""
    if not is_decision_count_question(question):
        return None
    window = extract_window(question)
    if not window:
        return {
            "handled": True,
            "needs_window": True,
            "answer": CLARIFYING_WINDOW_QUESTION,
        }
    team = extract_team(question)
    stats = decision_stats(store, org_id, window, team=team, now=now)
    answer = format_decision_stats_answer(stats)
    assert verify_answer_matches_stats(answer, stats)
    return {
        "handled": True,
        "needs_window": False,
        "stats": stats,
        "answer": answer,
    }
