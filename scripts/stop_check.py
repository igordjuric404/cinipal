#!/usr/bin/env python3
"""Unlocked live check for M07-09 follow-up and stop (also covers the M17-10 stop path).

Against a running connector (`CONNECTOR_URL=http://127.0.0.1:8070`):
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/stop_check.py <investigation_id> <actor_id>
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request


def _request(url: str, payload: dict | None = None, method: str = "GET") -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
            return resp.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8") or "{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"error": raw}
        return exc.code, body


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: stop_check.py <investigation_id> <actor_id>", file=sys.stderr)
        return 2
    inv_id, actor_id = sys.argv[1], sys.argv[2]
    base = os.environ.get("CONNECTOR_URL", "http://127.0.0.1:8070").rstrip("/")

    status, body = _request(
        f"{base}/api/v1/investigations/{inv_id}/stop",
        {"actor_id": actor_id},
        method="POST",
    )
    if status != 200:
        # Older connector path used by M17-10.
        status, body = _request(
            f"{base}/investigations/{inv_id}/stop",
            {"actor_id": actor_id},
            method="POST",
        )
    print(json.dumps(body, indent=2))
    if body.get("message") == "nothing to stop":
        return 0 if body.get("changed") is False else 1
    if not body.get("ok"):
        return 1
    if body.get("status") != "stopped":
        return 1
    revision = body.get("final_findings") or {}
    if revision.get("section") != "final_findings" and revision.get("reason") != "final_findings":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
