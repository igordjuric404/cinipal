#!/usr/bin/env python3
"""Start tools with the default cap, then run this unlocked check against the stack.

docker compose run --rm --no-deps --entrypoint python -v "$PWD/scripts:/checks:ro" tools /checks/guard_check.py
"""

import json
import os
import urllib.request
import uuid

import psycopg

from tool_server_check import _mint_token


def main() -> None:
    org = os.environ.get("CINIPAL_DEFAULT_ORG_ID") or "00000000-0000-4000-8000-000000000001"
    investigation = str(uuid.uuid4())
    secret = os.environ.get("TOOLS_TOKEN_SECRET") or "cinipal-dev-tool-token-secret"
    dsn = os.environ.get("DATABASE_URL") or "postgres://cinipal:cinipal@postgres:5432/cinipal"
    base = (os.environ.get("CINIPAL_TOOLS_URL") or "http://tools:8075").rstrip("/")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO investigations (id, org_id) VALUES (%s, %s)",
            (investigation, org),
        )
        request = urllib.request.Request(
            f"{base}/mcp",
            data=json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "read", "arguments": {
                    "connection": "loki", "tool": "loki_query_range",
                    "arguments": {"query": '{service_name="orders-sync"}', "since": "25h"},
                }},
            }).encode(),
            headers={
                "Authorization": f"Bearer {_mint_token(org, investigation, secret)}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.load(response).get("result") or {}
        if result.get("isError") or not result:
            raise SystemExit("FAIL: MCP read returned an error instead of a refusal")
        output = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        if output != {"status": "refused", "reason": "range_exceeded", "evidence_id": output.get("evidence_id")}:
            raise SystemExit("FAIL: expected a range refusal with no body")
        rows = conn.execute(
            "SELECT id, refused, result_sha256 FROM evidence WHERE org_id = %s AND investigation_id = %s",
            (org, investigation),
        ).fetchall()
        if len(rows) != 1 or (str(rows[0][0]), *rows[0][1:]) != (output["evidence_id"], True, None):
            raise SystemExit("FAIL: expected one refusal evidence row with no result hash")
    print("PASS: over-range Loki query refused; one PostgreSQL evidence row and no result hash")


if __name__ == "__main__":
    main()
