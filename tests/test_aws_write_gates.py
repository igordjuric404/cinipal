"""Unit tests for M09-13 AWS write and destructive gates (REQ-GOV-029, 030, REQ-INT-057, 058)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.aws_connection import AwsReadConnector, external_id_for_org
from control.connectors.aws_write_gates import (
    AwsWriteGateError,
    AwsWriteGateExecutor,
    AwsWritePolicy,
    classify_aws_operation,
)


class _StubSTS:
    def __init__(self) -> None:
        self.assume_calls: list[dict[str, Any]] = []

    def assume_role(self, **kwargs: Any) -> dict[str, Any]:
        self.assume_calls.append(kwargs)
        return {"Credentials": {"AccessKeyId": "WKEY", "SecretAccessKey": "WSEC", "SessionToken": "WTOK"}}


def _make_executor(
    *,
    write_role_arn: str | None = "arn:aws:iam::123456789012:role/CinipalWriteRole",
    policy: AwsWritePolicy | None = None,
    regions: list[str] | None = None,
) -> tuple[AwsWriteGateExecutor, list[tuple[str, str, dict[str, Any]]], _StubSTS]:
    sts = _StubSTS()
    calls: list[tuple[str, str, dict[str, Any]]] = []
    aws = AwsReadConnector(
        {
            "account_id": "123456789012",
            "read_role_arn": "arn:aws:iam::123456789012:role/CinipalReadOnly",
            "write_role_arn": write_role_arn,
            "external_id": external_id_for_org("org-write"),
            "region": "us-east-1",
            "environment": "prod",
        },
        sts_client=sts,
    )

    def aws_call(op: str, region: str, params: dict[str, Any], _creds: dict[str, Any]) -> dict[str, Any]:
        calls.append((op, region, params))
        return {"ok": True, "operation": op, "region": region}

    ex = AwsWriteGateExecutor(
        aws,
        policy=policy,
        allowed_regions=regions or ["us-east-1"],
        aws_call=aws_call,
    )
    return ex, calls, sts


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("UpdateService", "aws.write"),
        ("PutMetricAlarm", "aws.write"),
        ("ModifyDBInstance", "aws.write"),
        ("DeleteLogGroup", "aws.destructive"),
        ("TerminateInstances", "aws.destructive"),
        ("DetachRolePolicy", "aws.destructive"),
        ("UnknownCustomOperation", "aws.destructive"),
    ],
)
def test_operation_classification_table(operation: str, expected: str):
    assert classify_aws_operation(operation) == expected


def test_two_classes_are_independent_and_default_blocked():
    policy = AwsWritePolicy()
    assert policy.write == "blocked"
    assert policy.destructive == "blocked"

    policy.set_class("aws.write", "always_allow")
    assert policy.write == "always_allow"
    assert policy.destructive == "blocked"

    policy.set_class("aws.destructive", "needs_approval")
    assert policy.write == "always_allow"
    assert policy.destructive == "needs_approval"


def test_no_permissions_runs_zero_commands():
    ex, calls, sts = _make_executor(policy=None)
    with pytest.raises(AwsWriteGateError):
        ex.execute(operation="UpdateService", region="us-east-1", approved=True)
    assert calls == []
    assert sts.assume_calls == []


def test_missing_write_role_runs_nothing_even_when_policy_allows():
    ex, calls, sts = _make_executor(
        write_role_arn=None,
        policy=AwsWritePolicy(write="always_allow", destructive="always_allow"),
    )
    with pytest.raises(AwsWriteGateError):
        ex.execute(operation="UpdateService", region="us-east-1", approved=True)
    assert calls == []
    assert sts.assume_calls == []


def test_disallowed_region_refused_before_any_call():
    ex, calls, sts = _make_executor(
        policy=AwsWritePolicy(write="always_allow", destructive="always_allow"),
        regions=["us-east-1"],
    )
    with pytest.raises(AwsWriteGateError):
        ex.execute(operation="UpdateService", region="eu-central-1", approved=True)
    assert calls == []
    assert sts.assume_calls == []


def test_destructive_governed_separately_and_write_tools_never_offered_to_agent():
    ex, calls, sts = _make_executor(
        policy=AwsWritePolicy(write="always_allow", destructive="needs_approval"),
    )
    assert ex.agent_tools() == []

    # UpdateService allowed by aws.write=always_allow
    res = ex.execute(operation="UpdateService", region="us-east-1", params={"service": "orders-sync"})
    assert res["ok"] is True
    assert len(calls) == 1
    assert sts.assume_calls[0]["RoleArn"].endswith("/CinipalWriteRole")
    assert sts.assume_calls[0]["ExternalId"] == "cinipal:org-write"

    # DeleteLogGroup governed by aws.destructive=needs_approval -> blocked without approval
    with pytest.raises(AwsWriteGateError):
        ex.execute(operation="DeleteLogGroup", region="us-east-1", approved=False)
    assert len(calls) == 1

    # Approved destructive call succeeds
    res_del = ex.execute(operation="DeleteLogGroup", region="us-east-1", approved=True)
    assert res_del["operation"] == "DeleteLogGroup"
    assert len(calls) == 2
