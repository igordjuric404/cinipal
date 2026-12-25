"""Repeated-run pass-rate statistics and 95% Wilson score confidence intervals (M13-03)."""

from __future__ import annotations

import math
from typing import Any

# Standard normal 97.5th percentile for a two-sided 95% confidence interval.
Z_95 = 1.959963984540054


def wilson_interval(k: int, n: int, *, z: float = Z_95) -> tuple[float, float]:
    """Compute the two-sided Wilson score interval (low, high) for `k` successes in `n` trials."""
    if n <= 0:
        return (0.0, 0.0)
    if k < 0 or k > n:
        raise ValueError(f"Invalid counts k={k}, n={n}")

    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    low = max(0.0, center - half)
    high = min(1.0, center + half)
    return (round(low, 6), round(high, 6))


def summarize_runs(
    records: list[dict[str, Any]],
    *,
    case_count: int,
    runs_per_case: int,
) -> dict[str, Any]:
    """Aggregate per-case and overall pass rates with 95% Wilson intervals."""
    by_case: dict[str, list[bool]] = {}
    for rec in records:
        by_case.setdefault(str(rec["case_id"]), []).append(bool(rec["passed"]))

    per_case: dict[str, dict[str, Any]] = {}
    total_k = 0
    total_n = 0
    for cid, outcomes in sorted(by_case.items()):
        k = sum(1 for o in outcomes if o)
        n = len(outcomes)
        low, high = wilson_interval(k, n)
        per_case[cid] = {
            "passed": k,
            "total": n,
            "pass_rate": round(k / n, 6) if n else 0.0,
            "ci95_low": low,
            "ci95_high": high,
        }
        total_k += k
        total_n += n

    ov_low, ov_high = wilson_interval(total_k, total_n)
    return {
        "case_count": case_count,
        "runs_per_case": runs_per_case,
        "total_runs": total_n,
        "passed_runs": total_k,
        "accuracy": round(total_k / total_n, 6) if total_n else 0.0,
        "ci95_low": ov_low,
        "ci95_high": ov_high,
        "per_case": per_case,
    }
