"""Unit tests for M12-12 decision-count answers in chat (REQ-VIS-018)."""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.decision_stats import (  # noqa: E402
    CLARIFYING_WINDOW_QUESTION,
    EMPTY_STORE_NOTE,
    DecisionRecord,
    DecisionStore,
    answer_decision_count_question,
    decision_stats,
    format_decision_stats_answer,
    verify_answer_matches_stats,
)

NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
ORG_A = "00000000-0000-4000-8000-000000000001"
ORG_B = "00000000-0000-4000-8000-000000000002"


def _fixture_store() -> DecisionStore:
    return DecisionStore(
        [
            # Inside last 7 days
            DecisionRecord(ORG_A, "a-1", "closed", NOW - timedelta(days=1), team="payments"),
            DecisionRecord(ORG_A, "a-2", "closed", NOW - timedelta(days=3), team="payments"),
            DecisionRecord(ORG_A, "a-3", "escalated", NOW - timedelta(days=2), team="orders"),
            # Exact 7-day boundary (included)
            DecisionRecord(ORG_A, "a-4", "escalated", NOW - timedelta(days=7), team="payments"),
            # 1 second outside 7-day boundary (excluded)
            DecisionRecord(ORG_A, "a-5", "closed", NOW - timedelta(days=7, seconds=1), team="payments"),
            # Different org (excluded)
            DecisionRecord(ORG_B, "b-1", "closed", NOW - timedelta(hours=2), team="payments"),
        ]
    )


def test_decision_stats_counts_and_window_boundary():
    store = _fixture_store()
    stats = decision_stats(store, ORG_A, "7d", now=NOW)
    assert stats == {
        "window": "last 7 days",
        "closed": 2,
        "escalated": 2,
        "total": 4,
    }

    # Team filter
    pay_stats = decision_stats(store, ORG_A, "last 7 days", team="payments", now=NOW)
    assert pay_stats["closed"] == 2
    assert pay_stats["escalated"] == 1
    assert pay_stats["total"] == 3
    assert pay_stats["team"] == "payments"

    # Empty store returns zeros with a note
    empty_stats = decision_stats(DecisionStore(), ORG_A, "7d", now=NOW)
    assert empty_stats["closed"] == 0
    assert empty_stats["escalated"] == 0
    assert empty_stats["total"] == 0
    assert empty_stats["note"] == EMPTY_STORE_NOTE


def test_answer_matches_tool_output_and_detects_mismatches():
    store = _fixture_store()
    res = answer_decision_count_question(
        "how many pages did we close and escalate in the last 7 days for team payments?",
        store=store,
        org_id=ORG_A,
        now=NOW,
    )
    assert res is not None
    assert res["handled"] is True
    assert res["needs_window"] is False
    expected = decision_stats(store, ORG_A, "7d", team="payments", now=NOW)
    assert res["stats"] == expected
    assert verify_answer_matches_stats(res["answer"], expected) is True

    # Mismatched / hallucinated counts are rejected by the answer-check helper.
    tampered = format_decision_stats_answer({**expected, "closed": expected["closed"] + 5})
    assert verify_answer_matches_stats(tampered, expected) is False


def test_missing_window_returns_clarifying_question_without_guessing():
    store = _fixture_store()
    res = answer_decision_count_question(
        "how many pages did we close and escalate?",
        store=store,
        org_id=ORG_A,
        now=NOW,
    )
    assert res is not None
    assert res["handled"] is True
    assert res["needs_window"] is True
    assert res["answer"] == CLARIFYING_WINDOW_QUESTION
    assert "stats" not in res
