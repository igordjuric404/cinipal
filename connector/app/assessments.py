"""Post-incident self-assessment persistence and query helpers (M13-05, REQ-KNW-135)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_ASSESSMENTS_PATH = "/data/assessments.jsonl"


def _parse_iso(ts: str) -> datetime | None:
    text = (ts or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def append_assessment(
    channel: str,
    assessment: dict[str, Any],
    *,
    session_id: str | None = None,
    incident_id: str | None = None,
    path: str | Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Append one self-assessment JSON line to `/data/assessments.jsonl`."""
    target = Path(path or os.environ.get("ASSESSMENTS_PATH", DEFAULT_ASSESSMENTS_PATH))
    target.parent.mkdir(parents=True, exist_ok=True)
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    record: dict[str, Any] = {
        "id": f"assess-{channel}-{int((now or datetime.now(timezone.utc)).timestamp())}",
        "ts": ts,
        "channel": channel,
        "incident_id": incident_id or channel,
        "session_id": session_id,
        "root_cause_right": assessment.get("root_cause_right", "unknown"),
        "root_cause_reason": assessment.get("root_cause_reason", ""),
        "missing_data": list(assessment.get("missing_data") or []),
        "faster_path": list(assessment.get("faster_path") or []),
        "confidence": float(assessment.get("confidence", 0.0)),
    }
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return record


def list_assessments(
    *,
    since: str | None = None,
    path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Read self-assessments from JSONL, optionally filtered to `ts >= since`."""
    target = Path(path or os.environ.get("ASSESSMENTS_PATH", DEFAULT_ASSESSMENTS_PATH))
    if not target.is_file():
        return []
    cutoff = _parse_iso(since) if since else None
    rows: list[dict[str, Any]] = []
    for raw in target.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(item, dict):
            continue
        if cutoff is not None:
            row_dt = _parse_iso(str(item.get("ts", "")))
            if row_dt is None or row_dt < cutoff:
                continue
        rows.append(item)
    return rows
