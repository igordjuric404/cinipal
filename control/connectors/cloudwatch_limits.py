"""CloudWatch Logs query guard enforcing region and log-group allowlists (M09-12).

Covers:
- REQ-INT-076: CloudWatch queries run only in regions configured on the connection.
- REQ-INT-077: When `log_group_allow_list` is set (non-empty), queries run only against
  log groups matching an exact entry or a trailing-`*` prefix; when empty/absent, no
  log-group list check applies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable

from control.connectors.aws_connection import AwsReadConnector


class CloudWatchLimitError(PermissionError):
    """Raised when a CloudWatch query targets a disallowed region or log group."""


@dataclass(frozen=True)
class CloudWatchDecision:
    region: str
    log_group: str
    allowed: bool
    reason: str


def validate_region(region: str, allowed_regions: Iterable[str]) -> str:
    """REQ-INT-076: Refuse any region not in the connection's configured regions."""
    allowed = {str(r).strip().lower() for r in allowed_regions if str(r).strip()}
    if not allowed:
        raise CloudWatchLimitError("connection has no configured regions (REQ-INT-076)")
    target = (region or "").strip().lower()
    if not target or target not in allowed:
        raise CloudWatchLimitError(
            f"region {region!r} is not in connection regions {sorted(allowed)} (REQ-INT-076)"
        )
    return target


def validate_log_group(log_group: str, allow_list: Iterable[str] | None) -> str:
    """REQ-INT-077: Enforce exact or trailing-`*` prefix entries when `allow_list` is non-empty."""
    target = (log_group or "").strip()
    if not target:
        raise CloudWatchLimitError("log_group is required")

    entries = [str(e).strip() for e in (allow_list or []) if str(e).strip()]
    if not entries:
        return target

    for entry in entries:
        if entry == "*":
            continue
        if entry.endswith("*"):
            prefix = entry[:-1]
            if "*" in prefix:
                raise CloudWatchLimitError(f"invalid allow-list pattern {entry!r}: only trailing '*' is supported")
            if target.startswith(prefix):
                return target
        elif target == entry:
            return target

    raise CloudWatchLimitError(
        f"log group {target!r} is not permitted by log_group_allow_list (REQ-INT-077)"
    )


class CloudWatchQueryClient:
    """CloudWatch Logs query wrapper over M09-11's `AwsReadConnector` with region & log-group limits."""

    def __init__(
        self,
        aws_connector: AwsReadConnector,
        *,
        regions: Iterable[str],
        log_group_allow_list: Iterable[str] | None = None,
        query_fn: Callable[[str, str, str, dict[str, Any]], Any],
    ) -> None:
        self._aws = aws_connector
        self.regions = tuple(str(r).strip().lower() for r in regions if str(r).strip())
        if not self.regions:
            raise ValueError("at least one region must be configured")
        self.log_group_allow_list = tuple(
            str(e).strip() for e in (log_group_allow_list or []) if str(e).strip()
        )
        self._query_fn = query_fn
        self.evidence: list[CloudWatchDecision] = []

    def query_logs(self, *, region: str, log_group: str, query_string: str) -> Any:
        try:
            checked_region = validate_region(region, self.regions)
            checked_group = validate_log_group(log_group, self.log_group_allow_list)
        except CloudWatchLimitError as exc:
            self.evidence.append(
                CloudWatchDecision(region=region, log_group=log_group, allowed=False, reason=str(exc))
            )
            raise

        self.evidence.append(
            CloudWatchDecision(
                region=checked_region,
                log_group=checked_group,
                allowed=True,
                reason="allowed",
            )
        )
        return self._aws.run_with_read_session(
            lambda creds: self._query_fn(checked_region, checked_group, query_string, creds),
            session_name="cinipal-cw-query",
        )
