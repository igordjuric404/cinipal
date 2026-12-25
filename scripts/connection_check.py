#!/usr/bin/env python3
"""Live check for M02-03 connection save, verification, health and destinations.

Run with the demo stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/connection_check.py

Uses one synthetic org and one synthetic credential against the demo orders-sync service.
It leaves only synthetic rows, like the other state checks; no real integration is touched.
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
WEB_IMAGE = os.environ.get("WEB_IMAGE", "cinipal-web:latest")
ORDERS_SYNC_URL = os.environ.get("ORDERS_SYNC_URL", "http://orders-sync:8080")
# The URL used inside the nested control-plane container. It differs when this script is
# smoke-run from the host, where the demo port is localhost but the container needs the service name.
ORDERS_SYNC_INTERNAL_URL = os.environ.get("ORDERS_SYNC_INTERNAL_URL", ORDERS_SYNC_URL)


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def _orders_sync_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{ORDERS_SYNC_URL}/healthz", timeout=5) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


CHECK_CODE = r"""
import os
import shutil
import tempfile
import uuid
from pathlib import Path

import psycopg

from app.store import PostgresStore, migrate
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.service import ConnectionService
from connectors.store import DestinationNotApprovedError, PostgresConnectionStore
from secrets_store import SecretStore

run_tag = os.environ["CHECK_RUN_TAG"]
db_url = os.environ["DATABASE_URL"]
orders_sync_url = os.environ["ORDERS_SYNC_URL"].rstrip("/")

# This check needs only the connection chain (M01/M02-01/M02-02/M02-03). Applying the
# targeted subset keeps it independent of later-epic migration repair states in a dev database.
with tempfile.TemporaryDirectory() as tmp:
    source = Path("/opt/cinipal/migrations")
    selected = Path(tmp)
    for name in (
        "0001_initial_state_store.sql",
        "0201_tool_registry.sql",
        "0202_secret_store.sql",
        "0203_connections.sql",
        "0204_secret_names.sql",
    ):
        shutil.copyfile(source / name, selected / name)
    applied = migrate.apply_migrations(db_url, selected)
print(f"OK connection migrations applied/already present (new: {len(applied)})")

org_id = str(uuid.uuid4())
with psycopg.connect(db_url) as conn:
    conn.execute(
        "INSERT INTO orgs (id, org_id, name) VALUES (%s, %s, %s)",
        (org_id, org_id, f"connection-check-{run_tag}"),
    )
pg_store = PostgresStore(db_url)
connections = PostgresConnectionStore(db_url)
with tempfile.TemporaryDirectory() as kek_tmp:
    crypto = EnvelopeCrypto(LocalFileKekProvider(Path(kek_tmp) / "check.kek"), pg_store)
    secrets = SecretStore(crypto, pg_store)
    service = ConnectionService(connections, secrets)

    secret = f"synthetic-connection-check-{run_tag}"
    name = f"orders-sync-check-{run_tag}"
    result = service.save(
        org_id,
        name=name,
        plugin_id="orders-sync",
        environments=["demo"],
        config={"base_url": orders_sync_url, "timeout_s": 5},
        credentials={"read": secret},
    )
    assert result.ok, result.error
    row = connections.get_connection(result.connection.id, org_id=org_id)
    assert row.status == "healthy", row
    assert row.last_health_at is not None
    assert row.environments == ("demo",)
    assert row.write_enabled is False
    health = connections.latest_health(org_id, row.id)
    assert health is not None and health.ok and health.latency_ms >= 0
    print(f"OK save verified healthy connection {row.id} with health row {health.id}")

    active = secrets.active_secret(row.id, "read", org=org_id)
    assert active is not None
    assert secrets.get_for_use(active.id, "tool_server").decode() == secret
    with psycopg.connect(db_url) as conn:
        ciphertext = conn.execute(
            "SELECT ciphertext FROM secrets WHERE id = %s", (active.id,)
        ).fetchone()[0]
    assert secret.encode() not in bytes(ciphertext)
    print("OK credential round-trips for the tool server and is ciphertext at rest")

admin_id = str(uuid.uuid4())
connections.add_destination(
    org_id,
    row.id,
    host="orders-sync",
    port=8080,
    scheme="http",
    approved_by=admin_id,
)
connections.require_destination(org_id, row.id, orders_sync_url)
try:
    connections.require_destination(org_id, row.id, "http://lgtm:3100")
    raise AssertionError("unapproved destination was not refused")
except DestinationNotApprovedError:
    pass
print("OK admin-approved destination allowed and unapproved host refused")
print("CONNECTION_CHECK_OK")
"""


def main() -> int:
    if not _orders_sync_ready():
        print(f"Environment not ready: {ORDERS_SYNC_URL}/healthz is not answering.", file=sys.stderr)
        return 2
    inspect = subprocess.run(["docker", "image", "inspect", WEB_IMAGE], capture_output=True)
    if inspect.returncode != 0:
        print(f"Environment not ready: image {WEB_IMAGE} does not exist; run make build.", file=sys.stderr)
        return 2

    run_tag = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    cmd = [
        "docker", "run", "--rm", "-i",
        "--network", NETWORK,
        "-e", f"DATABASE_URL={_database_url()}",
        "-e", f"CHECK_RUN_TAG={run_tag}",
        "-e", f"ORDERS_SYNC_URL={ORDERS_SYNC_INTERNAL_URL}",
        WEB_IMAGE,
        "python", "-",
    ]
    proc = subprocess.run(cmd, input=CHECK_CODE, text=True, capture_output=True)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.returncode != 0 or "CONNECTION_CHECK_OK" not in proc.stdout:
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        print("FAIL connection live check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
