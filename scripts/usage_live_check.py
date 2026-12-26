"""Live check for M12-03 usage ledger and per-turn token capture. Not a locked test.

Run via the scripts mount described in CLAUDE.md, with the stack up:
  docker compose run --rm -e CINIPAL_CONNECTOR_SERVICE_KEY -v "$PWD/scripts:/checks:ro" e2e /checks/usage_live_check.py

Triggers one incident on orders-sync, waits for the investigation channel to finish
its investigate turn, and checks GET /runs/<channel_id>/usage on the connector for a
usage_events row with non-null tokens.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

ORDERS_SYNC_URL = os.environ.get("ORDERS_SYNC_URL", "http://orders-sync:8080")
STANDIN_URL = os.environ.get("STANDIN_URL", "http://standin:8090")
CONNECTOR_URL = os.environ.get("CONNECTOR_URL", "http://connector:8070")
SCENARIO = os.environ.get("SCENARIO", "stale-price-import")
CHANNEL_TIMEOUT_S = int(os.environ.get("USAGE_CHECK_CHANNEL_TIMEOUT", "150"))
TURN_TIMEOUT_S = int(os.environ.get("USAGE_CHECK_TURN_TIMEOUT", "360"))


def _get_json(url: str, *, service_key: str = "") -> tuple[int, dict | list | None]:
    headers = {"Authorization": f"Bearer {service_key}"} if service_key else {}
    req = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, None


def _post_json(url: str, payload: dict | None = None) -> int:
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST", headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status


def _incident_channels() -> set[str]:
    status, data = _get_json(f"{STANDIN_URL}/incidents")
    if status != 200 or not isinstance(data, list):
        return set()
    return {str(item.get("channel_id")) for item in data if item.get("channel_id")}


def main() -> int:
    service_key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if not service_key:
        print("CINIPAL_CONNECTOR_SERVICE_KEY is required", file=sys.stderr)
        return 2
    before = _incident_channels()
    print(f"Triggering fault scenario={SCENARIO} on {ORDERS_SYNC_URL}", flush=True)
    status = _post_json(f"{ORDERS_SYNC_URL}/admin/fault/{SCENARIO}", {})
    if not 200 <= status < 300:
        print(f"FAIL: fault trigger returned HTTP {status}", file=sys.stderr)
        return 1

    channel_id = None
    deadline = time.time() + CHANNEL_TIMEOUT_S
    while time.time() < deadline:
        new_channels = _incident_channels() - before
        if new_channels:
            channel_id = sorted(new_channels)[0]
            break
        time.sleep(2)

    if not channel_id:
        print(f"FAIL: no incident channel opened within {CHANNEL_TIMEOUT_S}s", file=sys.stderr)
        return 1
    print(f"Incident channel opened: {channel_id}", flush=True)

    usage_deadline = time.time() + TURN_TIMEOUT_S
    last_summary = None
    while time.time() < usage_deadline:
        code, body = _get_json(f"{CONNECTOR_URL}/runs/{channel_id}/usage", service_key=service_key)
        if code == 200 and isinstance(body, dict) and body.get("events"):
            last_summary = body
            if body.get("status") != "running":
                break
        time.sleep(3)

    if not last_summary or not last_summary.get("events"):
        print(f"FAIL: no usage_events row found for {channel_id}", file=sys.stderr)
        return 1

    row = last_summary["events"][0]
    if row.get("input_tokens") is None or row.get("output_tokens") is None:
        print(f"FAIL: tokens are null in usage row: {row}", file=sys.stderr)
        return 1

    print(
        f"OK usage row recorded for {channel_id}: action={row['billable_action']} "
        f"status={row['status']} input_tokens={row['input_tokens']} "
        f"output_tokens={row['output_tokens']} cost_basis={row['cost_basis']} "
        f"cost_usd={row['cost_usd']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
