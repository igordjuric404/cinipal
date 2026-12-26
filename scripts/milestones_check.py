"""Start one test incident and check report revisions against report updates.

With the isolated test Slack stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/milestones_check.py
"""

import os
import sys
import time

import psycopg

sys.path.insert(0, "/app/e2e")

from lib.incident import EnvNotReady, prepare, reset, start_fault, wait_block, wait_new_channel  # noqa: E402


def _db_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    host = os.environ.get("POSTGRES_HOST", "postgres")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


def main() -> int:
    try:
        ctx = prepare(require_hooks=False)
    except EnvNotReady as exc:
        print(f"environment not ready: {exc}")
        return 2

    try:
        since = time.time()
        response = start_fault("stale-price-import")
        if response["_http_status"] >= 300:
            print(f"FAIL: fault request returned HTTP {response['_http_status']}")
            return 1
        channel = wait_new_channel(ctx, since, 150)
        if not channel:
            print("FAIL: no incident channel")
            return 1
        report = wait_block(ctx, channel["id"], "cinipal_root_cause", 540)
        if not report:
            print("FAIL: no posted root-cause report")
            return 1

        deadline = time.monotonic() + 30
        inv_id = None
        revisions = []
        while time.monotonic() < deadline:
            with psycopg.connect(_db_url()) as conn:
                row = conn.execute(
                    """
                    SELECT id::text FROM investigations
                    WHERE slack_channel_id = %s
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (channel["id"],),
                ).fetchone()
                if row:
                    inv_id = row[0]
                    revisions = conn.execute(
                        """
                        SELECT version, reason FROM report_revisions
                        WHERE investigation_id = %s
                        ORDER BY version ASC
                        """,
                        (inv_id,),
                    ).fetchall()
                    if revisions:
                        break
            time.sleep(1)

        if not inv_id:
            print("FAIL: no investigation row for the incident channel")
            return 1
        if len(revisions) < 1:
            print("FAIL: no report_revisions rows after the report was posted")
            return 1
        versions = [row[0] for row in revisions]
        if versions != list(range(1, len(versions) + 1)):
            print(f"FAIL: revision versions are not contiguous: {versions}")
            return 1
        # A posted report is at least the initial snapshot; the verifier may add another.
        report_updates = 1 + (1 if any(reason == "verified" for _version, reason in revisions) else 0)
        if len(revisions) < report_updates:
            print(f"FAIL: {len(revisions)} revisions for {report_updates} report updates")
            return 1
        print(f"PASS: {channel['id']} stored {len(revisions)} report revisions")
        return 0
    finally:
        reset()


if __name__ == "__main__":
    sys.exit(main())
