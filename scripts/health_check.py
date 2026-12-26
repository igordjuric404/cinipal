"""Report connection badges, or verify live health and a healthy test query."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true", help="Report health without running a test query.")
    args = parser.parse_args()
    base = (os.environ.get("CINIPAL_HEALTH_API_URL") or "http://web:3100").rstrip("/")
    key = os.environ.get("CINIPAL_HEALTH_API_KEY", "").strip()
    if not key:
        print("Connection health: CINIPAL_HEALTH_API_KEY must be an admin personal API key.", file=sys.stderr)
        return 2

    def call(path: str, method: str = "GET"):
        with urlopen(Request(base + path, method=method, headers={
            "Authorization": f"Bearer {key}",
        }), timeout=35) as response:
            return json.load(response)

    checked = failed = 0
    candidates = []
    try:
        for row in call("/connections")["items"]:
            connection_id = str(UUID(row["id"]))
            path = f"/connections/{connection_id}"
            badge = call(f"{path}/health")["badge"]
            if badge not in {"green", "amber", "red", "grey"}:
                raise ValueError("invalid badge")
            print(f"Connection health: {connection_id} {badge}")
            checked += 1
            failed += badge in {"red", "amber"}
            if badge == "green" and row["status"] == "healthy":
                candidates.append(path)
        print(f"Connection health: {checked} checked, {failed} failed or stale")
        if args.preflight:
            return int(bool(failed))
        if not candidates:
            print("Connection test query: no healthy connection.", file=sys.stderr)
            return 1
        result = call(f"{candidates[0]}/test-query", "POST")
        if not (
            result["status"] == "ok" and type(result["latency_ms"]) is int and result["latency_ms"] >= 0
            and type(result["row_count"]) is int and result["row_count"] >= 0 and isinstance(result["preview"], str)
        ):
            print("Connection test query: failed.", file=sys.stderr)
            return 1
        print(f"Connection test query: ok ({result['latency_ms']} ms, {result['row_count']} rows)")
        return int(bool(failed))
    except HTTPError as exc:
        print(f"Connection health: API returned HTTP {exc.code}.", file=sys.stderr)
    except (URLError, TimeoutError, ValueError, KeyError, TypeError):
        print("Connection health: could not read the API response.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
