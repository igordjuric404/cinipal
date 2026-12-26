"""Unit tests for M11-09 stateless Streamable HTTP MCP server at /mcp/v2."""

import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from api.mcp import MCP_TOOL_NAMES, SERVER_NAME, SERVER_VERSION  # noqa: E402
from api.mcp.tools import MAX_DESCRIPTION_CHARS  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 16, 0, 0, tzinfo=timezone.utc)


def _setup():
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "oncall@example.com", "pw", role="admin")
    personal_key = generate_api_key("personal")
    mcp_key = generate_api_key("mcp")
    for kind, plain in (("personal", personal_key), ("mcp", mcp_key)):
        auth_store.add_api_key(
            ApiKey(
                id=str(uuid.uuid4()),
                org_id=ORG_ID,
                kind=kind,
                owner_user_id=user.id,
                prefix=key_prefix(plain),
                key_hash=hash_api_key(plain),
                created_by=user.id,
                created_at=NOW,
            )
        )
    repo = InMemoryInvestigationRepository(public_url="https://api.cinipal.test")
    app = create_app(auth_store=auth_store, investigation_repo=repo, org_id=ORG_ID, clock=lambda: NOW)
    return TestClient(app), repo, personal_key, mcp_key


def _rpc(client: TestClient, key: str | None, method: str, params: dict | None = None, req_id: int = 1):
    headers = {"Authorization": f"Bearer {key}"} if key is not None else {}
    return client.post(
        "/mcp/v2",
        headers=headers,
        json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}},
    )


def test_mcp_auth_and_get_405():
    client, _repo, personal_key, _mcp_key = _setup()

    # GET /mcp/v2 -> 405 Method Not Allowed (stateless, no SSE stream).
    get_resp = client.get("/mcp/v2")
    assert get_resp.status_code == 405
    assert get_resp.headers["Allow"] == "POST"

    # Missing, invalid, and personal keys all return 401 with WWW-Authenticate: Bearer.
    for key in (None, "cp_mcp_invalid_token", personal_key):
        resp = _rpc(client, key, "initialize")
        assert resp.status_code == 401
        assert resp.headers.get("WWW-Authenticate") == "Bearer"


def test_initialize_stateless_sequential_calls_and_rest_parity():
    client, _repo, personal_key, mcp_key = _setup()

    init = _rpc(client, mcp_key, "initialize", req_id=1)
    assert init.status_code == 200
    assert "Mcp-Session-Id" not in init.headers
    info = init.json()["result"]["serverInfo"]
    assert info["name"] == SERVER_NAME
    assert info["version"] == SERVER_VERSION

    # Two sequential tool calls on separate stateless requests with no session header.
    started = _rpc(
        client,
        mcp_key,
        "tools/call",
        {"name": "start_investigation", "arguments": {"source": "Checkout latency spike"}},
        req_id=2,
    )
    assert started.status_code == 200
    assert "Mcp-Session-Id" not in started.headers
    canvas_id = started.json()["result"]["structuredContent"]["canvasId"]

    fetched_mcp = _rpc(
        client,
        mcp_key,
        "tools/call",
        {"name": "get_investigation", "arguments": {"canvasId": canvas_id}},
        req_id=3,
    )
    assert fetched_mcp.status_code == 200
    mcp_record = json.loads(fetched_mcp.json()["result"]["content"][0]["text"])

    # Same investigation fetched via REST returns the exact same record (one service, two adapters).
    rest_resp = client.get(
        f"/api/v1/investigations/{canvas_id}",
        headers={"Authorization": f"Bearer {personal_key}"},
    )
    assert rest_resp.status_code == 200
    assert rest_resp.json() == mcp_record


def test_tools_list_descriptions_and_read_only_query_telemetry():
    client, _repo, _personal_key, mcp_key = _setup()

    listed = _rpc(client, mcp_key, "tools/list", req_id=10)
    assert listed.status_code == 200
    tools = listed.json()["result"]["tools"]
    names = tuple(t["name"] for t in tools)
    assert names == MCP_TOOL_NAMES
    assert "query_telemetry" in names
    for t in tools:
        assert len(t["description"]) <= MAX_DESCRIPTION_CHARS
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["destructiveHint"] is False

    # query_telemetry runs read-only path.
    q = _rpc(
        client,
        mcp_key,
        "tools/call",
        {"name": "query_telemetry", "arguments": {"source": "loki", "query": '{service="orders-sync"}'}},
        req_id=11,
    )
    assert q.status_code == 200
    assert q.json()["result"]["structuredContent"]["readOnly"] is True
