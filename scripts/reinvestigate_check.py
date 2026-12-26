#!/usr/bin/env python3
"""Unlocked live check for M10-14: one Reinvestigate click on a demo incident.

Run against a running connector with `E2E_TEST_HOOKS=1` and `DATABASE_URL` set, after the incident's
first root cause message:
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e \
        /checks/reinvestigate_check.py <investigation_id> <channel_id> <user_id>
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
import uuid

import psycopg

WAIT_SECONDS = 600


def _post_hook(base: str, payload: dict) -> None:
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("E2E_TEST_TOKEN", "").strip()
    if token:
        headers["X-Cinipal-Test-Token"] = token
    req = urllib.request.Request(
        f"{base}/test/slack-action",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def _children(db_url: str, investigation_id: str) -> list[tuple]:
    with psycopg.connect(db_url) as conn:
        return conn.execute(
            """
            SELECT i.id::text,
                   (SELECT count(*) FROM events e
                    WHERE e.investigation_id = i.id AND e.type = 'root_cause_posted')
            FROM investigations i
            WHERE i.parent_investigation_id = %s AND i.thread_ts IS NULL
            """,
            (investigation_id,),
        ).fetchall()


def main() -> int:
    if len(sys.argv) < 4:
        print("usage: reinvestigate_check.py <investigation_id> <channel_id> <user_id>", file=sys.stderr)
        return 2
    inv_id, channel_id, user_id = sys.argv[1], sys.argv[2], sys.argv[3]
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        print("FAIL: DATABASE_URL is not set", file=sys.stderr)
        return 2
    base = os.environ.get("CONNECTOR_URL", "http://127.0.0.1:8070").rstrip("/")
    before = {row[0] for row in _children(db_url, inv_id)}
    click = {
        "type": "block_actions",
        "trigger_id": str(uuid.uuid4()),
        "channel": {"id": channel_id},
        "user": {"id": user_id},
        "actions": [{"action_id": "reinvestigate", "value": inv_id}],
        "container": {"channel_id": channel_id, "message_ts": "0"},
    }
    _post_hook(base, click)
    _post_hook(base, click)  # a double-click

    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        new = [row for row in _children(db_url, inv_id) if row[0] not in before]
        if len(new) > 1:
            print(f"FAIL: a double-click started {len(new)} re-runs", file=sys.stderr)
            return 1
        if new and new[0][1]:
            print(f"PASS: investigation {new[0][0]} posted a new root cause message")
            return 0
        time.sleep(5)
    print("FAIL: no new root cause message", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
