import json
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import jsonschema
import pytest

from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID as ORG
from app.store import MemoryStore, hypotheses, investigations, ledger

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "agent/schema-investigate.json").read_text())


def test_citation_schema_and_unavailable_connectors_are_retained_after_redaction():
    store = MemoryStore()
    inv_id = investigations.create_investigation(store, ORG)["id"]
    item = {"query": 'https://service.test?token=private-query&limit=10',
            "excerpt": 'log token="private-excerpt"', "ts": "2026-12-28T00:00:00Z"}
    items = [{**item, "kind": kind} for kind in ("log", "deploy", "diff", "pull_request", "topology")]
    items.append({"kind": "metric", "query": "up", "value": 1, "ts": item["ts"]})
    schema = SCHEMA["properties"]["evidence"]
    jsonschema.validate(items, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate([{**item, "kind": "unknown"}], schema)
    result = hypotheses.record_investigate_result(store, ORG, inv_id, {"evidence": items})
    for row in result["evidence"]:
        citation = ledger.read_citation(store, ORG, inv_id, row["id"])
        assert isinstance(citation["result_hash"], str)
        assert "private-" not in str(citation)
        assert citation["source_url"] is None
        if citation["kind"] not in ("log", "metric"):
            assert citation["status"] == "unavailable"
    assert "private-" not in str(store.db.ledger_entries)
    assert ledger.read_citation(store, ORG, inv_id, str(uuid4())) is None


def test_helper_fallback_redacts_args_and_leaves_tool_server_row_authoritative():
    store = MemoryStore()
    inv_id = investigations.create_investigation(store, ORG)["id"]
    flow = Flow(MagicMock(), "U_BOT", "B_BOT", EventLog(store=store), store=store)
    call = {
        "type": "cinipal_helper_call", "call_id": str(uuid4()), "tool": "loki_query_range",
        "args": {"query": 'up token="private-fallback"', "headers": {"Authorization": "private-header"}},
        "started_at": "2026-12-28T00:00:00Z", "ended_at": "2026-12-28T00:01:00Z", "row_count": 2,
        "result_hash": "a" * 64,
    }
    flow._record_helper_call(inv_id, "investigate", {**call, "started_at": "invalid"})
    assert ledger.list_tool_calls(store, ORG, inv_id) == []
    flow._record_helper_call(inv_id, "investigate", call)
    flow._record_helper_call(inv_id, "investigate", {**call, "row_count": 0})
    row, = ledger.list_tool_calls(store, ORG, inv_id)
    assert "private-" not in str(row["args"])
    assert (row["row_count"], row["result_hash"]) == (2, "a" * 64)
    ledger.record_tool_call(
        store, ORG, inv_id, call_id=call["call_id"], turn="investigate", tool=call["tool"],
        args={"query": "up"}, started_at=row["started_at"], ended_at=row["ended_at"],
        result_hash="b" * 64, row_count=3,
    )
    flow._record_helper_call(inv_id, "investigate", call)
    row, = ledger.list_tool_calls(store, ORG, inv_id)
    assert (row["row_count"], row["result_hash"]) == (3, "b" * 64)
