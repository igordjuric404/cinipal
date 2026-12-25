"""Live/synthetic check for M07-04 causal chain (not a locked test).

Verifies that a cascading fault produces a causally consistent chain of two or
more links from origin to trigger, each citing stored evidence in the ledger,
and that the Slack root-cause message renders `A -> B -> C` with evidence refs.

Run inside the unit test image:
  docker compose -f tests/compose.yml run --rm unit python scripts/chain_check.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "connector"))

from app import causal  # noqa: E402
from app import messages as M  # noqa: E402
from app.eventlog import EventLog  # noqa: E402
from app.flow import Flow  # noqa: E402
from app.store import DEFAULT_ORG_ID, MemoryStore, ledger  # noqa: E402


def _cascading_fault_result() -> dict:
    """Two-link cascading fault: price-cache -> orders-api -> price-import."""
    return {
        "root_cause": {
            "summary": "Nightly price import emptied price-cache, causing orders-api to serve stale prices.",
            "component": "price-cache",
            "trigger_component": "price-import",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "log",
                "query": '{service_name="orders-sync"} |~ "price-import|price-cache"',
                "excerpt": "price-cache: cache reset by price-import, entries=0 generation=412",
                "ts": "2026-12-25T20:01:10.120Z",
            },
            {
                "id": "ev-2",
                "kind": "log",
                "query": '{service_name="orders-sync"} | component="orders-api"',
                "excerpt": "orders-api: serving stale price sku=SKU-2048 age_s=86405",
                "ts": "2026-12-25T20:01:14.400Z",
            },
            {
                "id": "ev-3",
                "kind": "metric",
                "query": "orders_sync_stale_price_ratio",
                "value": 0.82,
                "ts": "2026-12-25T20:02:00Z",
            },
        ],
        "symptoms": [
            {
                "component": "orders-api",
                "observed": "Price lookups served stale prices (stale ratio 0.82).",
                "evidence_refs": ["ev-2", "ev-3"],
            }
        ],
        "causal_chain": [
            {
                "from_component": "price-cache",
                "to_component": "orders-api",
                "mechanism": "Empty price-cache caused orders-api to serve stale fallback prices.",
                "evidence_refs": ["ev-2", "ev-3"],
            },
            {
                "from_component": "orders-api",
                "to_component": "price-import",
                "mechanism": "Cache reset originated from nightly price-import run.",
                "evidence_refs": ["ev-1"],
            },
        ],
        "ruled_out": [
            {
                "component": "payment-webhook",
                "why": "Background TLS noise predated the alert by hours.",
                "evidence_refs": ["ev-1"],
            }
        ],
        "hypotheses": [
            {
                "component": "price-cache",
                "statement": "Price cache emptied by nightly price import.",
                "status": "traced_downstream",
                "reason": "Reset log precedes stale price ratio spike.",
                "evidence_refs": ["ev-1", "ev-3"],
            },
            {
                "component": "payment-webhook",
                "statement": "Payment webhook errors caused stale prices.",
                "status": "ruled_out",
                "reason": "Separate background noise.",
                "evidence_refs": ["ev-1"],
            },
        ],
        "seen_before": {"count": 6, "source": "runbooks/stale-prices.md"},
        "fix": {
            "action": "rebuild_price_cache",
            "target": "price-cache",
            "params": {},
            "reason": "Rebuild price-cache from current prices.",
        },
        "confidence": "high",
    }


def main() -> int:
    store = MemoryStore()
    evlog = EventLog("/tmp/chain-check-events.jsonl", store=store)
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000002.000100"}
    client.conversations_history.return_value = {
        "messages": [{"text": "Alert: StalePrices", "user": "U-ALERT"}]
    }

    flow = Flow(client, "UBOT", "BBOT", evlog, store=store)
    body = _cascading_fault_result()
    flow.agent_turn = lambda *args, **kwargs: {"ok": True, "result": body}
    flow.run_incident("C-CHAIN-CHECK", "inc-0901-staleprices")

    inv_id = flow.investigations[("C-CHAIN-CHECK", "")]
    analyses = ledger.list_ledger_entries(store, DEFAULT_ORG_ID, inv_id, kind="analysis")
    assert len(analyses) == 1, f"expected 1 analysis ledger entry, got {len(analyses)}"
    stored = analyses[0]["payload"]["result"]

    chain = stored.get("causal_chain") or []
    assert len(chain) >= 2, f"expected >= 2 causal links, got {len(chain)}"

    recheck = causal.check_causal_consistency(
        stored, store=store, org_id=DEFAULT_ORG_ID, investigation_id=inv_id
    )
    assert recheck.ok, f"expected causal check to pass against stored ledger, got {recheck.reasons}"
    assert stored["confidence"] == "high", f"expected confidence=high, got {stored['confidence']}"

    _, blocks = M.root_cause_message(stored)
    chain_block = next(b for b in blocks if b.get("block_id") == "cinipal_root_cause_chain")
    chain_text = chain_block["text"]["text"]
    assert "price-cache -> orders-api -> price-import" in chain_text, chain_text
    assert "`ev-1`" in chain_text and "`ev-2`" in chain_text and "`ev-3`" in chain_text, chain_text

    print("OK cascading fault produced 2-link causal chain: price-cache -> orders-api -> price-import")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
