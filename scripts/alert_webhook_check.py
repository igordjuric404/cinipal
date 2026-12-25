#!/usr/bin/env python3
"""Live check for M05-01 generic alert webhook ingestion against the running control service.

Run with the stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/alert_webhook_check.py

Verifies bearer auth, query token auth, 401 on missing/wrong token, 422 on missing required
template fields, and duplicate delivery deduplication against the running control service.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import psycopg

from app.store import DEFAULT_ORG_ID, PostgresStore, migrate
from control.ingest.store import PostgresAlertStore, generate_ingest_token, hash_ingest_token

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


def _post_json(url: str, body: dict, *, headers: dict[str, str] | None = None) -> tuple[int, str]:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


def main() -> int:
    if not _control_ready():
        print(f"Environment not ready: {CONTROL_URL}/healthz is not answering.", file=sys.stderr)
        return 2

    db_url = _database_url()
    migrate.apply_migrations(db_url)
    pg_store = PostgresStore(db_url)
    alert_store = PostgresAlertStore(pg_store)

    run_tag = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    token = generate_ingest_token()
    conn = alert_store.create_connection(
        DEFAULT_ORG_ID,
        name=f"alert-webhook-check-{run_tag}",
        kind="generic",
        token_hash=hash_ingest_token(token),
    )
    base_url = f"{CONTROL_URL}/hooks/alerts/{conn.id}"

    try:
        # 1. Bearer auth accepted (200)
        p1 = {
            "id": f"bearer-{run_tag}",
            "fingerprint": f"fp-bearer-{run_tag}",
            "time": "2026-12-25T16:00:00Z",
            "action": "fire",
            "labels": {"alertname": "WebhookCheck"},
        }
        status, text = _post_json(base_url, p1, headers={"Authorization": f"Bearer {token}"})
        assert status == 200, f"expected 200 for bearer auth, got {status}: {text}"
        body = json.loads(text)
        assert body["stored"] == 1 and body["duplicates"] == 0, body
        print("OK bearer auth accepted (200)")

        # 2. Query token auth accepted (200)
        p2 = {
            "id": f"query-{run_tag}",
            "fingerprint": f"fp-query-{run_tag}",
            "time": "2026-12-25T16:01:00Z",
            "action": "warn",
            "labels": {"alertname": "WebhookCheckWarn"},
        }
        status, text = _post_json(f"{base_url}?token={urllib.parse.quote(token, safe='')}", p2)
        assert status == 200, f"expected 200 for query auth, got {status}: {text}"
        assert json.loads(text)["stored"] == 1
        print("OK query token auth accepted (200)")

        # 3. Missing and wrong token -> 401 with empty body
        status, text = _post_json(base_url, p1)
        assert status == 401 and text == "", f"expected 401 empty body for missing token, got {status}: {text!r}"
        status, text = _post_json(base_url, p1, headers={"Authorization": "Bearer wrong-token"})
        assert status == 401 and text == "", f"expected 401 empty body for wrong token, got {status}: {text!r}"
        print("OK missing and wrong token rejected (401, empty body)")

        # 4. Missing required template field -> 422 naming missing field
        status, text = _post_json(
            base_url,
            {"time": "2026-12-25T16:02:00Z", "action": "fire"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert status == 422, f"expected 422 for missing id, got {status}: {text}"
        err_body = json.loads(text)
        assert "id" in err_body.get("missing_fields", []), err_body
        print("OK missing required field rejected (422)")

        # 5. Duplicate delivery stores no second row
        status, text = _post_json(base_url, p1, headers={"Authorization": f"Bearer {token}"})
        assert status == 200, f"expected 200 for duplicate delivery, got {status}: {text}"
        dup_body = json.loads(text)
        assert dup_body["stored"] == 0 and dup_body["duplicates"] == 1, dup_body

        rows = alert_store.list_alerts(DEFAULT_ORG_ID, connection_id=conn.id)
        assert len(rows) == 2, f"expected 2 stored alert rows, got {len(rows)}"
        print("OK duplicate delivery stored no second row")
    finally:
        with psycopg.connect(db_url) as pg:
            pg.execute("DELETE FROM alerts WHERE connection_id = %s", (conn.id,))
            pg.execute("DELETE FROM alert_connections WHERE id = %s", (conn.id,))

    print("ALERT_WEBHOOK_CHECK_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
