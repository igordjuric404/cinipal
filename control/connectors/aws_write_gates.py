"""AWS write and destructive permission classes and execution gates (M09-13).

Covers:
- REQ-GOV-029: Separate `aws.write` and `aws.destructive` classes, each accepting
  `blocked`, `needs_approval`, or `always_allow`; a connection with no tool permissions
  runs no write commands.
- REQ-GOV-030: Runs an AWS write only when both the write role (`write_role_arn`, IAM)
  and the connection's tool permission allow it.
- REQ-INT-057: Enforces write role + tool permission + configured connection region.
- REQ-INT-058: Destructive operations (e.g. `DeleteLogGroup`) are governed by
  `aws.destructive`, separate from `aws.write`; unknown names default to `aws.destructive`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

import yaml

from control.connectors.aws_connection import AwsReadConnector

CLASSIFICATION_PATH = Path(__file__).resolve().parents[2] / "deploy" / "aws" / "aws-write-classification.yaml"
VALID_POLICY_VALUES: frozenset[str] = frozenset({"blocked", "needs_approval", "always_allow"})


class AwsWriteGateError(PermissionError):
    """Raised when an AWS write or destructive command is refused by policy, role, or region."""


def load_classification(path: Path = CLASSIFICATION_PATH) -> dict[str, list[str]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {
        "aws.write": [str(p) for p in (raw.get("aws.write") or {}).get("prefixes", [])],
        "aws.destructive": [str(p) for p in (raw.get("aws.destructive") or {}).get("prefixes", [])],
    }


def classify_aws_operation(operation: str, *, path: Path = CLASSIFICATION_PATH) -> str:
    """Classify an AWS operation name into `aws.write` or `aws.destructive` (unknown -> `aws.destructive`)."""
    op = (operation or "").strip()
    if not op:
        return "aws.destructive"
    table = load_classification(path)
    op_lower = op.lower()
    for prefix in table["aws.destructive"]:
        if op_lower.startswith(prefix.lower()):
            return "aws.destructive"
    for prefix in table["aws.write"]:
        if op_lower.startswith(prefix.lower()):
            return "aws.write"
    return "aws.destructive"


@dataclass
class AwsWritePolicy:
    """Independent per-class policy for `aws.write` and `aws.destructive` (default: blocked)."""

    write: str = "blocked"
    destructive: str = "blocked"

    def __post_init__(self) -> None:
        for attr in ("write", "destructive"):
            val = str(getattr(self, attr) or "blocked").strip().lower()
            if val not in VALID_POLICY_VALUES:
                raise ValueError(f"invalid policy value {val!r} for {attr}; expected {sorted(VALID_POLICY_VALUES)}")
            setattr(self, attr, val)

    def for_class(self, cls_name: str) -> str:
        if cls_name == "aws.write":
            return self.write
        return self.destructive

    def set_class(self, cls_name: str, value: str) -> None:
        norm = str(value).strip().lower()
        if norm not in VALID_POLICY_VALUES:
            raise ValueError(f"invalid policy value {value!r}")
        if cls_name == "aws.write":
            self.write = norm
        elif cls_name == "aws.destructive":
            self.destructive = norm
        else:
            raise ValueError(f"unknown AWS class {cls_name!r}")


class AwsWriteGateExecutor:
    """Action-executor-only AWS write gate (never exposed as agent tools; blueprint rule 3)."""

    def __init__(
        self,
        aws_connector: AwsReadConnector,
        *,
        policy: AwsWritePolicy | None = None,
        allowed_regions: Iterable[str] | None = None,
        aws_call: Callable[[str, str, dict[str, Any], dict[str, Any]], Any],
    ) -> None:
        self._aws = aws_connector
        self.policy = policy
        regions = list(allowed_regions) if allowed_regions is not None else [aws_connector.config["region"]]
        self.allowed_regions = frozenset(str(r).strip().lower() for r in regions if str(r).strip())
        self._aws_call = aws_call

    @staticmethod
    def agent_tools() -> list[Any]:
        """Blueprint rule 3: AWS write tools are never offered to the agent."""
        return []

    def execute(
        self,
        *,
        operation: str,
        region: str,
        params: dict[str, Any] | None = None,
        approved: bool = False,
    ) -> Any:
        norm_region = (region or "").strip().lower()
        if not norm_region or norm_region not in self.allowed_regions:
            raise AwsWriteGateError(
                f"region {region!r} is outside connection regions {sorted(self.allowed_regions)} (REQ-INT-057)"
            )

        if self.policy is None:
            raise AwsWriteGateError("connection has no AWS write tool permissions configured (REQ-GOV-029)")

        cls_name = classify_aws_operation(operation)
        setting = self.policy.for_class(cls_name)
        if setting == "blocked":
            raise AwsWriteGateError(f"{operation!r} ({cls_name}) is blocked by connection policy (REQ-GOV-029)")
        if setting == "needs_approval" and not approved:
            raise AwsWriteGateError(
                f"{operation!r} ({cls_name}) requires explicit human approval before execution (REQ-GOV-029)"
            )

        write_role_arn = self._aws.config.get("write_role_arn")
        if not write_role_arn:
            raise AwsWriteGateError(
                "AWS write refused: connection has no write_role_arn configured (REQ-GOV-030)"
            )

        sts = self._aws._get_sts()
        resp = sts.assume_role(
            RoleArn=write_role_arn,
            RoleSessionName="cinipal-aws-write",
            ExternalId=self._aws.config["external_id"],
            DurationSeconds=900,
        )
        creds = dict(resp["Credentials"])
        return self._aws_call(operation, norm_region, dict(params or {}), creds)
