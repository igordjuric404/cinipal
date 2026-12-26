"""Start one test incident and check the report posted to Slack.

With the isolated test Slack stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/report_check.py
"""

import sys
import time

sys.path.insert(0, "/app/e2e")

from lib.incident import EnvNotReady, prepare, reset, start_fault, wait_block, wait_new_channel  # noqa: E402


def main() -> int:
    try:
        ctx = prepare(require_hooks=False)
    except EnvNotReady as exc:
        print(f"environment not ready: {exc}")
        return 2

    try:
        since = time.time()
        response = start_fault("stale-price-import")
        if response["_http_status"] >= 300:
            print(f"FAIL: fault request returned HTTP {response['_http_status']}")
            return 1
        channel = wait_new_channel(ctx, since, 150)
        if not channel:
            print("FAIL: no incident channel")
            return 1
        report = wait_block(ctx, channel["id"], "cinipal_root_cause", 540)
        if not report:
            print("FAIL: no posted root-cause report")
            return 1
        blocks = {block.get("block_id"): block for block in report["blocks"]}
        suffixes = {"scope", "impact", "anomalies", "timeline", "hypotheses", "missing_or_contradictory"}
        missing = sorted(key for key in suffixes if not blocks.get(f"cinipal_root_cause_{key}", {}).get("text"))
        if missing:
            print(f"FAIL: missing report sections: {', '.join(missing)}")
            return 1
        explanation = blocks.get("cinipal_root_cause_confidence_explanation", {})
        if not any(
            item.get("text") == "Confidence reflects how complete the data is, not certainty."
            for item in explanation.get("elements", [])
        ):
            print("FAIL: missing confidence explanation")
            return 1
        print(f"PASS: {channel['id']} posted all six report sections and the confidence explanation")
        return 0
    finally:
        reset()


if __name__ == "__main__":
    sys.exit(main())
