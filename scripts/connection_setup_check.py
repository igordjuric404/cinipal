#!/usr/bin/env python3
"""Live check for M05-02 webhook setup: create, test, rotate, and auto-join against control.

Run with the stack up (test workspace only):
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/connection_setup_check.py

Requires an admin API key in CINIPAL_ADMIN_API_KEY (or seeds one against Postgres when DATABASE_URL
is reachable). Set TEST_SLACK_CHANNEL_ID to also exercise POST /hooks/channels/{id} against a
test Slack workspace channel.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from app.store import DEFAULT_ORG_ID, PostgresStore, migrate
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.store import ApiKey, PostgresAuthStore

CONTROL_URL = os.environ.get("CINIPAL_CONTROL_URL", "http://web:3100").rstrip("/")


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def _control_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{CONTROL_URL}/healthz", timeout=5) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _request(
    method: str,
    url: str,
    *,
    body: dict | str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    req_headers: dict[str, str] = {}
    data: bytes | None = None
    if body is not None:
        req_headers["Content-Type"] = "application/json"
        data = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


def _resolve_admin_key() -> str:
    env_key = os.environ.get("CINIPAL_ADMIN_API_KEY", "").strip()
    if env_key:
        return env_key
    db_url = _database_url()
    migrate.apply_migrations(db_url)
    pg_store = PostgresStore(db_url)
    auth_store = PostgresAuthStore(pg_store)
    now = datetime.now(timezone.utc)
    user = auth_store.upsert_oidc_user(
        DEFAULT_ORG_ID,
        "https://idp.cinipal.test",
        f"setup-check-{uuid.uuid4().hex[:8]}",
        f"setup-check-{uuid.uuid4().hex[:6]}@cinipal.test",
    )
    auth_store.set_user_role(DEFAULT_ORG_ID, user.id, "admin")
    plain = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=DEFAULT_ORG_ID,
            kind="personal",
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=now,
        )
    )
    return plain


def main() -> int:
    if not _control_ready():
        print(f"Environment not ready: {CONTROL_URL}/healthz is not answering.", file=sys.stderr)
        return 2

    admin_key = _resolve_admin_key()
    admin_headers = {"Authorization": f"Bearer {admin_key}"}
    run_tag = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"

    # 1. Create alert connection -> token shown once.
    status, text = _request(
        "POST",
        f"{CONTROL_URL}/api/v1/alert-connections",
        headers=admin_headers,
        body={"name": f"setup-check-{run_tag}", "kind": "generic"},
    )
    if status != 201:
        print(f"FAIL create: expected 201, got {status}: {text}", file=sys.stderr)
        return 1
    created = json.loads(text)
    cid = created["id"]
    token_1 = created["token"]

    # 2. Second read must not include token.
    status, text = _request("GET", f"{CONTROL_URL}/api/v1/alert-connections/{cid}", headers=admin_headers)
    if status != 200 or "token" in json.loads(text):
        print(f"FAIL read: token leaked or unexpected status {status}", file=sys.stderr)
        return 1

    # 3. Health check: missing `time`, invalid JSON, then valid payload.
    status, text = _request(
        "POST",
        f"{CONTROL_URL}/api/v1/alert-connections/{cid}/test",
        headers=admin_headers,
        body={"id": "hc-1", "action": "fire"},
    )
    hc_missing = json.loads(text)
    if status != 200 or hc_missing.get("ok") is not False or "time" not in hc_missing.get("missing_fields", []):
        print(f"FAIL health check missing time: {status} {text}", file=sys.stderr)
        return 1

    status, text = _request(
        "POST",
        f"{CONTROL_URL}/api/v1/alert-connections/{cid}/test",
        headers=admin_headers,
        body="{not json",
    )
    hc_bad = json.loads(text)
    if status != 200 or hc_bad.get("ok") is not False:
        print(f"FAIL health check invalid JSON: {status} {text}", file=sys.stderr)
        return 1

    status, text = _request(
        "POST",
        f"{CONTROL_URL}/api/v1/alert-connections/{cid}/test",
        headers=admin_headers,
        body={"id": "hc-2", "time": "2026-12-25T10:00:00Z", "action": "fire"},
    )
    if status != 200 or json.loads(text).get("ok") is not True:
        print(f"FAIL health check valid: {status} {text}", file=sys.stderr)
        return 1

    # 4. Rotate token -> old token fails with 401, new token succeeds.
    status, text = _request(
        "POST",
        f"{CONTROL_URL}/api/v1/alert-connections/{cid}/rotate-token",
        headers=admin_headers,
    )
    if status != 200:
        print(f"FAIL rotate: expected 200, got {status}: {text}", file=sys.stderr)
        return 1
    token_2 = json.loads(text)["token"]

    old_status, _ = _request(
        "POST",
        f"{CONTROL_URL}/hooks/alerts/{cid}",
        headers={"Authorization": f"Bearer {token_1}"},
        body={"id": f"rot-old-{run_tag}", "time": "2026-12-25T10:01:00Z", "action": "fire"},
    )
    if old_status != 401:
        print(f"FAIL rotate old token: expected 401, got {old_status}", file=sys.stderr)
        return 1

    new_status, new_text = _request(
        "POST",
        f"{CONTROL_URL}/hooks/alerts/{cid}",
        headers={"Authorization": f"Bearer {token_2}"},
        body={"id": f"rot-new-{run_tag}", "time": "2026-12-25T10:02:00Z", "action": "fire"},
    )
    if new_status != 200:
        print(f"FAIL rotate new token: expected 200, got {new_status}: {new_text}", file=sys.stderr)
        return 1

    # 5. Auto-join webhook check (bad token 401; real join if TEST_SLACK_CHANNEL_ID is set).
    bad_join, _ = _request(
        "POST",
        f"{CONTROL_URL}/hooks/channels/{cid}",
        headers={"Authorization": "Bearer invalid-token"},
        body={"channelId": "C00000000", "channelType": "public"},
    )
    if bad_join != 401:
        print(f"FAIL auto-join bad token: expected 401, got {bad_join}", file=sys.stderr)
        return 1

    test_channel = os.environ.get("TEST_SLACK_CHANNEL_ID", "").strip()
    if test_channel:
        join_status, join_text = _request(
            "POST",
            f"{CONTROL_URL}/hooks/channels/{cid}",
            headers={"Authorization": f"Bearer {token_2}"},
            body={"channelId": test_channel, "channelType": "public"},
        )
        if join_status not in (200, 409):
            print(f"FAIL auto-join channel: unexpected {join_status}: {join_text}", file=sys.stderr)
            return 1

    print(f"PASS connection_setup_check ({cid})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
