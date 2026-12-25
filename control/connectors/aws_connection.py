"""AWS cross-account read-only connection via STS AssumeRole + External ID (M09-11).

Covers:
- REQ-INT-075: Cross-account IAM role with External ID; stores no long-lived access keys.
- REQ-INT-236: Requires read role + External ID; optional write role shares the same External ID.
- REQ-INT-237: Setup text explicitly states no write permissions are required for the read role.
- REQ-INT-238: Unique per-organization External ID (`cinipal:<org_id>`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

RECOMMENDED_READ_POLICIES: tuple[str, ...] = (
    "SecurityAudit",
    "CloudWatchReadOnlyAccess",
    "AmazonRDSReadOnlyAccess",
    "IAMReadOnlyAccess",
)

SETUP_STATEMENT: str = (
    "No write permissions are required for the read role. Attach least-privilege read-only policies "
    f"(reference managed policies: {', '.join(RECOMMENDED_READ_POLICIES)}) and require the "
    "organization's External ID in the role trust policy."
)

_ACCOUNT_ID_RE = re.compile(r"^\d{12}$")
_ROLE_ARN_RE = re.compile(r"^arn:aws(?:-[a-z]+)?:iam::\d{12}:role/[\w+=,.@/-]+$")
_ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_FORBIDDEN_KEY_FIELDS: frozenset[str] = frozenset({
    "access_key",
    "access_key_id",
    "aws_access_key_id",
    "secret_key",
    "secret_access_key",
    "aws_secret_access_key",
    "session_token",
    "aws_session_token",
})


class AwsConfigError(ValueError):
    """Raised when AWS connection config violates M09-11 requirements."""


@dataclass(frozen=True)
class AwsToolSpec:
    name: str
    description: str
    read_only: bool = True


def external_id_for_org(org_id: str) -> str:
    """REQ-INT-238: Deterministic, unique External ID per organization."""
    cleaned = (org_id or "").strip()
    if not cleaned:
        raise AwsConfigError("org_id is required to generate an External ID (REQ-INT-238)")
    return f"cinipal:{cleaned}"


def config_schema() -> dict[str, Any]:
    """Config schema intentionally omits any long-lived access key fields (REQ-INT-075)."""
    return {
        "type": "object",
        "additionalProperties": False,
        "description": SETUP_STATEMENT,
        "required": ["account_id", "read_role_arn", "external_id", "region", "environment"],
        "properties": {
            "account_id": {"type": "string", "pattern": r"^\d{12}$"},
            "read_role_arn": {"type": "string", "minLength": 20},
            "write_role_arn": {"type": ["string", "null"]},
            "external_id": {"type": "string", "minLength": 8},
            "region": {"type": "string", "minLength": 2},
            "environment": {"type": "string", "minLength": 1},
        },
    }


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(cfg, dict):
        raise AwsConfigError("AWS config must be a mapping")

    for k, v in cfg.items():
        if str(k).lower() in _FORBIDDEN_KEY_FIELDS:
            raise AwsConfigError(
                f"long-lived AWS access key field {k!r} is forbidden; use cross-account IAM role + External ID (REQ-INT-075)"
            )
        if isinstance(v, str) and _ACCESS_KEY_RE.search(v):
            raise AwsConfigError(
                f"AWS access key material (AKIA/ASIA) is forbidden in field {k!r} (REQ-INT-075)"
            )

    account_id = str(cfg.get("account_id") or "").strip()
    if not _ACCOUNT_ID_RE.match(account_id):
        raise AwsConfigError("account_id must be a 12-digit AWS account ID")

    read_role_arn = str(cfg.get("read_role_arn") or "").strip()
    if not read_role_arn or not _ROLE_ARN_RE.match(read_role_arn):
        raise AwsConfigError("read_role_arn must be a valid IAM role ARN (REQ-INT-236)")

    external_id = str(cfg.get("external_id") or "").strip()
    if not external_id:
        raise AwsConfigError("external_id is required for cross-account AssumeRole (REQ-INT-236)")

    write_role_arn_raw = cfg.get("write_role_arn")
    write_role_arn = str(write_role_arn_raw).strip() if write_role_arn_raw else None
    if write_role_arn:
        if not _ROLE_ARN_RE.match(write_role_arn):
            raise AwsConfigError("write_role_arn must be a valid IAM role ARN (REQ-INT-236)")
        write_ext = cfg.get("write_external_id")
        if write_ext is not None and str(write_ext).strip() != external_id:
            raise AwsConfigError(
                "write_role_arn must use the same external_id as read_role_arn (REQ-INT-236)"
            )

    region = str(cfg.get("region") or "").strip()
    environment = str(cfg.get("environment") or "").strip()
    if not region or not environment:
        raise AwsConfigError("region and environment are required")

    return {
        "account_id": account_id,
        "read_role_arn": read_role_arn,
        "write_role_arn": write_role_arn,
        "external_id": external_id,
        "region": region,
        "environment": environment,
    }


class AwsReadConnector:
    """Read-only AWS connector using fresh per-call `sts:AssumeRole` with External ID."""

    plugin_type = "aws"
    setup_statement = SETUP_STATEMENT

    def __init__(
        self,
        config: dict[str, Any],
        *,
        sts_client: Any | None = None,
        session_duration_seconds: int = 900,
    ) -> None:
        self.config = validate_config(config)
        self._sts_client = sts_client
        self._session_duration_seconds = session_duration_seconds

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[AwsToolSpec]:
        return [
            AwsToolSpec(
                name="aws_get_caller_identity",
                description="Verify read-role identity via STS GetCallerIdentity.",
            ),
            AwsToolSpec(
                name="aws_cloudwatch_query",
                description="Query CloudWatch metrics and logs through the read role.",
            ),
        ]

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _get_sts(self) -> Any:
        if self._sts_client is not None:
            return self._sts_client
        import boto3  # type: ignore[import-not-found]

        return boto3.client("sts", region_name=self.config["region"])

    def _assume_read_role(self, session_name: str = "cinipal-read") -> dict[str, Any]:
        """Assume `read_role_arn` with External ID; never caches credentials across calls."""
        sts = self._get_sts()
        resp = sts.assume_role(
            RoleArn=self.config["read_role_arn"],
            RoleSessionName=session_name,
            ExternalId=self.config["external_id"],
            DurationSeconds=self._session_duration_seconds,
        )
        return dict(resp["Credentials"])

    def run_with_read_session(self, fn: Callable[[dict[str, Any]], Any], *, session_name: str = "cinipal-read") -> Any:
        """Execute one read tool call with freshly assumed short-lived credentials."""
        creds = self._assume_read_role(session_name=session_name)
        return fn(creds)

    def health(self) -> dict[str, Any]:
        sts = self._get_sts()
        self._assume_read_role(session_name="cinipal-health")
        ident = sts.get_caller_identity()
        return {
            "ok": True,
            "account_id": ident.get("Account", self.config["account_id"]),
            "arn": ident.get("Arn", self.config["read_role_arn"]),
            "region": self.config["region"],
            "read_only": self.config["write_role_arn"] is None,
        }
