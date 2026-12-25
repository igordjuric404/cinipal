#!/usr/bin/env python3
"""Unlocked live check for M10-13 thumbs feedback capture on investigations.

Run against a running connector with `E2E_TEST_HOOKS=1` and `DATABASE_URL` set:
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e \
        /checks/feedback_check.py <investigation_id> <channel_id> <user_id>
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

import psycopg


def _post_hook(base: str, payload: dict) -> dict:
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
        return json.loads(resp.read().decode("utf-8"))


def _fetch_rows(db_url: str, investigation_id: str, user_id: str) -> list[tuple]:
    with psycopg.connect(db_url) as conn:
        return conn.execute(
            """
            SELECT id, org_id, investigation_id, direction, description, user_id, source, superseded_by
            FROM feedback
            WHERE investigation_id = %s AND user_id = %s
            ORDER BY created_at ASC, id ASC
            """,
            (investigation_id, user_id),
        ).fetchall()


def main() -> int:
    if len(sys.argv) < 4:
        print("usage: feedback_check.py <investigation_id> <channel_id> <user_id>", file=sys.stderr)
        return 2
    inv_id, channel_id, user_id = sys.argv[1], sys.argv[2], sys.argv[3]
    db_url = os.environ.get("DATABASE_URL", "").strip()
    if not db_url:
        print("FAIL: DATABASE_URL is not set", file=sys.stderr)
        return 2
    base = os.environ.get("CONNECTOR_URL", "http://127.0.0.1:8070").rstrip("/")
    button_value = json.dumps({"investigation_id": inv_id, "session_id": ""}, separators=(",", ":"))

    # 1. Click thumbs up.
    _post_hook(
        base,
        {
            "type": "block_actions",
            "channel": {"id": channel_id},
            "user": {"id": user_id},
            "actions": [{"action_id": "feedback_up", "value": button_value}],
            "container": {"channel_id": channel_id, "message_ts": "0"},
        },
    )
    time.sleep(0.5)
    rows = _fetch_rows(db_url, inv_id, user_id)
    if not rows or rows[-1][3] != "up" or rows[-1][7] is not None:
        print(f"FAIL: expected current thumbs-up row, got {rows!r}", file=sys.stderr)
        return 1
    up_id = rows[-1][0]

    # 2. Submit thumbs down with empty description -> must NOT overwrite the up vote.
    meta = json.dumps({"investigation_id": inv_id, "session_id": "", "channel_id": channel_id})
    _post_hook(
        base,
        {
            "type": "view_submission",
            "user": {"id": user_id},
            "view": {
                "callback_id": "feedback_modal",
                "private_metadata": meta,
                "state": {
                    "values": {
                        "feedback_description_block": {
                            "feedback_description": {"value": "   "}
                        }
                    }
                },
            },
        },
    )
    time.sleep(0.5)
    rows_after_empty = _fetch_rows(db_url, inv_id, user_id)
    if rows_after_empty[-1][0] != up_id:
        print("FAIL: empty thumbs-down description was erroneously saved", file=sys.stderr)
        return 1

    # 3. Submit thumbs down with a real description -> replaces current row and keeps up row in history.
    _post_hook(
        base,
        {
            "type": "view_submission",
            "user": {"id": user_id},
            "view": {
                "callback_id": "feedback_modal",
                "private_metadata": meta,
                "state": {
                    "values": {
                        "feedback_description_block": {
                            "feedback_description": {"value": "Live check: wrong root cause."}
                        }
                    }
                },
            },
        },
    )
    time.sleep(0.5)
    final_rows = _fetch_rows(db_url, inv_id, user_id)
    if len(final_rows) < 2:
        print(f"FAIL: expected history + current rows, got {final_rows!r}", file=sys.stderr)
        return 1
    prev, cur = final_rows[-2], final_rows[-1]
    if cur[3] != "down" or cur[4] != "Live check: wrong root cause." or cur[7] is not None:
        print(f"FAIL: unexpected current down row: {cur!r}", file=sys.stderr)
        return 1
    if prev[0] != up_id or prev[7] != cur[0]:
        print(f"FAIL: earlier up row not superseded by down row: prev={prev!r} cur={cur!r}", file=sys.stderr)
        return 1

    print(f"PASS: verified feedback up -> down replace for investigation {inv_id} (up={up_id}, down={cur[0]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
