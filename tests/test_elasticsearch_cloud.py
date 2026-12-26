"""Tests for M18-01 Elasticsearch Cloud connection keys (REQ-INT-199, REQ-INT-200)."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from control.connectors.elasticsearch_cloud import (
    ElasticsearchCloudConfigError,
    ElasticsearchCloudConnector,
    config_schema,
)


def _encode_key(key_id: str, api_key: str) -> str:
    return base64.b64encode(f"{key_id}:{api_key}".encode("utf-8")).decode("ascii")


def _valid_read_descriptor() -> dict:
    return {
        "cinipal_reader": {
            "cluster": ["monitor"],
            "indices": [
                {
                    "names": ["logs-orders-*", "metrics-prod-*"],
                    "privileges": ["read"],
                }
            ],
        }
    }


def test_encoded_read_key_with_monitor_and_read_passes_and_stores_org_id():
    planted = _encode_key("key-01", "SUPER_SECRET_ES_TOKEN_9911")
    seen_auth: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_auth.append(request.headers.get("authorization", ""))
        return httpx.Response(200, json={"cluster_name": "prod-es-cloud"})

    conn = ElasticsearchCloudConnector(
        org_id="org-acme",
        endpoint="https://es.example.com",
        secret_ref="sec-es-read",
        credential={
            "kind": "encoded_read_key",
            "role_descriptor": _valid_read_descriptor(),
        },
        secret_provider=lambda _ref: planted,
        transport=httpx.MockTransport(handler),
    )

    assert conn.org_id == "org-acme"
    assert config_schema()["required"] == ["org_id", "secret_ref", "credential"]
    health = conn.health()
    assert health.ok is True
    assert health.org_id == "org-acme"
    assert health.cluster_name == "prod-es-cloud"
    assert health.granted_privileges == {
        "cluster": ["monitor"],
        "index_privileges": ["read"],
        "index_patterns": ["logs-orders-*", "metrics-prod-*"],
    }
    assert seen_auth == [f"ApiKey {planted}"]
    assert planted not in json.dumps(health.__dict__)


@pytest.mark.parametrize(
    "bad_descriptor,expected_priv",
    [
        (
            {
                "r": {
                    "cluster": ["monitor", "manage"],
                    "indices": [{"names": ["logs-*"], "privileges": ["read"]}],
                }
            },
            "manage",
        ),
        (
            {
                "r": {
                    "cluster": ["monitor"],
                    "indices": [{"names": ["logs-*"], "privileges": ["read", "write"]}],
                }
            },
            "write",
        ),
        (
            {
                "r": {
                    "cluster": ["monitor"],
                    "remote_cluster": ["monitor"],
                    "indices": [{"names": ["logs-*"], "privileges": ["read"]}],
                }
            },
            "cross_cluster",
        ),
        (
            {
                "r": {
                    "cluster": ["monitor"],
                    "indices": [{"names": ["remote:logs-*"], "privileges": ["read"]}],
                }
            },
            "remote:logs-*",
        ),
    ],
)
def test_encoded_read_key_rejects_write_manage_or_cross_cluster_naming_privilege(
    bad_descriptor: dict, expected_priv: str
):
    planted = _encode_key("key-02", "PLANTED_SECRET_VALUE_8822")
    with pytest.raises(ElasticsearchCloudConfigError) as exc_info:
        ElasticsearchCloudConnector(
            org_id="org-acme",
            endpoint="https://es.example.com",
            secret_ref="sec-es-bad",
            credential={"kind": "encoded_read_key", "role_descriptor": bad_descriptor},
            secret_provider=lambda _ref: planted,
        )
    msg = str(exc_info.value)
    assert expected_priv in msg
    assert planted not in msg
    assert "PLANTED_SECRET_VALUE_8822" not in msg


def test_encoded_read_key_rejects_unencoded_key_without_leaking_secret():
    raw_unencoded = "myid:UNENCODED_SECRET_KEY_7733"
    with pytest.raises(ElasticsearchCloudConfigError) as exc_info:
        ElasticsearchCloudConnector(
            org_id="org-acme",
            endpoint="https://es.example.com",
            secret_ref="sec-es-raw",
            credential={
                "kind": "encoded_read_key",
                "role_descriptor": _valid_read_descriptor(),
            },
            secret_provider=lambda _ref: raw_unencoded,
        )
    msg = str(exc_info.value)
    assert "base64" in msg.lower()
    assert raw_unencoded not in msg
    assert "UNENCODED_SECRET_KEY_7733" not in msg


def test_user_key_passes_and_rejects_cross_cluster_key_type_or_name():
    planted = "USER_API_KEY_SECRET_6644"

    conn = ElasticsearchCloudConnector(
        org_id="org-acme",
        endpoint="https://es.example.com",
        secret_ref="sec-es-user",
        credential={"kind": "user_key", "key_type": "rest", "key_name": "cinipal-prod"},
        secret_provider=lambda _ref: planted,
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, json={"cluster_name": "traversal-es"})
        ),
    )
    health = conn.health()
    assert health.ok is True
    assert planted not in json.dumps(health.__dict__)

    with pytest.raises(ElasticsearchCloudConfigError, match="cross-cluster"):
        ElasticsearchCloudConnector(
            org_id="org-acme",
            endpoint="https://es.example.com",
            secret_ref="sec-es-ccs",
            credential={"kind": "user_key", "key_type": "cross_cluster_api_key"},
            secret_provider=lambda _ref: planted,
        )

    with pytest.raises(ElasticsearchCloudConfigError, match="cross-cluster"):
        ElasticsearchCloudConnector(
            org_id="org-acme",
            endpoint="https://es.example.com",
            secret_ref="sec-es-ccs-name",
            credential={"kind": "user_key", "key_type": "rest", "key_name": "prod-cross-cluster"},
            secret_provider=lambda _ref: planted,
        )


def test_health_redacts_planted_secret_from_upstream_error():
    planted = "PLANTED_ES_HEALTH_SECRET_5555"

    def failing_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"invalid api key: {planted}")

    conn = ElasticsearchCloudConnector(
        org_id="org-acme",
        endpoint="https://es.example.com",
        secret_ref="sec-es-fail",
        credential={"kind": "user_key", "key_type": "rest"},
        secret_provider=lambda _ref: planted,
        transport=httpx.MockTransport(failing_handler),
    )
    health = conn.health()
    assert health.ok is False
    assert planted not in health.error
    assert "[REDACTED]" in health.error
