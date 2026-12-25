"""Unit tests for M09-07 Elasticsearch and OpenSearch indexAllowList (REQ-INT-084)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.elasticsearch_allowlist import (
    ElasticsearchAllowlistConnector,
    IndexAllowListError,
    resolve_allowed_indices,
)


class RecordingSearchClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def search(self, *, index: str, body: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((index, body))
        return {"hits": {"total": {"value": 1}, "hits": [{"_index": index}]}}


def _make_connector(
    allowlist: list[str],
    *,
    flavor: str = "elasticsearch",
) -> tuple[ElasticsearchAllowlistConnector, RecordingSearchClient]:
    client = RecordingSearchClient()
    conn = ElasticsearchAllowlistConnector(
        {
            "url": "https://es.internal:9200",
            "secret_ref": "es-read-key",
            "indexAllowList": allowlist,
            "environment": "prod",
            "flavor": flavor,
        },
        client=client,
    )
    return conn, client


@pytest.mark.parametrize(
    ("requested", "allowlist", "expected"),
    [
        ("orders-sync-2026.12", ["orders-sync-2026.12"], ["orders-sync-2026.12"]),
        ("orders-sync-2026.12", ["orders-sync-*"], ["orders-sync-2026.12"]),
        ("logs-*", ["logs-orders", "logs-payments", "metrics-cpu"], ["logs-orders", "logs-payments"]),
        ("orders-sync-1,payments-1", ["orders-sync-*", "payments-*"], ["orders-sync-1", "payments-1"]),
    ],
)
def test_allowlist_matching_table_accepts_matched_indices(requested, allowlist, expected):
    assert resolve_allowed_indices(requested, allowlist) == expected


@pytest.mark.parametrize("bad_target", ["*", "_all", "secrets-prod", "orders-sync-1,secrets-prod", ""])
def test_unmatched_or_wildcard_queries_are_refused_and_not_sent(bad_target: str):
    conn, client = _make_connector(["orders-sync-*", "payments-*"])
    with pytest.raises(IndexAllowListError):
        conn.search(bad_target, {"query": {"match_all": {}}})
    assert client.calls == []


def test_empty_allowlist_refuses_every_query_and_names_missing_list():
    conn, client = _make_connector([])
    with pytest.raises(IndexAllowListError) as exc:
        conn.search("orders-sync-2026.12", {"query": {"match_all": {}}})
    assert "indexAllowList" in str(exc.value)
    assert client.calls == []


def test_recorded_request_names_only_matched_indices_for_es_and_opensearch():
    for flavor in ("elasticsearch", "opensearch"):
        conn, client = _make_connector(["logs-orders", "logs-payments", "audit-internal"], flavor=flavor)
        res = conn.search("logs-*", {"query": {"term": {"level": "error"}}})
        assert res["hits"]["total"]["value"] == 1
        assert len(client.calls) == 1
        sent_index, sent_body = client.calls[0]
        assert sent_index == "logs-orders,logs-payments"
        assert "audit-internal" not in sent_index
        assert sent_body == {"query": {"term": {"level": "error"}}}
