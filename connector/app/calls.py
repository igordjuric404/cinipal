"""Per-call timeout and retry policies for model turns and tool calls (M01-03, REQ-ENG-129).

Named policies:
- ``model_turn``: agent turn execution. Default 300 s timeout, up to 2 retries with
  ``(10, 30)`` s backoff on rate-limit/overload errors, and at most 1 retry on timeout
  (D25 / M01-03 default).
- ``tool_read``: read-only tool calls (Loki, Prometheus, MCP reads). Default 20 s timeout,
  1 retry with backoff on HTTP 429, 5xx, timeout, and connection errors.
- ``tool_write``: state-changing tool calls. Never retried automatically (``max_retries=0``).

Config keys (environment variables):
- ``CALL_TIMEOUT_MODEL_S`` (fallback ``AGENT_TURN_TIMEOUT``, default ``300``)
- ``CALL_TIMEOUT_TOOL_S`` (default ``20``)
- ``CALL_RETRIES_TOOL`` (default ``1``)
"""

from __future__ import annotations

import os
import re
import socket
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Callable

from .messages import redact

DEFAULT_MODEL_TIMEOUT_S = 300
DEFAULT_MODEL_MAX_RETRIES = 2
DEFAULT_MODEL_BACKOFF_S: tuple[float, ...] = (10, 30)
DEFAULT_MODEL_MAX_TIMEOUT_RETRIES = 1

DEFAULT_TOOL_TIMEOUT_S = 20
DEFAULT_TOOL_RETRIES = 1

POLICY_NAMES: tuple[str, ...] = ("model_turn", "tool_read", "tool_write")

_RATE_LIMIT_RE = re.compile(
    r"\b429\b|rate.?limit|too many requests|usage limit",
    re.IGNORECASE,
)
_OVERLOADED_RE = re.compile(
    r"\b529\b|overloaded",
    re.IGNORECASE,
)
_TIMEOUT_RE = re.compile(
    r"timed?\s*out|timeout|took longer than \d+(?:\.\d+)? seconds",
    re.IGNORECASE,
)
_SERVER_ERROR_RE = re.compile(
    r"\b5\d\d\b|internal server error|bad gateway|service unavailable|gateway timeout",
    re.IGNORECASE,
)
_CONNECTION_ERROR_RE = re.compile(
    r"connection\s*(refused|reset|error|closed|aborted)|could not resolve|failed to connect|name or service not known",
    re.IGNORECASE,
)

MAX_ERROR_CHARS = 300


