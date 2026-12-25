"""Live/synthetic check for M07-02 parallel hypothesis tests (not a locked test).

Verifies that one demo incident with two open hypotheses launches two child test
runs concurrently, that the two child runs overlap in the event log, that both
hypotheses rows are updated through M07-01, and that unconnected data sources
(`traces`, `deploys`, `code`) are reported as `unavailable`.

Run inside the unit test image:
  docker compose -f tests/compose.yml run --rm unit python scripts/parallel_check.py
or with the scripts/ mount:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/parallel_check.py
"""

from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "connector"))

from app.eventlog import EventLog  # noqa: E402
from app.flow import Flow  # noqa: E402
from app.store import (  # noqa: E402
    DEFAULT_ORG_ID,
    MemoryStore,
    hypotheses as store_hypotheses,
    investigations as store_investigations,
    test_runs as store_test_runs,
)


def _parse_iso(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


def main() -> int:
    store = MemoryStore()
    evlog = EventLog("/tmp/parallel-check-events.jsonl", store=store)
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000010.000100"}
    client.chat_update.return_value = {"ok": True}
    flow = Flow(client, "U-BOT", "B-BOT", evlog, store=store)

    cid = "C-PARALLEL-CHECK"
    inv = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id=cid,
        thread_ts="",
        trigger_source="alert",
    )
    h1 = store_hypotheses.create_hypothesis(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        candidate_component="price-cache",
        statement="Price cache is empty and serving stale fallback prices.",
        status="open",
        status_reason="candidate 1",
    )
    h2 = store_hypotheses.create_hypothesis(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
        candidate_component="payment-webhook",
        statement="Payment webhook errors triggered the alert.",
        status="open",
        status_reason="candidate 2",
    )

    def demo_runner(input_obj: dict, _cname: str, _child_run_id: str) -> dict:
        time.sleep(0.2)
        comp = input_obj["candidate_component"]
        hid = input_obj["hypothesis_id"]
        if comp == "price-cache":
            return {
                "type": "cinipal_result",
                "ok": True,
                "result": {
                    "hypothesis_id": hid,
                    "status": "confirmed",
                    "evidence": [
                        {
                            "kind": "metric",
                            "query": "orders_sync_stale_price_ratio",
                            "value": 0.85,
                            "ts": "2026-12-26T00:05:00Z",
                        }
                    ],
                    "reason": "Stale price ratio is 0.85 and price-cache entries dropped to 0.",
                    "data_sources": {
                        "metrics": "checked",
                        "logs": "checked",
                        "traces": "unavailable",
                        "deploys": "unavailable",
                        "code": "unavailable",
                    },
                },
            }
        return {
            "type": "cinipal_result",
            "ok": True,
            "result": {
                "hypothesis_id": hid,
                "status": "ruled_out",
                "evidence": [
                    {
                        "kind": "log",
                        "query": '{service_name="orders-sync"} | component="payment-webhook"',
                        "excerpt": "payment-webhook: 200 OK steady",
                        "ts": "2026-12-26T00:05:00Z",
                    }
                ],
                "reason": "Payment webhook logs show steady 200 OK responses.",
                "data_sources": {
                    "metrics": "checked",
                    "logs": "checked",
                    "traces": "unavailable",
                    "deploys": "unavailable",
                    "code": "unavailable",
                },
            },
        }

    summary = flow.run_hypothesis_tests(
        cid,
        inv["id"],
        channel_name="inc-0001-staleprices",
        alert_text="Alert: StalePrices",
        status_ts="1700000010.000100",
        runner=demo_runner,
        max_parallel=2,
    )

    assert summary["total"] == 2, summary
    assert summary["succeeded"] == 2, summary
    assert summary["failed"] == 0, summary

    # Check event log overlap between the two child runs.
    finished_events = [
        e for e in evlog.get(cid) if e.get("type") == "hypothesis_test_finished"
    ]
    assert len(finished_events) == 2, f"expected 2 finished events, got {len(finished_events)}"
    intervals = [
        (_parse_iso(e["data"]["started_at"]), _parse_iso(e["data"]["finished_at"]))
        for e in finished_events
    ]
    starts = [i[0] for i in intervals]
    ends = [i[1] for i in intervals]
    assert max(starts) - min(starts) < 1.0, f"child runs did not start together: {intervals}"
    assert max(starts) < min(ends), f"child runs did not overlap in event log: {intervals}"

    # Verify M07-01 hypotheses updates and unavailable data sources.
    updated = {
        h["id"]: h for h in store_hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv["id"])
    }
    assert updated[h1["id"]]["status"] == "confirmed"
    assert updated[h2["id"]]["status"] == "ruled_out"

    runs = store_test_runs.list_test_runs(store, DEFAULT_ORG_ID, parent_investigation_id=inv["id"])
    assert len(runs) == 2
    for run in runs:
        for src in ("traces", "deploys", "code"):
            assert run["data_sources"][src] == "unavailable", run["data_sources"]

    print("parallel_check OK: 2 child runs overlapped in the event log and updated both hypotheses.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
