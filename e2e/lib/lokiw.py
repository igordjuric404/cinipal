"""Loki: write one test line, and search lines in a time window.

`push` writes through the Loki push API with the stream labels
{service_name, level}. If that fails, it sends the line as an OTLP log record
(resource attribute service.name), the same way the demo app logs.
"""
import time

import httpx

from .config import env
from .loki import _query_range_url, logql_string

_SEVERITY = {"DEBUG": 5, "INFO": 9, "WARN": 13, "WARNING": 13, "ERROR": 17}


def _loki_base() -> str:
    url = (env("LOKI_URL") or "http://lgtm:3100").rstrip("/")
    return url.split("/loki/api/v1")[0]


def _otlp_base() -> str:
    return (env("OTLP_HTTP_URL") or "http://lgtm:4318").rstrip("/")


def push(service_name: str, line: str, level: str = "WARN") -> None:
    ns = time.time_ns()
    body = {"streams": [{"stream": {"service_name": service_name, "level": level},
                         "values": [[str(ns), line]]}]}
    why = ""
    try:
        resp = httpx.post(_loki_base() + "/loki/api/v1/push", json=body, timeout=10)
        if resp.status_code < 300:
            return
        why = f"HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as e:  # noqa: BLE001 - fall back to OTLP
        why = f"{type(e).__name__}: {e}"[:200]
    otlp = {"resourceLogs": [{
        "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": service_name}}]},
        "scopeLogs": [{"scope": {"name": "nucipal-e2e"}, "logRecords": [{
            "timeUnixNano": str(ns), "observedTimeUnixNano": str(ns),
            "severityText": level, "severityNumber": _SEVERITY.get(level.upper(), 9),
            "body": {"stringValue": line},
        }]}],
    }]}
    resp = httpx.post(_otlp_base() + "/v1/logs", json=otlp, timeout=10)
    if resp.status_code >= 300:
        raise RuntimeError(f"Loki push failed ({why}) and OTLP push failed (HTTP {resp.status_code})")


def search(substr: str, start: float, end: float, service_name: str | None = None) -> list[tuple[float, str]]:
    """Lines that hold `substr` exactly, oldest first, as (epoch seconds, line)."""
    if service_name is None:
        selector = '{service_name=~".+"}'
    else:
        selector = '{service_name="' + service_name.replace("\\", "\\\\").replace('"', '\\"') + '"}'
    params = {
        "query": f"{selector} |= {logql_string(substr)}",
        "start": str(int(start * 1e9)),
        "end": str(int(end * 1e9)),
        "limit": "100",
        "direction": "forward",
    }
    resp = httpx.get(_query_range_url(_loki_base()), params=params, timeout=20)
    resp.raise_for_status()
    hits = []
    for stream in resp.json().get("data", {}).get("result", []):
        for ts, line in stream.get("values", []):
            if substr in line:
                hits.append((int(ts) / 1e9, line))
    return sorted(hits)