def _parse_positive_float(
    env: Mapping[str, str],
    key: str,
) -> float | None:
    raw = (env.get(key) or "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
    except ValueError:
        return None
    return val if val > 0 else None


def _parse_non_negative_int(
    env: Mapping[str, str],
    key: str,
    *,
    default: int,
) -> int:
    raw = (env.get(key) or "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    return val if val >= 0 else default


def _normalize_timeout(val: float) -> int | float:
    return int(val) if float(val).is_integer() else float(val)


@dataclass(frozen=True)
class CallPolicy:
    """Timeout and retry policy for a single model or tool call."""

    timeout_s: int | float
    max_retries: int
    backoff_s: tuple[int | float, ...]
    retry_on: tuple[str, ...]
    call_kind: str = ""
    max_timeout_retries: int | None = None

    def __post_init__(self) -> None:
        if self.timeout_s <= 0:
            raise ValueError(f"timeout_s must be positive, got {self.timeout_s!r}")
        if self.max_retries < 0:
            raise ValueError(f"max_retries must be non-negative, got {self.max_retries!r}")
        if self.call_kind == "tool_write" and (self.max_retries != 0 or self.retry_on):
            raise ValueError("tool_write policy must never retry automatically (max_retries=0)")

    @property
    def max_attempts(self) -> int:
        return self.max_retries + 1

    def delay_for_retry(self, retry_index: int) -> float:
        """Return backoff delay in seconds for 0-based ``retry_index`` (0 = before attempt 2)."""
        if retry_index < 0 or not self.backoff_s:
            return 0.0
        if retry_index < len(self.backoff_s):
            return float(self.backoff_s[retry_index])
        return float(self.backoff_s[-1])

    def should_retry(
        self,
        error_kind: str,
        *,
        retry_index: int,
        timeout_retries_used: int = 0,
    ) -> bool:
        """Return True if a failed attempt should be retried under this policy."""
        if self.call_kind == "tool_write" or self.max_retries <= 0:
            return False
        if retry_index >= self.max_retries:
            return False
        if error_kind not in self.retry_on:
            return False
        if (
            error_kind == "timeout"
            and self.max_timeout_retries is not None
            and timeout_retries_used >= self.max_timeout_retries
        ):
            return False
        return True


def classify_error(
    error_text: str = "",
    *,
    timed_out: bool = False,
    http_status: int | None = None,
    exc: BaseException | None = None,
) -> str:
    """Classify an error into a retry category used by ``CallPolicy.retry_on``."""
    if timed_out or isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    if http_status == 429:
        return "rate_limit"
    if http_status == 529:
        return "overloaded"
    if http_status is not None and 500 <= http_status <= 599:
        return "server_error"
    if isinstance(exc, (ConnectionError, socket.gaierror)):
        return "connection_error"

    text = error_text or (str(exc) if exc is not None else "")
    if text:
        if _TIMEOUT_RE.search(text):
            return "timeout"
        if _RATE_LIMIT_RE.search(text):
            return "rate_limit"
        if _OVERLOADED_RE.search(text):
            return "overloaded"
        if _SERVER_ERROR_RE.search(text):
            return "server_error"
        if _CONNECTION_ERROR_RE.search(text):
            return "connection_error"
    if isinstance(exc, OSError):
        return "connection_error"
    return "other"


def _tool_backoff_tuple(max_retries: int) -> tuple[int, ...]:
    if max_retries <= 0:
        return ()
    return tuple(min(30, 1 << i) for i in range(max_retries))


def get_policy(
    call_kind: str,
    *,
    env: Mapping[str, str] | None = None,
    timeout_s: int | float | None = None,
) -> CallPolicy:
    """Resolve one of the named call policies (``model_turn``, ``tool_read``, ``tool_write``)."""
    source = os.environ if env is None else env

    if call_kind == "model_turn":
        resolved_timeout = (
            timeout_s
            if timeout_s is not None
            else (
                _parse_positive_float(source, "CALL_TIMEOUT_MODEL_S")
                or _parse_positive_float(source, "AGENT_TURN_TIMEOUT")
                or DEFAULT_MODEL_TIMEOUT_S
            )
        )
        return CallPolicy(
            timeout_s=_normalize_timeout(resolved_timeout),
            max_retries=DEFAULT_MODEL_MAX_RETRIES,
            backoff_s=DEFAULT_MODEL_BACKOFF_S,
            retry_on=("rate_limit", "overloaded", "timeout"),
            call_kind="model_turn",
            max_timeout_retries=DEFAULT_MODEL_MAX_TIMEOUT_RETRIES,
        )

    if call_kind == "tool_read":
        resolved_timeout = (
            timeout_s
            if timeout_s is not None
            else (_parse_positive_float(source, "CALL_TIMEOUT_TOOL_S") or DEFAULT_TOOL_TIMEOUT_S)
        )
        max_retries = _parse_non_negative_int(source, "CALL_RETRIES_TOOL", default=DEFAULT_TOOL_RETRIES)
        return CallPolicy(
            timeout_s=_normalize_timeout(resolved_timeout),
            max_retries=max_retries,
            backoff_s=_tool_backoff_tuple(max_retries),
            retry_on=("rate_limit", "overloaded", "server_error", "timeout", "connection_error"),
            call_kind="tool_read",
        )

    if call_kind == "tool_write":
        resolved_timeout = (
            timeout_s
            if timeout_s is not None
            else (_parse_positive_float(source, "CALL_TIMEOUT_TOOL_S") or DEFAULT_TOOL_TIMEOUT_S)
        )
        return CallPolicy(
            timeout_s=_normalize_timeout(resolved_timeout),
            max_retries=0,
            backoff_s=(),
            retry_on=(),
            call_kind="tool_write",
        )

    raise ValueError(f"unknown call policy: {call_kind!r}")


def named_policies(*, env: Mapping[str, str] | None = None) -> dict[str, CallPolicy]:
    """Return all named call policies resolved against ``env``."""
    return {name: get_policy(name, env=env) for name in POLICY_NAMES}


def _default_is_ok(result: Any) -> bool:
    if isinstance(result, dict) and "ok" in result:
        return bool(result.get("ok"))
    return True


def _default_extract_error(result: Any) -> tuple[str, str]:
    if isinstance(result, dict):
        raw_error = str(result.get("error") or "")
        timed_out = bool(result.get("timed_out"))
        raw_status = result.get("http_status")
        http_status = int(raw_status) if isinstance(raw_status, int) else None
        return classify_error(raw_error, timed_out=timed_out, http_status=http_status), raw_error
    raw_error = str(result)
    return classify_error(raw_error), raw_error


def run_with_policy(
    policy: CallPolicy | str,
    fn: Callable[[int, int | float], Any],
    *,
    env: Mapping[str, str] | None = None,
    is_ok: Callable[[Any], bool] | None = None,
    extract_error: Callable[[Any], tuple[str, str]] | None = None,
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Execute ``fn(attempt, timeout_s)`` under ``policy``, emitting redacted per-attempt events.

    ``attempt`` is 1-based and never exceeds ``policy.max_retries + 1``.
    """
    resolved = get_policy(policy, env=env) if isinstance(policy, str) else policy
    call_kind = resolved.call_kind or (policy if isinstance(policy, str) else "custom")
    check_ok = is_ok or _default_is_ok
    get_err = extract_error or _default_extract_error

    timeout_retries_used = 0
    for attempt in range(1, resolved.max_attempts + 1):
        retry_index = attempt - 1
        try:
            res = fn(attempt, resolved.timeout_s)
        except BaseException as exc:
            error_kind = classify_error(str(exc), exc=exc)
            redacted_error = redact(str(exc))[:MAX_ERROR_CHARS]
            will_retry = resolved.should_retry(
                error_kind,
                retry_index=retry_index,
                timeout_retries_used=timeout_retries_used,
            )
            delay_s = resolved.delay_for_retry(retry_index) if will_retry else 0.0
            if on_attempt is not None:
                on_attempt(
                    {
                        "call_kind": call_kind,
                        "attempt": attempt,
                        "timeout_s": resolved.timeout_s,
                        "ok": False,
                        "error_kind": error_kind,
                        "error": redacted_error,
                        "will_retry": will_retry,
                        "delay_s": delay_s,
                    }
                )
            if not will_retry:
                raise
            if error_kind == "timeout":
                timeout_retries_used += 1
            if delay_s > 0:
                sleep(delay_s)
            continue

        if check_ok(res):
            if on_attempt is not None:
                on_attempt(
                    {
                        "call_kind": call_kind,
                        "attempt": attempt,
                        "timeout_s": resolved.timeout_s,
                        "ok": True,
                        "error_kind": None,
                        "error": "",
                        "will_retry": False,
                        "delay_s": 0.0,
                    }
                )
            return res

        error_kind, raw_error = get_err(res)
        redacted_error = redact(raw_error)[:MAX_ERROR_CHARS]
        will_retry = resolved.should_retry(
            error_kind,
            retry_index=retry_index,
            timeout_retries_used=timeout_retries_used,
        )
        delay_s = resolved.delay_for_retry(retry_index) if will_retry else 0.0
        if on_attempt is not None:
            on_attempt(
                {
                    "call_kind": call_kind,
                    "attempt": attempt,
                    "timeout_s": resolved.timeout_s,
                    "ok": False,
                    "error_kind": error_kind,
                    "error": redacted_error,
                    "will_retry": will_retry,
                    "delay_s": delay_s,
                }
            )
        if not will_retry:
            return res
        if error_kind == "timeout":
            timeout_retries_used += 1
        if delay_s > 0:
            sleep(delay_s)

    return {"type": "cinipal_result", "ok": False, "error": "no attempt ran"}
