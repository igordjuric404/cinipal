#!/usr/bin/env python3
"""Unlocked live check for M17-10 sandbox stop and resume.

Run by the owner against a running connector (`CONNECTOR_URL=http://127.0.0.1:8070`):
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/stop_check.py <investigation_id> <actor_id>
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: stop_check.py <investigation_id> <actor_id>", file=sys.stderr)
        return 2
    inv_id, actor_id = sys.argv[1], sys.argv[2]
    base = os.environ.get("CONNECTOR_URL", "http://127.0.0.1:8070").rstrip("/")
    req = urllib.request.Request(
        f"{base}/investigations/{inv_id}/stop",
        data=json.dumps({"actor_id": actor_id}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    print(json.dumps(body, indent=2))
    return 0 if body.get("ok") and body.get("end_reason") == "stopped_by_user" else 1


if __name__ == "__main__":
    raise SystemExit(main())
