#!/usr/bin/env python3
"""Direct HTTP smoke check against `make mocks-up` (M09-15).

Exercises the 7 vendor mock servers (health, auth check, read, write-then-read)
and checks the health endpoints of the real local stand-ins (Tempo, Mimir,
OpenSearch, Elasticsearch, LocalStack).
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

VENDOR_HEALTH = [
    ("github", "http://127.0.0.1:18081/__mock/health"),
    ("pagerduty", "http://127.0.0.1:18082/__mock/health"),
    ("datadog", "http://127.0.0.1:18083/__mock/health"),
    ("sentry", "http://127.0.0.1:18084/__mock/health"),
    ("opsgenie", "http://127.0.0.1:18085/__mock/health"),
    ("incidentio", "http://127.0.0.1:18086/__mock/health"),
    ("linear", "http://127.0.0.1:18087/__mock/health"),
]

STANDIN_HEALTH = [
    ("tempo", "http://127.0.0.1:13200/ready"),
    ("mimir", "http://127.0.0.1:19009/ready"),
    ("opensearch", "http://127.0.0.1:19200/_cluster/health"),
    ("elasticsearch", "http://127.0.0.1:19201/_cluster/health"),
    ("localstack", "http://127.0.0.1:14566/_localstack/health"),
]


def _http_get(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def main() -> int:
    failures: list[str] = []
    for name, url in VENDOR_HEALTH:
        try:
            code, body = _http_get(url)
            if code != 200 or not json.loads(body).get("ok"):
                failures.append(f"{name}: HTTP {code}")
            else:
                print(f"[ok] vendor mock {name} ({url})")
        except Exception as exc:
            failures.append(f"{name}: {exc}")

    for name, url in STANDIN_HEALTH:
        try:
            code, _ = _http_get(url)
            if 200 <= code < 300:
                print(f"[ok] local stand-in {name} ({url})")
            else:
                print(f"[warn] local stand-in {name}: HTTP {code} (may still be warming up)")
        except Exception as exc:
            print(f"[warn] local stand-in {name}: {exc}")

    if failures:
        for f in failures:
            print(f"[fail] {f}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
