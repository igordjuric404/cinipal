"""Shared normalization helpers for alert sources added in M05-05."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .alerts import NormalizedAlert


def parse_time_value(value: Any) -> datetime | None:
    """Parse an ISO-8601 string, EventBridge timestamp, epoch number, or datetime as UTC."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, bool) or value is None:
        return None
    elif isinstance(value, (int, float)):
        seconds = float(value) / 1000.0 if float(value) > 10_000_000_000 else float(value)
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    elif isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith(("Z", "z")):
            raw = raw[:-1] + "+00:00"
        # EventBridge commonly emits `...+0000`, which fromisoformat accepts on py3.12,
        # but normalize it anyway for compatibility with the CloudWatch fixtures.
        if len(raw) >= 5 and raw[-5] in "+-" and raw[-3] != ":":
            raw = f"{raw[:-2]}:{raw[-2:]}"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return None
    else:
        return None
    if dt.year <= 1:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def json_safe(value: Any) -> Any:
    """Convert boto3-style values (notably datetimes) into JSON-compatible values."""
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    try:
        json.dumps(value)
    except (TypeError, ValueError):
        return str(value)
    return value


def alert_store_kwargs(alert: NormalizedAlert) -> dict[str, Any]:
    """Return the common AlertStore.record_alert keyword arguments for one normalized alert."""
    return {
        "source_id": alert.source_id,
        "fingerprint": alert.fingerprint,
        "action": alert.action,
        "alert_time": alert.alert_time,
        "labels": dict(alert.labels),
        "annotations": dict(alert.annotations),
        "raw": dict(alert.raw),
    }
