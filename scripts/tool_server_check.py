#!/usr/bin/env python3
"""Live check for M02-05 tool server boundary against the running stack.

Run with:
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/tool_server_check.py

Performs one read through the cinipal-tools MCP server, queries Postgres for the
matching evidence row, and verifies SHA-256 of the returned text matches result_sha256.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.request
import uuid

import psycopg


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _mint_token(org_id: str, investigation_id: str, secret: str) -> str:
    now = int(time.time())
    payload = {
        "org_id": org_id,
        "investigation_id": investigation_id,
        "turn": "live_check",
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + 300,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload_b64 = _b64url(raw)
    sig_b64 = _b64url(hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest())
    return f"ct1.{payload_b64}.{sig_b64}"


def main() -> int:
    tools_url = (os.environ.get("CINIPAL_TOOLS_URL") or "http://tools:8075").rstrip("/")
    dsn = os.environ.get("DATABASE_URL") or "postgres://cinipal:cinipal@postgres:5432/cinipal"
    org_id = os.environ.get("CINIPAL_DEFAULT_ORG_ID") or "00000000-0000-0000-0000-000000000001"
    secret = os.environ.get("TOOLS_TOKEN_SECRET") or "cinipal-dev-tool-token-secret"
    inv_id = str(uuid.uuid4())

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO investigations (id, org_id, incident_id, status)
                VALUES (%s, %s, %s, 'open')
                ON CONFLICT DO NOTHING
                """,
                (inv_id, org_id, f"live-check-{inv_id[:8]}"),
            )

    token = _mint_token(org_id, inv_id, secret)
    body = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "read",
            "arguments": {
                "connection": "loki",
                "tool": "loki_query_range",
                "arguments": {"query": '{service_name="orders-sync"}', "since": "30m", "limit": 10},
            },
        },
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{tools_url}/mcp",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        rpc = json.loads(resp.read().decode("utf-8"))

    if rpc.get("error") or rpc.get("result", {}).get("isError"):
        print(f"FAIL: tool call error: {rpc}", file=sys.stderr)
        return 1

    structured = rpc["result"].get("structuredContent")
    if not structured:
        structured = json.loads(rpc["result"]["content"][0]["text"])
    returned_text = structured["text"]
    evidence_id = structured["evidence_id"]
    expected_sha = hashlib.sha256(returned_text.encode("utf-8")).hexdigest()

    with psycopg.connect(dsn) as conn:
        row = conn.execute(
            """
            SELECT id, result_sha256, result_redacted, row_count
            FROM evidence
            WHERE id = %s AND org_id = %s AND investigation_id = %s
            """,
            (evidence_id, org_id, inv_id),
        ).fetchone()

    if not row:
        print(f"FAIL: evidence row {evidence_id} not found in Postgres", file=sys.stderr)
        return 1
    if row[1] != expected_sha:
        print(f"FAIL: sha256 mismatch: db={row[1]} returned={expected_sha}", file=sys.stderr)
        return 1

    print(f"PASS: evidence_id={evidence_id} sha256={expected_sha} row_count={row[3]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
