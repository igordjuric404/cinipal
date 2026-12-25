"""Unit tests for M09-11 AWS cross-account read connection (REQ-INT-075, 236, 237, 238)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.aws_connection import (
    SETUP_STATEMENT,
    AwsConfigError,
    AwsReadConnector,
    config_schema,
    external_id_for_org,
    validate_config,
)


class FakeSTSClient:
    def __init__(self) -> None:
        self.assume_calls: list[dict[str, Any]] = []
        self.identity_calls: int = 0

    def assume_role(self, **kwargs: Any) -> dict[str, Any]:
        self.assume_calls.append(kwargs)
        n = len(self.assume_calls)
        return {
            "Credentials": {
                "AccessKeyId": f"TEMPKEY{n:013d}",
                "SecretAccessKey": f"temp-secret-{n}",
                "SessionToken": f"temp-token-{n}",
                "Expiration": "2026-12-25T23:59:59Z",
            }
        }

    def get_caller_identity(self) -> dict[str, Any]:
        self.identity_calls += 1
        return {
            "Account": "123456789012",
            "Arn": "arn:aws:sts::123456789012:assumed-role/CinipalReadOnly/cinipal-health",
        }


def _valid_cfg(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "account_id": "123456789012",
        "read_role_arn": "arn:aws:iam::123456789012:role/CinipalReadOnly",
        "external_id": external_id_for_org("org-alpha"),
        "region": "us-east-1",
        "environment": "prod",
    }
    base.update(overrides)
    return base


def test_no_access_key_fields_in_schema_and_akia_rejected_everywhere():
    schema = config_schema()
    props = schema["properties"]
    for forbidden in ("access_key", "access_key_id", "aws_access_key_id", "secret_key", "aws_secret_access_key"):
        assert forbidden not in props

    with pytest.raises(AwsConfigError):
        validate_config(_valid_cfg(aws_access_key_id="AKIAIOSFODNN7EXAMPLE"))

    with pytest.raises(AwsConfigError):
        validate_config(_valid_cfg(external_id="prefix-AKIAIOSFODNN7EXAMPLE"))


def test_missing_read_role_or_external_id_is_refused():
    with pytest.raises(AwsConfigError):
        validate_config(_valid_cfg(read_role_arn=""))
    with pytest.raises(AwsConfigError):
        validate_config(_valid_cfg(external_id=""))


def test_write_role_is_optional_and_must_share_external_id():
    cfg_ro = validate_config(_valid_cfg())
    assert cfg_ro["write_role_arn"] is None

    cfg_rw = validate_config(
        _valid_cfg(
            write_role_arn="arn:aws:iam::123456789012:role/CinipalWriteRole",
            write_external_id=external_id_for_org("org-alpha"),
        )
    )
    assert cfg_rw["write_role_arn"] == "arn:aws:iam::123456789012:role/CinipalWriteRole"

    with pytest.raises(AwsConfigError):
        validate_config(
            _valid_cfg(
                write_role_arn="arn:aws:iam::123456789012:role/CinipalWriteRole",
                write_external_id="cinipal:other-org",
            )
        )


def test_each_org_gets_unique_external_id():
    ext_a = external_id_for_org("org-alpha")
    ext_b = external_id_for_org("org-beta")
    assert ext_a != ext_b
    assert ext_a == "cinipal:org-alpha"
    assert ext_b == "cinipal:org-beta"


def test_setup_statement_states_no_write_permissions_required():
    assert "no write permissions are required for the read role" in SETUP_STATEMENT.lower()
    assert "no write permissions are required for the read role" in config_schema()["description"].lower()


def test_each_tool_call_assumes_fresh_short_lived_credentials():
    sts = FakeSTSClient()
    conn = AwsReadConnector(_valid_cfg(), sts_client=sts)

    health = conn.health()
    assert health["ok"] is True
    assert health["read_only"] is True
    assert sts.identity_calls == 1

    tok1 = conn.run_with_read_session(lambda creds: creds["SessionToken"])
    tok2 = conn.run_with_read_session(lambda creds: creds["SessionToken"])
    assert tok1 != tok2
    assert len(sts.assume_calls) == 3
    assert all(call["ExternalId"] == "cinipal:org-alpha" for call in sts.assume_calls)
    assert all(call["DurationSeconds"] == 900 for call in sts.assume_calls)
