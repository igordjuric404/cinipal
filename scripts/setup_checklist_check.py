#!/usr/bin/env python3
"""Live check for M10-15 (not locked): connection health and the setup-checklist decision.

Run with the demo stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/setup_checklist_check.py

The check creates one synthetic connection row, keeps the real Slack/client path untouched,
and removes only the rows it created before it exits.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
CONNECTOR_IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")
CONNECTOR_URL = os.environ.get("CONNECTOR_URL", "http://connector:8070").rstrip("/")


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def _connector_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{CONNECTOR_URL}/healthz", timeout=5) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
        return False


CHECK_CODE = r"""
import json
import os
import urllib.request
import psycopg

from app import setup_checklist as S
from app.store import PostgresStore
from connectors.store import PostgresConnectionStore

ORG = "00000000-0000-4000-8000-000000000001"
run_tag = os.environ["CHECK_RUN_TAG"]
db_url = os.environ["DATABASE_URL"]
connector_url = os.environ["CONNECTOR_URL"].rstrip("/")
store = PostgresStore(db_url)
connections = PostgresConnectionStore(db_url)
name = f"setup-check-{run_tag}"
token = "xoxb-setup-check-secret-token"
row = None
old_state = None

try:
    with psycopg.connect(db_url) as conn:
        old = conn.execute("SELECT state, closed_at FROM setup_checklist WHERE org_id = %s", (ORG,)).fetchone()
        old_state = tuple(old) if old else None
        conn.execute(
            "INSERT INTO setup_checklist (org_id, state, closed_at) VALUES (%s, 'open', NULL) "
            "ON CONFLICT (org_id) DO UPDATE SET state = 'open', closed_at = NULL, updated_at = now()",
            (ORG,),
        )
        conn.commit()
    row = connections.create_connection(ORG, name, "orders-sync", (), {"base_url": "http://orders-sync:8080"})
    connections.record_health(
        ORG,
        row.id,
        ok=False,
        detail_redacted=f"remote rejected {token}",
        latency_ms=4,
        status="unhealthy",
    )
    open_decision = S.refresh_checklist(
        store,
        ORG,
        connection_store=connections,
        required=("orders-sync",),
        indexing_complete=True,
    )
    assert open_decision["open"] is True, open_decision
    assert open_decision["missing"][0]["integration"] == "orders-sync"
    assert open_decision["missing"][0]["status"] == "needs_attention"
    print("OK disconnected integration keeps the checklist open")

    with urllib.request.urlopen(connector_url + "/healthz?detail=connections", timeout=5) as response:
        health = json.loads(response.read().decode())
    assert "orders-sync" in health["connections"], health
    assert health["connections"]["orders-sync"]["needs_attention"] >= 1, health
    rendered = json.dumps(health)
    assert token not in rendered
    assert "[redacted]" in rendered
    print("OK /healthz?detail=connections counts needs-attention and redacts detail")

    connections.record_health(ORG, row.id, ok=True, detail_redacted="ok", latency_ms=3, status="healthy")
    closed_decision = S.refresh_checklist(
        store,
        ORG,
        connection_store=connections,
        required=("orders-sync",),
        indexing_complete=True,
    )
    assert closed_decision["state"] == "closed", closed_decision
    assert closed_decision["open"] is False
    print("OK connected integration plus finished indexing closes the checklist")
    print("SETUP_CHECKLIST_CHECK_OK")
finally:
    if row is not None:
        with psycopg.connect(db_url) as conn:
            conn.execute("DELETE FROM connection_health WHERE connection_id = %s", (row.id,))
            conn.execute("DELETE FROM connections WHERE id = %s", (row.id,))
            conn.commit()
    with psycopg.connect(db_url) as conn:
        if old_state is None:
            conn.execute("DELETE FROM setup_checklist WHERE org_id = %s", (ORG,))
        else:
            conn.execute(
                "UPDATE setup_checklist SET state = %s, closed_at = %s, updated_at = now() WHERE org_id = %s",
                (old_state[0], old_state[1], ORG),
            )
        conn.commit()
"""


def main() -> int:
    if not _connector_ready():
        print(f"Environment not ready: {CONNECTOR_URL}/healthz is not answering.", file=sys.stderr)
        return 2
    inspect = subprocess.run(["docker", "image", "inspect", CONNECTOR_IMAGE], capture_output=True)
    if inspect.returncode != 0:
        print(f"Environment not ready: image {CONNECTOR_IMAGE} does not exist; run make build.", file=sys.stderr)
        return 2

    run_tag = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    cmd = [
        "docker", "run", "--rm", "-i",
        "--network", NETWORK,
        "-e", f"DATABASE_URL={_database_url()}",
        "-e", f"CHECK_RUN_TAG={run_tag}",
        "-e", f"CONNECTOR_URL={CONNECTOR_URL}",
        CONNECTOR_IMAGE,
        "python", "-",
    ]
    proc = subprocess.run(cmd, input=CHECK_CODE, text=True, capture_output=True)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.returncode != 0 or "SETUP_CHECKLIST_CHECK_OK" not in proc.stdout:
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        print("FAIL setup checklist live check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
