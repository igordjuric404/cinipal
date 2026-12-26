"""Synthetic read-tool results for tests whose subject is downstream of the verifier."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

from app import verify


def record_investigation_reads(flow, cid, result):
    result = deepcopy(result)
    evidence = result.get("evidence")
    if not evidence:
        evidence = result["evidence"] = [{
            "kind": "metric", "query": "orders_sync_stale_price_ratio",
            "ts": "2026-11-29T14:03:00Z", "value": 0.78,
        }]
    inv_id = flow.investigations[(cid, "")]
    for item in verify.redact_result(evidence):
        ts = datetime.fromisoformat(item["ts"]).astimezone(timezone.utc)
        if item["kind"] == "metric":
            text = f"series {{}}\n  {item['ts']} {item['value']}"
            connection = "prometheus"
        else:
            text = f"{item['ts']} test-service {item['excerpt']}"
            connection = "loki"
        verify._replay_evidence(flow.store, flow.org_id, inv_id, {
            "source": connection, "tool": verify.READ_TOOLS[item["kind"]],
            "query_text": item["query"], "result_redacted": text,
            "range_start": ts - timedelta(minutes=15), "range_end": ts + timedelta(minutes=15),
        })
    return result


def findings_turn(flow, cid, input_obj):
    result = verify.replay_turn(flow.store, flow.org_id, flow.investigations[(cid, "")], input_obj)
    return {**result, "session_id": "verifier-session"}
