"""Unit tests for M09-12 CloudWatch region and log-group allowlist limits (REQ-INT-076, 077)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.aws_connection import AwsReadConnector, external_id_for_org
from control.connectors.cloudwatch_limits import (
    CloudWatchLimitError,
    CloudWatchQueryClient,
)


class _StubSTS:
    def assume_role(self, **_kwargs: Any) -> dict[str, Any]:
        return {"Credentials": {"AccessKeyId": "TEMP1", "SecretAccessKey": "S1", "SessionToken": "T1"}}

    def get_caller_identity(self) -> dict[str, Any]:
        return {"Account": "123456789012", "Arn": "arn:aws:sts::123456789012:assumed-role/RO/s"}


def _make_cw(
    *,
    regions: list[str],
    allow_list: list[str] | None,
) -> tuple[CloudWatchQueryClient, list[tuple[str, str, str]]]:
    calls: list[tuple[str, str, str]] = []
    aws = AwsReadConnector(
        {
            "account_id": "123456789012",
            "read_role_arn": "arn:aws:iam::123456789012:role/CinipalReadOnly",
            "external_id": external_id_for_org("org-cw"),
            "region": regions[0],
            "environment": "prod",
        },
        sts_client=_StubSTS(),
    )

    def query_fn(region: str, log_group: str, query_string: str, _creds: dict[str, Any]) -> dict[str, Any]:
        calls.append((region, log_group, query_string))
        return {"results": [{"region": region, "log_group": log_group}]}

    cw = CloudWatchQueryClient(
        aws,
        regions=regions,
        log_group_allow_list=allow_list,
        query_fn=query_fn,
    )
    return cw, calls


def test_disallowed_region_is_refused_and_not_sent():
    cw, calls = _make_cw(regions=["us-east-1", "eu-west-1"], allow_list=None)
    with pytest.raises(CloudWatchLimitError):
        cw.query_logs(region="ap-south-1", log_group="/aws/lambda/orders", query_string="fields @message")
    assert calls == []
    assert cw.evidence[-1].allowed is False


@pytest.mark.parametrize(
    ("log_group", "should_pass"),
    [
        ("/aws/ecs/orders-sync", True),
        ("/aws/lambda/payments", True),
        ("/aws/lambda/payments-webhook", True),
        ("/aws/lambda/payment", False),
        ("/aws/lambda/orders", False),
        ("/aws/rds/prod-db", False),
    ],
)
def test_log_group_exact_and_prefix_allowlist(log_group: str, should_pass: bool):
    cw, calls = _make_cw(
        regions=["us-east-1"],
        allow_list=["/aws/ecs/orders-sync", "/aws/lambda/payments*"],
    )
    if should_pass:
        res = cw.query_logs(region="us-east-1", log_group=log_group, query_string="fields @timestamp")
        assert res["results"][0]["log_group"] == log_group
        assert len(calls) == 1
        assert cw.evidence[-1].allowed is True
    else:
        with pytest.raises(CloudWatchLimitError):
            cw.query_logs(region="us-east-1", log_group=log_group, query_string="fields @timestamp")
        assert calls == []
        assert cw.evidence[-1].allowed is False


@pytest.mark.parametrize("empty_list", [None, []])
def test_empty_or_absent_allowlist_allows_any_log_group_in_configured_region(empty_list):
    cw, calls = _make_cw(regions=["eu-west-1"], allow_list=empty_list)
    res = cw.query_logs(region="eu-west-1", log_group="/aws/any/group", query_string="fields @message")
    assert res["results"][0]["region"] == "eu-west-1"
    assert len(calls) == 1
