"""Output formatters matching agent/bin/cinipal-logs and agent/bin/cinipal-metrics."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from typing import Any, Mapping

_SINCE_RE = re.compile(r"^([0-9]{1,4})([smhd])$")
_UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_since_seconds(since: str) -> int:
    """Parse a duration like '30m', '2h', '1d' into seconds."""
    match = _SINCE_RE.fullmatch(str(since or "").strip())
    if not match:
        raise ValueError("since must look like 30m, 2h or 1d")
    return int(match.group(1)) * _UNIT_SECONDS[match.group(2)]


def format_loki_response(payload: Mapping[str, Any]) -> tuple[str, int]:
    """Format a Loki query_range JSON payload identically to agent/bin/cinipal-logs.

    Returns ``(text, row_count)``.
    """
    if payload.get("status") != "success":
        return f"error: {payload.get('error') or 'unknown'}", 0
    entries: list[tuple[str, str, str]] = []
    data = payload.get("data") or {}
    for stream in data.get("result") or []:
        labels = stream.get("stream") or {}
        svc = labels.get("service_name") or labels.get("job") or "-"
        for pair in stream.get("values") or []:
            if len(pair) < 2:
                continue
            entries.append((str(pair[0]), str(svc), str(pair[1])))
    entries.sort(key=lambda item: item[0])
    if not entries:
        return "no log lines found", 0
    lines: list[str] = []
    for ns, svc, line in entries:
        sec = int(ns[:10]) if len(ns) >= 10 else 0
        ms = ns[10:13].ljust(3, "0") if len(ns) > 10 else "000"
        ts = datetime.fromtimestamp(sec, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        clean_line = line.replace("\n", " ")
        lines.append(f"{ts}.{ms}Z {svc} {clean_line}")
    return "\n".join(lines), len(lines)


def format_prom_response(payload: Mapping[str, Any]) -> tuple[str, int]:
    """Format a Prometheus query_range JSON payload identically to agent/bin/cinipal-metrics.

    Returns ``(text, row_count)``.
    """
    if payload.get("status") != "success":
        return f"error: {payload.get('error') or 'unknown'}", 0
    results = (payload.get("data") or {}).get("result") or []
    if not results:
        return "no data", 0
    lines: list[str] = []
    row_count = 0
    for series in results:
        metric = series.get("metric") or {}
        labels = " ".join(f"{k}={json.dumps(v)}" for k, v in metric.items())
        lines.append(f"series {{{labels}}}")
        for pair in series.get("values") or []:
            if len(pair) < 2:
                continue
            ts = datetime.fromtimestamp(math.floor(float(pair[0])), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(f"  {ts} {pair[1]}")
            row_count += 1
    return "\n".join(lines), row_count
