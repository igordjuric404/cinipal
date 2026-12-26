#!/usr/bin/env python3
"""Optional live PagerDuty check (M08-08). Needs PAGERDUTY_TOKEN; never commit tokens.

Run:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/paging_check.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("PAGERDUTY_BASE_URL", "https://api.pagerduty.com").rstrip("/")
TOKEN = os.environ.get("PAGERDUTY_TOKEN", "").strip()
SERVICE_ID = os.environ.get("PAGERDUTY_SERVICE_ID", "").strip()


def _get(path: str) -> tuple[int, dict]:
    request = urllib.request.Request(
        f"{BASE}{path}",
        headers={
            "Authorization": f"Token token={TOKEN}",
            "Accept": "application/vnd.pagerduty+json;version=2",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        return int(exc.code), {}


def main() -> int:
    if not TOKEN:
        print("PAGERDUTY_TOKEN is empty; skip live paging check", flush=True)
        return 2
    status, services = _get("/services")
    if status != 200:
        print(f"connection test failed: services probe {status}", flush=True)
        return 1
    ids = {str(item.get("id")) for item in services.get("services") or []}
    if SERVICE_ID and SERVICE_ID not in ids:
        print(f"configured service {SERVICE_ID} is not visible", flush=True)
        return 1
    oncall_status, oncalls = _get("/oncalls")
    if oncall_status != 200 or not (oncalls.get("oncalls") or []):
        print("no current primary on-call", flush=True)
        return 1
    user = ((oncalls.get("oncalls") or [{}])[0].get("user") or {})
    print(f"ok on_call={user.get('id')}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
