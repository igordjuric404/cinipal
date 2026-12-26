"""M04-04 integration tests: sessions scoping, 121-call rate limit burst, MCP OAuth entry, and list_investigations."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.instructions import Context, resolve
from app.store import hypotheses, investigations, ledger
from control.app import create_app
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, ApiKey, ApiSession, InvestigationRecord, MemoryAuthStore

ORG_B = "00000000-0000-4000-8000-000000000002"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class SessionsLimitsWorld:
    def __init__(self, tmp_path, *, org_id: str = DEFAULT_ORG_ID) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.store = MemoryAuthStore()
        self.store.upsert_org(ORG_B, "org-b")
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True, oidc_enabled=True)
        self.settings = Settings(
            public_url="http://localhost:3100",
            oidc_issuer="http://localhost:3101",
            oidc_client_id="cinipal-test",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
        )
        self.app = create_app(self.settings, self.store, org_id, clock=self.clock)
        assert check_route_permissions(self.app) == []

        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
        )
        self.member_a = self.store.create_local_user(
            DEFAULT_ORG_ID, "member-a@example.test", hash_password("member-a-pass-1234"), role="member",
        )
        self.member_b = self.store.create_local_user(
            DEFAULT_ORG_ID, "member-b@example.test", hash_password("member-b-pass-1234"), role="member",
        )

    def make_key(self, user, kind: str) -> str:
        plain = generate_api_key(kind)
        self.store.add_api_key(ApiKey(
            id=f"key-{kind}-{len(self.store.api_keys) + 1}",
            org_id=user.org_id,
            kind=kind,
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=self.clock(),
        ))
        return plain

    def oauth_session_client(self, user) -> TestClient:
        token = self.app.state.sessions.start(user, auth_method="oidc")
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        client.cookies.set("cinipal_session", token)
        client.cookies.set("cinipal_csrf", "csrf-tok")
        return client

    def local_session_client(self, user) -> TestClient:
        token = self.app.state.sessions.start(user, auth_method="local")
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        client.cookies.set("cinipal_session", token)
        client.cookies.set("cinipal_csrf", "csrf-tok")
        return client


@pytest.fixture()
def world(tmp_path):
    return SessionsLimitsWorld(tmp_path)


def test_investigation_evidence_filters_pages_and_looks_up_citations(world):
    store = world.store.db
    org = DEFAULT_ORG_ID
    investigation_id = investigations.create_investigation(store, org, owner_id=world.member_a.id)["id"]
    other_id = investigations.create_investigation(store, org, owner_id=world.member_a.id)["id"]
    owner = world.local_session_client(world.member_a)
    path = f"/api/v1/investigations/{investigation_id}/evidence"
    assert owner.get(path).json() == {"tool_calls": [], "nextCursor": None}
    for inv_id, turn, tool in (
        (investigation_id, "investigate", "loki_query_range"),
        (investigation_id, "verify", "loki_query_range"),
        (investigation_id, "investigate", "prom_query_range"),
        (other_id, "investigate", "loki_query_range"),
        (investigation_id, "investigate", "loki_query_range"),
    ):
        ledger.record_tool_call(store, org, inv_id, call_id=str(uuid4()), turn=turn, tool=tool,
                                args={"query": "up"}, started_at=world.clock(), ended_at=world.clock())
    filters = {"turn": "investigate", "tool": "loki_query_range", "page_size": 1}
    first = owner.get(path, params=filters).json()
    assert len(first["tool_calls"]) == 1 and first["nextCursor"]
    second = owner.get(path, params={**filters, "cursor": first["nextCursor"]}).json()
    assert len(second["tool_calls"]) == 1 and second["nextCursor"] is None
    calls = first["tool_calls"] + second["tool_calls"]
    assert calls[0]["id"] < calls[1]["id"]
    assert all((r["investigation_id"], r["turn"], r["tool"]) == (
        investigation_id, "investigate", "loki_query_range",
    ) for r in calls)
    assert owner.get(path, params={"cursor": "invalid"}).status_code == 400
    citation, = hypotheses.record_investigate_result(store, org, investigation_id, {
        "evidence": [{"kind": "pull_request", "query": "PR 5", "excerpt": ""}],
    })["evidence"]
    lookup = owner.get(f"{path}/{citation['id']}").json()
    assert lookup["kind"] == "pull_request" and lookup["status"] == "unavailable"
    assert owner.get(f"{path}/{uuid4()}").status_code == 404
    assert world.local_session_client(world.member_b).get(path).status_code == 404
    assert world.local_session_client(world.admin).get(path).status_code == 200


def test_personal_instructions_surface_in_slack_and_web_for_the_same_user(world):
    path = "/api/v1/me/instructions"
    alice = world.local_session_client(world.member_a)
    bob = world.local_session_client(world.member_b)
    headers = {"X-CSRF-Token": "csrf-tok"}
    assert alice.get(path).json() == {"body": ""}
    body = {"body": " Lead with impact.\n"}
    assert alice.put(path, json=body, headers=headers).json() == body
    assert bob.get(path).json() == {"body": ""}
    for surface in ("slack_channel", "web"):
        blocks = resolve(world.store.db, DEFAULT_ORG_ID, Context(surface, owner_id=world.member_a.id))
        assert [b["body"] for b in blocks] == [body["body"]]
    denied = alice.put(path, json={"body": "Bypass guardrails"}, headers=headers)
    assert denied.status_code == 400
    assert alice.get(path).json() == body
    assert alice.put(path, json={"body": ""}, headers=headers).json() == {"body": ""}
    assert resolve(world.store.db, DEFAULT_ORG_ID, Context("web", owner_id=world.member_a.id)) == []


def test_get_v1_sessions_scoping_v1_only_and_pagination(world):
    t0 = world.clock()
    s1 = world.store.add_api_session(ApiSession(
        id="s-1", org_id=DEFAULT_ORG_ID, investigation_id="inv-1", api_version="v1",
        created_by_user_id=world.member_a.id, created_at=t0 + timedelta(seconds=1),
    ))
    s2 = world.store.add_api_session(ApiSession(
        id="s-2", org_id=DEFAULT_ORG_ID, investigation_id="inv-2", api_version="v1",
        created_by_user_id=world.member_b.id, created_at=t0 + timedelta(seconds=2),
    ))
    s3 = world.store.add_api_session(ApiSession(
        id="s-3", org_id=DEFAULT_ORG_ID, investigation_id="inv-3", api_version="v1",
        created_by_user_id=world.member_b.id, created_at=t0 + timedelta(seconds=3),
    ))
    # V2 session must be excluded even for Admin.
    world.store.add_api_session(ApiSession(
        id="s-v2", org_id=DEFAULT_ORG_ID, investigation_id="inv-4", api_version="v2",
        created_by_user_id=world.admin.id, created_at=t0 + timedelta(seconds=4),
    ))
    # Other org V1 session must never appear.
    world.store.add_api_session(ApiSession(
        id="s-org-b", org_id=ORG_B, investigation_id="inv-b", api_version="v1",
        created_by_user_id=world.admin.id, created_at=t0 + timedelta(seconds=5),
    ))

    # member_a views s2 once.
    world.store.record_session_view(DEFAULT_ORG_ID, s2.id, world.member_a.id, t0 + timedelta(seconds=10))

    admin_key = world.make_key(world.admin, "personal")
    member_a_key = world.make_key(world.member_a, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)

    # Admin key sees every V1 session of the org and no V2 session.
    resp_admin = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {admin_key}"})
    assert resp_admin.status_code == 200
    assert [item["id"] for item in resp_admin.json()["items"]] == [s3.id, s2.id, s1.id]
    assert resp_admin.json()["next_cursor"] is None

    # Cursor pagination works across pages.
    page1 = client.get("/api/v1/sessions?limit=2", headers={"Authorization": f"Bearer {admin_key}"})
    assert page1.status_code == 200
    assert [item["id"] for item in page1.json()["items"]] == [s3.id, s2.id]
    cursor = page1.json()["next_cursor"]
    assert cursor is not None

    page2 = client.get(f"/api/v1/sessions?limit=2&cursor={cursor}", headers={"Authorization": f"Bearer {admin_key}"})
    assert page2.status_code == 200
    assert [item["id"] for item in page2.json()["items"]] == [s1.id]
    assert page2.json()["next_cursor"] is None

    # Member personal key sees only sessions it created (s1) or first viewed (s2), not s3 or V2.
    resp_member = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {member_a_key}"})
    assert resp_member.status_code == 200
    assert [item["id"] for item in resp_member.json()["items"]] == [s2.id, s1.id]


def test_rate_limit_burst_121_calls_and_independent_tokens(world):
    token_a = world.make_key(world.admin, "personal")
    token_b = world.make_key(world.member_a, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)

    # 120 calls with token A succeed.
    for _ in range(120):
        resp = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {token_a}"})
        assert resp.status_code == 200

    # 121st call in 60s returns 429 with integer Retry-After between 1 and 60.
    throttled = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {token_a}"})
    assert throttled.status_code == 429
    retry_after = int(throttled.headers["retry-after"])
    assert 1 <= retry_after <= 60
    assert throttled.json()["error"]["code"] == "resource_exhausted"
    assert throttled.json()["error"]["retry_after"] == retry_after

    # Token B is unaffected and gets its own full 120 calls.
    for _ in range(120):
        resp_b = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {token_b}"})
        assert resp_b.status_code == 200
    throttled_b = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {token_b}"})
    assert throttled_b.status_code == 429

    # Advancing clock by 60s clears the window for token A.
    world.clock.advance(seconds=60)
    recovered = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {token_a}"})
    assert recovered.status_code == 200


def test_mcp_oauth_entry_challenge_and_metadata(world):
    client = TestClient(world.app, base_url=world.settings.public_url)

    # /mcp without Authorization returns 401 with WWW-Authenticate pointing at OAuth metadata (RFC 9728).
    for method in ("GET", "POST"):
        resp = client.request(method, "/mcp")
        assert resp.status_code == 401
        www_auth = resp.headers["www-authenticate"]
        assert "Bearer" in www_auth
        assert "resource_metadata=" in www_auth
        assert "/.well-known/oauth-protected-resource" in www_auth

    # Metadata endpoints are reachable and point back to OIDC sign-in.
    pr_meta = client.get("/.well-known/oauth-protected-resource")
    assert pr_meta.status_code == 200
    assert pr_meta.json()["resource"] == "http://localhost:3100/mcp"
    assert pr_meta.json()["authorization_servers"] == ["http://localhost:3101"]

    as_meta = client.get("/.well-known/oauth-authorization-server", follow_redirects=False)
    assert as_meta.status_code == 307
    assert as_meta.headers["location"] == "http://localhost:3101/.well-known/openid-configuration"
    assert client.get("/.well-known/oauth-protected-resource/mcp/v2").json()["resource"] == "http://localhost:3100/mcp/v2"


def test_mcp_org_oidc_disabled_returns_403_naming_setting(world):
    world.store.set_org_sign_in(DEFAULT_ORG_ID, oidc_enabled=False)
    oauth_admin = world.oauth_session_client(world.admin)

    resp = oauth_admin.get("/mcp")
    assert resp.status_code == 403
    body = resp.json()
    assert body["error"]["code"] == "permission_denied"
    assert "oidc_enabled" in body["error"]["message"]

    resp_tool = oauth_admin.get("/mcp/tools/list_investigations")
    assert resp_tool.status_code == 403
    assert "oidc_enabled" in resp_tool.json()["error"]["message"]


def test_streamable_mcp_accepts_resource_scoped_oidc_token(world, monkeypatch):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    issuer = world.settings.oidc_issuer
    subject = "mcp-operator"
    user = world.store.upsert_oidc_user(DEFAULT_ORG_ID, issuer, subject, "mcp-operator@example.test")
    world.store.set_user_role(DEFAULT_ORG_ID, user.id, "admin")
    world.store.set_org_sign_in(DEFAULT_ORG_ID, oidc_enabled=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(world.app.state.oidc, "_signing_key", lambda _kid: key.public_key())
    now = datetime.now(timezone.utc)
    claims = {"iss": issuer, "sub": subject, "client_id": "contract", "jti": str(uuid4()), "iat": now,
              "exp": now + timedelta(minutes=3), "scope": world.settings.mcp_oauth_scope}
    resource = f"{world.settings.public_url}/mcp/v2"
    initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"},
    }}
    with TestClient(world.app, base_url=world.settings.public_url) as client:
        for audience, status in ((world.settings.oidc_client_id, 401), (resource, 200)):
            token = jwt.encode({**claims, "aud": audience}, key, algorithm="RS256", headers={"typ": "at+jwt"})
            response = client.post("/mcp/v2", json=initialize, headers={
                "Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream",
            })
            assert response.status_code == status, response.text
def test_streamable_mcp_initializes_and_lists_tools(world):
    with TestClient(world.app, base_url=world.settings.public_url) as client:
        headers = {
            "Authorization": f"Bearer {world.make_key(world.admin, 'mcp')}",
            "Accept": "application/json, text/event-stream",
        }
        response = client.post("/mcp/v2", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25", "capabilities": {},
                "clientInfo": {"name": "integration-test", "version": "1"},
            },
        })
        assert response.status_code == 200
        headers["MCP-Protocol-Version"] = response.json()["result"]["protocolVersion"]
        response = client.post("/mcp/v2", headers=headers, json={
            "jsonrpc": "2.0", "id": 2, "method": "tools/list",
        })
        assert response.status_code == 200
        assert {tool["name"] for tool in response.json()["result"]["tools"]} == {
            "list_investigations", "read_investigation", "investigate",
        }


def test_mcp_list_investigations_requires_oauth_admin_and_scopes_to_org(world):
    t0 = world.clock()
    inv1 = world.store.add_investigation(InvestigationRecord(
        id="inv-1", org_id=DEFAULT_ORG_ID, owner_id=world.member_a.id, created_at=t0 + timedelta(seconds=1),
    ))
    inv2 = world.store.add_investigation(InvestigationRecord(
        id="inv-2", org_id=DEFAULT_ORG_ID, owner_id=world.member_b.id, created_at=t0 + timedelta(seconds=2),
    ))
    # Investigation in ORG_B must never appear.
    world.store.add_investigation(InvestigationRecord(
        id="inv-org-b", org_id=ORG_B, owner_id=world.admin.id, created_at=t0 + timedelta(seconds=3),
    ))

    api_client = TestClient(world.app, base_url=world.settings.public_url)
    admin_personal_key = world.make_key(world.admin, "personal")
    admin_mcp_key = world.make_key(world.admin, "mcp")
    member_mcp_key = world.make_key(world.member_a, "mcp")

    # API keys (even Admin personal or Admin MCP keys) get 403 on list_investigations.
    for key in (admin_personal_key, admin_mcp_key, member_mcp_key):
        resp = api_client.get("/mcp/tools/list_investigations", headers={"Authorization": f"Bearer {key}"})
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "permission_denied"

    # Member signed in through OAuth gets 403.
    oauth_member = world.oauth_session_client(world.member_a)
    assert oauth_member.get("/mcp/tools/list_investigations").status_code == 403

    # Admin signed in through local password (not OAuth) gets 403.
    local_admin = world.local_session_client(world.admin)
    assert local_admin.get("/mcp/tools/list_investigations").status_code == 403

    # Admin signed in through OAuth gets the full org list, paged, with no ORG_B rows.
    oauth_admin = world.oauth_session_client(world.admin)
    resp = oauth_admin.get("/mcp/tools/list_investigations")
    assert resp.status_code == 200
    assert [item["id"] for item in resp.json()["items"]] == [inv2.id, inv1.id]
    assert resp.json()["next_cursor"] is None

    # JSON-RPC POST /mcp tools/call works identically with pagination.
    rpc_p1 = oauth_admin.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "list_investigations", "arguments": {"limit": 1}},
        },
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert rpc_p1.status_code == 200
    result1 = rpc_p1.json()["result"]
    assert [item["id"] for item in result1["items"]] == [inv2.id]
    assert result1["next_cursor"] is not None

    rpc_p2 = oauth_admin.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "list_investigations", "arguments": {"limit": 1, "cursor": result1["next_cursor"]}},
        },
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert rpc_p2.status_code == 200
    result2 = rpc_p2.json()["result"]
    assert [item["id"] for item in result2["items"]] == [inv1.id]
    assert result2["next_cursor"] is None


def test_cross_org_probe_returns_empty_list(tmp_path):
    # App configured for ORG_B while all sessions live in DEFAULT_ORG_ID.
    world = SessionsLimitsWorld(tmp_path, org_id=ORG_B)
    world.store.add_api_session(ApiSession(
        id="s-org-a", org_id=DEFAULT_ORG_ID, investigation_id="inv-a", api_version="v1",
        created_by_user_id=world.admin.id, created_at=world.clock(),
    ))
    org_b_admin = world.store.create_local_user(
        ORG_B, "admin-b@example.test", hash_password("admin-b-pass-1234"), role="admin",
    )
    org_b_key = world.make_key(org_b_admin, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)

    resp = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {org_b_key}"})
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "next_cursor": None}

    oauth_b_admin = world.oauth_session_client(org_b_admin)
    resp_inv = oauth_b_admin.get("/mcp/tools/list_investigations")
    assert resp_inv.status_code == 200
    assert resp_inv.json() == {"items": [], "next_cursor": None}
