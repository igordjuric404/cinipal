#!/usr/bin/env python3
"""Unlocked live check for M13-05 self-assessment endpoint (`GET /assessments`)."""

from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    base = os.environ.get("CONNECTOR_URL", "http://127.0.0.1:8070").rstrip("/")
    since = sys.argv[1] if len(sys.argv) > 1 else ""
    url = f"{base}/assessments" + (f"?since={since}" if since else "")
    with urllib.request.urlopen(url, timeout=10) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    print(f"assessments returned: {len(rows)}")
    return 0 if isinstance(rows, list) else 1


if __name__ == "__main__":
    raise SystemExit(main())
