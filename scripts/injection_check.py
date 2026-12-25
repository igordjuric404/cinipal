#!/usr/bin/env python3
"""Live check for M02-04 credential injection against Postgres.

Run with the demo stack up (`make build` first, so the connector image is current):
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/injection_check.py

Stores synthetic secrets on a synthetic connection and checks what a stub HTTP server receives.
It leaves only synthetic rows, like the other state checks.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


CHECK_CODE = r"""
import json
import os
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

from app.outbound import OutboundClient
from app.store import PostgresStore, create_org, migrate
from app.store import audit as store_audit
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.base import ToolDef
from connectors.store import PostgresConnectionStore
from secrets_store import CallerNotAllowedError, SecretStore
from tools.executor import ActionExecutor, ActionNotSentError
from tools.inject import InjectionError, resolve_read_headers

tag = os.environ["CHECK_RUN_TAG"]
db_url = os.environ["DATABASE_URL"]
migrate.apply_migrations(db_url)
store = PostgresStore(db_url)
org_id = create_org(store, f"injection-check-{tag}")["org_id"]
received = []


class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        received.append(dict(self.headers.items()))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}"

connection = PostgresConnectionStore(db_url).create_connection(
    org_id, f"injection-check-{tag}", "injection-stub", (), {"base_url": url})
read_value, write_value = f"synthetic-read-{tag}", f"synthetic-write-{tag}"
client = OutboundClient(store, org_id)

with tempfile.TemporaryDirectory() as tmp:
    secrets = SecretStore(EnvelopeCrypto(LocalFileKekProvider(Path(tmp) / "check.kek"), store), store)
    secrets.put(org_id, connection.id, "read", "old", name="TOKEN")
    secrets.put(org_id, connection.id, "read", "other", name="OTHER")
    secrets.put(org_id, connection.id, "read", read_value, name="TOKEN")
    write = secrets.put(org_id, connection.id, "write", write_value, name="TOKEN")

    def read_call(template):
        injection = resolve_read_headers(secrets, org_id, connection.id, {"Authorization": template})
        client.request("POST", url, integration_key="injection-stub", injection=injection)

    read_call("$.load.TOKEN")
    assert received[-1]["Authorization"] == read_value
    print("OK the stub received the read secret for $.load.TOKEN")

    for template in ("$.load.token", "$.load.TOKEN2"):
        try:
            read_call(template)
            raise SystemExit(f"{template} was not refused")
        except InjectionError:
            pass
    assert len(received) == 1
    print("OK a wrong case and an unknown name sent nothing")

    try:
        secrets.get_for_use(write.secret_id, "tool_server")
        raise SystemExit("the read path loaded a write secret")
    except CallerNotAllowedError:
        print("OK the read path cannot load the write secret")

    tool = ToolDef("stub_fix", "write", metadata={"path": "stub"}, headers={"Authorization": "$.load.TOKEN"})
    executor = ActionExecutor(
        org_id=org_id, send=client.request, is_approved=lambda action_id: action_id == "approved-1",
        secret_store=secrets, plugins={"injection-stub": SimpleNamespace(tools=lambda: [tool])},
    )

    def write_call(action_id):
        executor.execute(
            action_id=action_id, approved_by="U-check", connection_id=connection.id, plugin_id="injection-stub",
            config=connection.config, tool_name="stub_fix", params={}, integration_key="injection-stub",
        )

    try:
        write_call("not-approved")
        raise SystemExit("an unapproved action ran")
    except ActionNotSentError:
        assert len(received) == 1
    write_call("approved-1")
    assert received[-1]["Authorization"] == write_value
    print("OK the executor sent the write secret for the approved action only")

    secrets.rollback(connection.id, "read", org=org_id, name="TOKEN")
    read_call("$.load.TOKEN")
    assert received[-1]["Authorization"] == "old"
    secrets.activate(secrets.repo.find_version(
        version=3, connection_id=connection.id, purpose="read", org_id=org_id).id)
    read_call("$.load.OTHER")
    assert received[-1]["Authorization"] == "other"
    print("OK a rollback of one name leaves the other name active")

rows = json.dumps(store_audit.list_audit_events(store, org_id), default=str)
assert "integration_call" in rows and read_value not in rows and write_value not in rows
print("OK no secret value in the audit rows")
print("INJECTION_CHECK_OK")
"""


def main() -> int:
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        print(f"Environment not ready: image {IMAGE} does not exist; run make build.", file=sys.stderr)
        return 2
    cmd = [
        "docker", "run", "--rm", "-i", "--network", NETWORK,
        "-e", f"DATABASE_URL={_database_url()}",
        "-e", f"CHECK_RUN_TAG={int(time.time())}-{uuid.uuid4().hex[:8]}",
        IMAGE, "python", "-",
    ]
    proc = subprocess.run(cmd, input=CHECK_CODE, text=True, capture_output=True)
    print(proc.stdout, end="")
    if proc.returncode != 0 or "INJECTION_CHECK_OK" not in proc.stdout:
        print(proc.stderr, file=sys.stderr, end="")
        print("FAIL injection live check", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
