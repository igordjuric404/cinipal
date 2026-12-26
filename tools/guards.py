"""Fail-closed guards for requests and responses at the telemetry boundary."""

from __future__ import annotations

import json
import os
import re
import subprocess
from itertools import product
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from tools.formatters import parse_since_seconds

MAX_TIMEOUT_S = 20.0
_PREFIXES = {"loki": ("/loki/api/v1/",), "prometheus": ("/api/v1/", "/prometheus/api/v1/")}
_ENDPOINTS = {"query", "query_range", "labels"}
_LABEL_VALUES = re.compile(r"label/[A-Za-z_][A-Za-z_0-9]*/values")
_LITERALS = re.compile(r"[A-Za-z0-9_:-]+(?:\|[A-Za-z0-9_:-]+)*")
_DURATION_PART = re.compile(r"(\d+)(ms|[ywdhms])")
_UNITS = {"ms": .001, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "y": 31536000}
_PARSER = Path(__file__).with_name("query_parser.cjs")


class GuardRefusal(ValueError):
    """A stable refusal reason, without untrusted inputs."""


def configured_range() -> int:
    value = parse_since_seconds(os.environ.get("TOOLS_MAX_RANGE", "24h"))
    if value < 1:
        raise ValueError("TOOLS_MAX_RANGE must be positive")
    return value


def configured_indices() -> int:
    value = int(os.environ.get("TOOLS_MAX_INDICES", "5"))
    if value < 1:
        raise ValueError("TOOLS_MAX_INDICES must be positive")
    return value


def require_read_endpoint(kind: str, method: str, url: str, *, operation: str | None = None) -> None:
    try:
        target = urlsplit(url)
    except ValueError:
        raise GuardRefusal("read_only") from None
    if (
        method != "GET" or target.scheme not in {"http", "https"} or not target.hostname
        or target.username is not None or any(c in url for c in "?#\\")
        or any(c.isspace() or ord(c) < 32 for c in url)
    ):
        raise GuardRefusal("read_only")
    for prefix in _PREFIXES[kind]:
        if target.path.startswith(prefix):
            path = target.path[len(prefix):]
            allowed = path in _ENDPOINTS or (kind == "prometheus" and path == "series") or _LABEL_VALUES.fullmatch(path)
            if allowed and (operation is None or path == operation):
                return
    raise GuardRefusal("read_only")


def require_range(seconds: float, max_range_s: int) -> None:
    if seconds > max_range_s:
        raise GuardRefusal("range_exceeded")


def _duration(value: str) -> float:
    value = value.strip().lstrip("+-").strip()
    parts = _DURATION_PART.findall(value)
    if parts and "".join(n + unit for n, unit in parts) == value:
        return sum(int(n) * _UNITS[unit] for n, unit in parts)
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        return float(value)
    raise GuardRefusal("invalid_query")


def _literal(raw: str) -> str:
    if raw.startswith(("\"", "`", "'")):
        if raw.startswith("`"):
            return raw[1:-1]
        # JSON strings are a safe subset of Prometheus/Loki string literals.
        return json.loads(raw)
    return raw


def _selections(selectors: list, max_indices: int) -> None:
    selected: set[tuple] = set()
    for selector in selectors:
        bounds: dict[str, set[str]] = {}
        for raw_label, op, raw_value in selector:
            if op not in {"=", "=~"}:
                continue
            label = _literal(raw_label)
            if not raw_value.startswith(("\"", "`", "'")):
                raise GuardRefusal("invalid_query")
            value = _literal(raw_value)
            if op == "=" and value:
                choices = {value}
            elif op == "=~" and _LITERALS.fullmatch(value):
                choices = set(value.split("|"))
            else:
                continue
            bounds[label] = bounds[label] & choices if label in bounds else choices
        if not bounds:
            raise GuardRefusal("unbounded_selector")
        dimensions = sorted(bounds)
        if any(not bounds[label] for label in dimensions):
            continue
        for names in product(*(bounds[label] for label in dimensions)):
            selected.add(tuple(zip(dimensions, names)))
            if len(selected) > max_indices:
                raise GuardRefusal("index_cap_exceeded")


def require_query(kind: str, query: str, *, range_s: int, max_range_s: int, max_indices: int) -> None:
    require_range(range_s, max_range_s)
    try:
        parsed = subprocess.run(
            ["node", str(_PARSER)], input=json.dumps({"kind": kind, "query": query}),
            text=True, capture_output=True, check=True, timeout=2,
        )
        shape = json.loads(parsed.stdout)
        _selections(shape["selectors"], max_indices)
        require_range(range_s + sum(_duration(value) for value in shape["durations"]), max_range_s)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        raise GuardRefusal("invalid_query") from None


def redact_for_forwarding(text: str, redactor: Callable[[str], str]) -> str:
    try:
        if not isinstance(text, str):
            raise TypeError("expected text")
        text.encode("utf-8")
        redacted = redactor(text)
        if not isinstance(redacted, str):
            raise TypeError("redactor did not return text")
        redacted.encode("utf-8")
        return redacted
    except Exception:
        raise GuardRefusal("redaction_unavailable") from None
