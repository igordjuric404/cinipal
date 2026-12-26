#!/usr/bin/env python3
"""Unlocked live check for M10-11: a postmortem mention after a finished demo incident.

Needs `make up`, a finished incident whose channel is resolved, and a model. Run with:
  docker compose run --rm --no-deps -v "$PWD/scripts:/checks:ro" connector \
    python /checks/postmortem_trigger_check.py <channel id>
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.getcwd())

from app import postmortem  # noqa: E402
from app.store import DEFAULT_ORG_ID, PostgresStore, events  # noqa: E402


def main() -> int:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url or len(sys.argv) < 2:
        print("usage: postmortem_trigger_check.py <channel id>; needs DATABASE_URL", file=sys.stderr)
        return 2
    cid = sys.argv[1]
    store = PostgresStore(url)
    rows = events.list_events(store, DEFAULT_ORG_ID, incident_id=cid)
    if not postmortem.agreed(rows):
        print("postmortem_trigger_check: FAIL: agreement signal is not true", file=sys.stderr)
        return 1
    if not postmortem.is_request("postmortem focus on the cache"):
        print("postmortem_trigger_check: FAIL: mention routing missed the postmortem keyword", file=sys.stderr)
        return 1
    print(f"postmortem_trigger_check: agreed ({postmortem.agreement_reason(rows)})")
    print("postmortem_trigger_check: mention after resolution is a postmortem request")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
