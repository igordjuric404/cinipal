"""Live check for M10-02 (not a locked test): a StalePrices alert must put the linked
runbook's full text into the investigate input.

Run with the demo stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/knowledge_retrieval_check.py

The check starts the synthetic `stale-price-import` fault, waits for the incident channel,
and reads the connector's `investigate_input` event. It does not approve a fix and always
resets the demo fault afterwards.
"""

import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, write_json  # noqa: E402
from lib.incident import EnvNotReady, prepare  # noqa: E402

LIMIT_CHANNEL = 150
LIMIT_INPUT = 90
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-knowledge-retrieval-check"


def log(msg: str) -> None:
    print(f"{datetime.now().strftime('%H:%M:%S')} {msg}", flush=True)


def main() -> int:
    report = {"problems": []}
    cid = None
    try:
        ctx = prepare(require_hooks=False)
    except EnvNotReady as e:
        print(f"environment not ready: {e}", file=sys.stderr)
        return 2
    try:
        before = set(ctx.incidents_before)
        started = time.time()
        resp = H.demo_post("/admin/fault/stale-price-import", {})
        report["fault_http"] = resp.status_code
        report["fault_answer"] = resp.text[:300]
        if resp.status_code >= 300:
            report["problems"].append(f"fault start gave HTTP {resp.status_code}")
            return 1

        def new_channel():
            for inc in H.standin_incidents():
                if inc.get("channel_id") not in before and (inc.get("channel_name") or "").startswith("inc-"):
                    return inc
            return None

        inc = H.wait_for(new_channel, LIMIT_CHANNEL, 2)
        if not inc:
            report["problems"].append(f"no incident channel {LIMIT_CHANNEL} s after the fault")
            return 1
        cid = inc["channel_id"]
        report["channel"] = cid
        report["channel_name"] = inc.get("channel_name")
        log(f"incident channel #{report['channel_name']} ({cid})")

        def input_event():
            return H.last_event(H.connector_events(cid), "investigate_input")

        event = H.wait_for(input_event, max(5, started + LIMIT_CHANNEL + LIMIT_INPUT - time.time()), 2)
        if not event:
            report["problems"].append("no investigate_input event")
            return 1
        data = event.get("data") or {}
        report["investigate_input_event"] = data
        text = data.get("linked_runbook_text") or ""
        checks = {
            "alert_rule": data.get("alert_rule") == "StalePrices",
            "path": data.get("linked_runbook_path") == "runbooks/stale-prices.md",
            "heading": "# Runbook: stale prices on orders-sync" in text,
            "fix": "rebuild_price_cache" in text,
            "front_matter": "alerts: [StalePrices]" in text,
        }
        report["checks"] = checks
        for name, good in checks.items():
            if not good:
                report["problems"].append(f"investigate input check failed: {name}")
        if report["problems"]:
            return 1
        log("OK StalePrices investigate input contains the full linked runbook")
        return 0
    except Exception as e:  # noqa: BLE001
        report["problems"].append(f"crash: {type(e).__name__}: {e}"[:400])
        return 1
    finally:
        H.reset()
        OUT.mkdir(parents=True, exist_ok=True)
        write_json(OUT / "report.json", report)


if __name__ == "__main__":
    sys.exit(main())
