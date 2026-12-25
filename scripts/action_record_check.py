#!/usr/bin/env python3
"""Unlocked live verification for M12-01 action audit records and Action History.

Run after `make incident` and approving a fix in the test Slack workspace:
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/action_record_check.py
"""

from __future__ import annotations

import os
import sys

import psycopg


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("FAIL: DATABASE_URL is not set", file=sys.stderr)
        return 2

    with psycopg.connect(url) as conn:
        rows = conn.execute(
            """
            SELECT event_id, time, category, activity_type, actor, action_id, proposal_id,
                   requester_id, approver_id, policy_applied, origin, alert_id,
                   tool, permission, credential_used, outcome, investigation_id
              FROM audit_events
             WHERE category = 'action' AND proposal_id IS NOT NULL
             ORDER BY time DESC
             LIMIT 20
            """
        ).fetchall()

    if not rows:
        print("FAIL: no action audit rows found in audit_events", file=sys.stderr)
        return 1

    approved = [r for r in rows if r[3] == "action_approved"]
    if not approved:
        print("FAIL: no action_approved row found", file=sys.stderr)
        return 1

    latest = approved[0]
    missing = [
        name
        for name, val in (
            ("event_id", latest[0]),
            ("time", latest[1]),
            ("actor", latest[4]),
            ("proposal_id", latest[6]),
            ("requester_id", latest[7]),
            ("approver_id", latest[8]),
            ("policy_applied", latest[9]),
            ("origin", latest[10]),
            ("tool", latest[12]),
            ("permission", latest[13]),
        )
        if not val
    ]
    if missing:
        print(f"FAIL: action_approved row missing fields: {missing}", file=sys.stderr)
        return 1

    print(
        f"PASS: verified action audit record for proposal {latest[6]} "
        f"(requester={latest[7]}, approver={latest[8]}, policy={latest[9]}, origin={latest[10]})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
