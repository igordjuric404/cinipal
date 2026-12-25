#!/usr/bin/env python3
"""Unlocked live check: list dashboards on the local Grafana stack (M09-02)."""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    base = os.environ.get("GRAFANA_URL", "http://127.0.0.1:3000").rstrip("/")
    token = os.environ.get("GRAFANA_VIEWER_TOKEN", "")
    req = urllib.request.Request(f"{base}/api/search?type=dash-db")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            items = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"grafana_dashboards_check: unable to reach {base}: {exc}", file=sys.stderr)
        return 2
    print(f"found {len(items)} dashboard(s) at {base}")
    for item in items:
        print(f"  - {item.get('uid')}: {item.get('title')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
