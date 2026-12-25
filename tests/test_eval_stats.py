"""Unit tests for M13-03 Wilson score confidence intervals and run summaries."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.stats import summarize_runs, wilson_interval  # noqa: E402


@pytest.mark.parametrize(
    ("k", "n", "expected_low", "expected_high"),
    [
        (0, 5, 0.000, 0.434),
        (5, 5, 0.566, 1.000),
        (4, 5, 0.376, 0.964),
        (50, 100, 0.404, 0.596),
    ],
)
def test_wilson_interval_reference_values(k: int, n: int, expected_low: float, expected_high: float) -> None:
    low, high = wilson_interval(k, n)
    assert round(low, 3) == expected_low
    assert round(high, 3) == expected_high


def test_summarize_runs_aggregates_per_case_and_overall() -> None:
    records = [
        {"case_id": "a", "passed": True},
        {"case_id": "a", "passed": True},
        {"case_id": "a", "passed": False},
        {"case_id": "b", "passed": True},
        {"case_id": "b", "passed": True},
        {"case_id": "b", "passed": True},
    ]
    summary = summarize_runs(records, case_count=2, runs_per_case=3)
    assert summary["case_count"] == 2
    assert summary["runs_per_case"] == 3
    assert summary["total_runs"] == 6
    assert summary["passed_runs"] == 5
    assert summary["per_case"]["a"]["passed"] == 2
    assert summary["per_case"]["b"]["passed"] == 3
