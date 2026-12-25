"""Alert-to-root-cause latency helpers for the M13-04 eval change gate (REQ-KNW-152)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Iterable


def _parse_ts(value: str | float | int) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text).timestamp()


def alert_to_root_cause_seconds(
    incident_started_at: str | float | int,
    agent_finished_event: dict[str, Any],
) -> float:
    """Compute seconds from stand-in incident start time to `agent_finished` event timestamp."""
    start_ts = _parse_ts(incident_started_at)
    end_raw = agent_finished_event.get("ts") or agent_finished_event.get("timestamp")
    if end_raw is None:
        raise ValueError("agent_finished event is missing 'ts'/'timestamp'")
    end_ts = _parse_ts(end_raw)
    return max(0.0, round(end_ts - start_ts, 3))


def percentile(values: Iterable[float], pct: float) -> float:
    """Nearest-rank percentile in [0, 100]."""
    ordered = sorted(float(v) for v in values)
    if not ordered:
        return 0.0
    if pct <= 0:
        return ordered[0]
    if pct >= 100:
        return ordered[-1]
    idx = max(0, math.ceil((pct / 100.0) * len(ordered)) - 1)
    return ordered[idx]


def summarize_latencies(samples_s: Iterable[float]) -> dict[str, float]:
    vals = [float(s) for s in samples_s]
    return {
        "count": float(len(vals)),
        "p50_latency_s": percentile(vals, 50.0),
        "p90_latency_s": percentile(vals, 90.0),
    }
