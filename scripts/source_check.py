#!/usr/bin/env python3
"""Unlocked live check for M05-05 additional alert sources.

Run with the stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/source_check.py

It posts a Sentry-shaped internal-integration payload through the token-checked generic
ingest webhook, then runs one real poller pass in the connector image against a local stub
read API. Data is synthetic and the rows/connections are removed before exit.

The e2e image intentionally does not contain the connector/control Python packages, so this
script uses SQL through the postgres container for setup and `docker run` on the connector
image for the poller itself.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

import httpx

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import env  # noqa: E402

ORG_ID = "00000000-0000-4000-8000-000000000001"
CONTROL_URL = (env("CONTROL_URL") or env("CINIPAL_CONTROL_URL") or "http://web:3100").rstrip("/")
POSTGRES_USER = env("POSTGRES_USER", "cinipal") or "cinipal"
POSTGRES_DB = env("POSTGRES_DB", "cinipal") or "cinipal"
POSTGRES_PASSWORD = env("POSTGRES_PASSWORD", "cinipal") or "cinipal"
NETWORK = env("CINIPAL_DOCKER_NETWORK", "cinipal_default") or "cinipal_default"
CONNECTOR_IMAGE = env("CINIPAL_CONNECTOR_IMAGE", "cinipal-connector:latest") or "cinipal-connector:latest"

POLL_TEMPLATE = {
    "items_path": "alerts",
    "id": "id",
    "fingerprint": "fingerprint",
    "time": "time",
    "action": "action",
    "action_map": {"firing": "fire", "resolved": "resolve"},
    "labels": "labels",
    "annotations": "annotations",
}

POLL_SNIPPET = r'''
import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.store import DEFAULT_ORG_ID, PostgresStore
from control.ingest.poller import poll_connection
from control.ingest.store import PostgresAlertStore

ALERTS = [
    {
        "id": "stub-alert-1",
        "fingerprint": "stub-fingerprint",
        "time": "2026-12-20T12:00:00Z",
        "action": "firing",
        "labels": {"alertname": "StubPullAlert", "service": "orders-sync"},
        "annotations": {"summary": "stub pulled alert"},
    },
    {
        "id": "stub-alert-2",
        "fingerprint": "stub-fingerprint",
        "time": "2026-12-20T12:05:00Z",
        "action": "resolved",
        "labels": {"alertname": "StubPullAlert", "service": "orders-sync"},
        "annotations": {"summary": "stub pulled alert resolved"},
    },
]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"alerts": ALERTS}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class HttpStubConnector:
    def __init__(self, url):
        self.url = url

    def tools(self):
        return [{"name": "alerts_list", "kind": "read"}]

    def read(self, tool, arguments):
        if tool != "alerts_list":
            raise ValueError(tool)
        with urllib.request.urlopen(self.url, timeout=5) as resp:
            return json.loads(resp.read().decode())


def main():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        store = PostgresAlertStore(PostgresStore(os.environ["DATABASE_URL"]))
        connection = store.get_connection(DEFAULT_ORG_ID, sys.argv[1])
        if connection is None:
            raise RuntimeError("source-check poller connection is missing")
        url = f"http://127.0.0.1:{server.server_port}/alerts"
        outcome = poll_connection(store, DEFAULT_ORG_ID, connection, HttpStubConnector(url))
        print("POLL_RESULT " + json.dumps(outcome.as_dict(), sort_keys=True))
    finally:
        server.shutdown()
        server.server_close()


main()
'''


def database_url() -> str:
    user = urllib.parse.quote(POSTGRES_USER, safe="")
    password = urllib.parse.quote(POSTGRES_PASSWORD, safe="")
    db = urllib.parse.quote(POSTGRES_DB, safe="")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def control_ready() -> bool:
    try:
        with urllib.request.urlopen(f"{CONTROL_URL}/healthz", timeout=5) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def psql(sql: str) -> str:
    ids = H.compose_container_ids("postgres")
    if not ids:
        raise RuntimeError("postgres container not found")
    res = H.docker(
        "exec", ids[0], "psql", "-U", POSTGRES_USER, "-d", POSTGRES_DB,
        "-qAt", "-v", "ON_ERROR_STOP=1", "-c", sql,
    )
    if res.returncode != 0:
        raise RuntimeError(f"psql failed: {(res.stderr or res.stdout)[:500]}")
    return res.stdout.strip()


def sql_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def json_literal(value) -> str:
    return sql_literal(json.dumps(value, separators=(",", ":"))) + "::jsonb"


def token_hash(token: str, salt: str) -> str:
    digest = hashlib.sha256(f"{salt}:{token}".encode()).hexdigest()
    return f"sha256${salt}${digest}"


def create_connection(
    name: str,
    kind: str,
    token: str,
    *,
    template: dict | None = None,
    poll_every_s: int | None = None,
    poll_config: dict | None = None,
) -> str:
    salt = secrets.token_hex(16)
    poll_every = "NULL" if poll_every_s is None else str(int(poll_every_s))
    poll_config_sql = "NULL" if poll_config is None else json_literal(poll_config)
    sql = f"""
INSERT INTO alert_connections (
    org_id, name, kind, template, token_hash, token_prefix, source, auto_investigate,
    poll_every_s, poll_config
) VALUES (
    {sql_literal(ORG_ID)}, {sql_literal(name)}, {sql_literal(kind)}, {json_literal(template or {})},
    {sql_literal(token_hash(token, salt))}, {sql_literal(token[:8])}, 'custom', false,
    {poll_every}, COALESCE({poll_config_sql}, '{{}}'::jsonb)
) RETURNING id
"""
    return psql(sql).splitlines()[-1].strip()


def post_sentry(connection_id: str, token: str, issue_id: str, action: str, seen_at: str) -> dict:
    payload = {
        "action": action,
        "data": {
            "issue": {
                "id": issue_id,
                "title": "source-check synthetic issue",
                "lastSeen": seen_at,
            }
        },
    }
    resp = httpx.post(
        f"{CONTROL_URL}/hooks/alerts/{connection_id}",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"Sentry webhook HTTP {resp.status_code}: {resp.text[:300]}")
    return resp.json()


def run_poll_in_connector_image(connection_id: str) -> dict:
    inspect = H.docker("image", "inspect", CONNECTOR_IMAGE, timeout=20)
    if inspect.returncode != 0:
        raise RuntimeError(f"connector image {CONNECTOR_IMAGE!r} is not built")
    res = subprocess.run(
        [
            "docker", "run", "--rm", "-i",
            "--network", NETWORK,
            "-e", f"DATABASE_URL={database_url()}",
            CONNECTOR_IMAGE,
            "python", "-", connection_id,
        ],
        input=POLL_SNIPPET,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if res.returncode != 0:
        raise RuntimeError(f"poller container failed: {(res.stderr or res.stdout)[:800]}")
    for line in reversed(res.stdout.splitlines()):
        if line.startswith("POLL_RESULT "):
            return json.loads(line.removeprefix("POLL_RESULT "))
    raise RuntimeError(f"poller container returned no result: {res.stdout[-800:]}")


def cleanup(connection_ids: list[str]) -> None:
    if not connection_ids:
        return
    ids = ", ".join(sql_literal(cid) for cid in connection_ids)
    for sql in (
        f"DELETE FROM alerts WHERE connection_id IN ({ids})",
        "DELETE FROM tasks WHERE kind = 'alert_poll' AND payload->>'connection_id' IN "
        f"({', '.join(sql_literal(cid) for cid in connection_ids)})",
        f"DELETE FROM alert_connections WHERE id IN ({ids})",
    ):
        psql(sql)


def main() -> int:
    if not control_ready():
        print(f"Environment not ready: {CONTROL_URL}/healthz is not answering.", file=sys.stderr)
        return 2
    if not H.compose_container_ids("postgres"):
        print("Environment not ready: postgres container is not running.", file=sys.stderr)
        return 2

    tag = f"{int(time.time())}-{uuid.uuid4().hex[:8]}"
    sentry_token = "sc_" + secrets.token_urlsafe(24)
    poll_token = "sc_" + secrets.token_urlsafe(24)
    connection_ids: list[str] = []
    try:
        sentry_conn = create_connection(f"source-check-sentry-{tag}", "sentry", sentry_token)
        connection_ids.append(sentry_conn)
        poll_conn = create_connection(
            f"source-check-poller-{tag}",
            "poller",
            poll_token,
            template=POLL_TEMPLATE,
            poll_every_s=60,
            poll_config={"tool": "alerts_list", "arguments": {}},
        )
        connection_ids.append(poll_conn)

        issue_id = f"source-check-{tag}"
        created = post_sentry(sentry_conn, sentry_token, issue_id, "created", "2026-12-20T14:00:00Z")
        assert created.get("stored") == 1 and created["alerts"][0]["action"] == "fire", created
        print("OK Sentry-shaped payload stored as fire")

        resolved = post_sentry(sentry_conn, sentry_token, issue_id, "resolved", "2026-12-20T14:10:00Z")
        assert resolved.get("stored") == 1 and resolved["alerts"][0]["action"] == "resolve", resolved
        print("OK Sentry resolved payload stored as resolve")

        outcome = run_poll_in_connector_image(poll_conn)
        assert outcome.get("stored") == 2 and outcome.get("cursor_advanced") is True, outcome
        rows = psql(
            "SELECT string_agg(action, ',' ORDER BY alert_time) FROM alerts "
            f"WHERE org_id = {sql_literal(ORG_ID)} AND connection_id = {sql_literal(poll_conn)}"
        )
        assert rows == "fire,resolve", rows
        print("OK one poll against the stub API wrote two rows and advanced the cursor once")
    finally:
        try:
            cleanup(connection_ids)
        except Exception as exc:
            print(f"cleanup failed for synthetic source-check rows: {exc}", file=sys.stderr)

    print("SOURCE_CHECK_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
