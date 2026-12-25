"""M04-03 unit tests: API key format/hashing, 401/405/421 headers, role mapping, revocation, org scoping, no plain key stored."""

import dataclasses
import hashlib
import logging
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import APIRouter, Depends, Request
from fastapi.testclient import TestClient

from control.app import create_app
from control.auth import (
    authenticate_bearer,
    extract_bearer_token,
    generate_api_key,
    hash_api_key,
    key_prefix,
    parse_api_key,
)
from control.authz import check_route_permissions, require
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, ApiKey, MemoryAuthStore

ORG_B = "00000000-0000-4000-8000-000000000002"


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 25, 17, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


def _make_app(tmp_path, *, public_url: str = "http://localhost:3100", dev_insecure: bool = True,
              store: MemoryAuthStore | None = None, org_id: str = DEFAULT_ORG_ID, clock: FakeClock | None = None):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = store or MemoryAuthStore()
    clock = clock or FakeClock()
    settings = Settings(public_url=public_url, dev_insecure_cookies=dev_insecure, web_dist=tmp_path)

    probe = APIRouter()

    @probe.get("/api/v1/sessions", dependencies=[Depends(require("sessions.read"))])
    def _sessions(request: Request):
        p = request.state.principal
        return {"user_id": p.user.id, "role": p.role, "key_kind": p.key_kind}

    @probe.get("/api/v1/actions/policies", dependencies=[Depends(require("actions.policy"))])
    def _admin_only(request: Request):
        return {"ok": True, "role": request.state.principal.role}

    @probe.get("/mcp/tools")
    def _mcp_tools(request: Request):
        p = request.state.principal
        return {"user_id": p.user.id, "role": p.role, "key_kind": p.key_kind}

    app = create_app(settings, store, org_id, clock=clock, routers=(probe,))
    assert check_route_permissions(app) == []
    return app, store, clock


def _seed_key(store: MemoryAuthStore, user, kind: str, now: datetime) -> tuple[str, ApiKey]:
    plain = generate_api_key(kind)
    row = store.add_api_key(ApiKey(
        id=f"key-{kind}-{len(store.api_keys) + 1}",
        org_id=user.org_id,
        kind=kind,
        owner_user_id=user.id,
        prefix=key_prefix(plain),
        key_hash=hash_api_key(plain),
        created_by=user.id,
        created_at=now,
    ))
    return plain, row


def test_key_format_prefix_and_sha256_hash():
    for kind in ("personal", "mcp"):
        plain = generate_api_key(kind)
        parsed = parse_api_key(plain)
        assert parsed is not None
        assert parsed[0] == kind
        assert len(parsed[1]) == 43  # 32 random bytes base64url without padding
        assert key_prefix(plain) == plain[:8]
        assert hash_api_key(plain) == hashlib.sha256(plain.encode()).hexdigest()
        assert len(hash_api_key(plain)) == 64

    assert generate_api_key("personal") != generate_api_key("personal")
    assert parse_api_key("nk_invalid_" + "a" * 43) is None
    assert parse_api_key("nk_personal_short") is None
    assert parse_api_key("not-a-key") is None

    with pytest.raises(ValueError, match="invalid key kind"):
        generate_api_key("service")


@pytest.mark.parametrize("header,expected", [
    ("Bearer abc123", "abc123"),
    ("bearer abc123", "abc123"),
    ("  Bearer   tok_1  ", "tok_1"),
    (None, None),
    ("", None),
    ("Basic abc123", None),
    ("Bearer", None),
    ("Bearer a b", None),
])
def test_extract_bearer_token(header, expected):
    assert extract_bearer_token(header) == expected


def test_401_www_authenticate_and_405_allow_headers(tmp_path):
    app, store, clock = _make_app(tmp_path)
    user = store.create_local_user(DEFAULT_ORG_ID, "ada@example.test", hash_password("pw-123456"), role="member")
    plain, _ = _seed_key(store, user, "personal", clock())
    client = TestClient(app, base_url="http://localhost:3100")

    # Missing Authorization header -> 401 with WWW-Authenticate: Bearer.
    for method, path in (("GET", "/api/v1/keys"), ("POST", "/api/v1/keys"), ("GET", "/api/v1/sessions")):
        resp = client.request(method, path)
        assert resp.status_code == 401
        assert resp.headers["www-authenticate"] == "Bearer"
        assert resp.json()["error"]["code"] == "unauthenticated"

    # Malformed or unknown Bearer -> 401 with WWW-Authenticate: Bearer.
    for bad in ("Basic xyz", "Bearer not-a-key", f"Bearer {generate_api_key('personal')}"):
        resp = client.get("/api/v1/keys", headers={"Authorization": bad})
        assert resp.status_code == 401
        assert resp.headers["www-authenticate"] == "Bearer"

    # 405 responses from the API router include Allow with exact allowed methods.
    resp_del = client.delete("/api/v1/keys", headers={"Authorization": f"Bearer {plain}"})
    assert resp_del.status_code == 405
    allow_del = {m.strip() for m in resp_del.headers["allow"].split(",")}
    assert {"GET", "POST"} <= allow_del

    resp_get_revoke = client.get("/api/v1/keys/some-id/revoke", headers={"Authorization": f"Bearer {plain}"})
    assert resp_get_revoke.status_code == 405
    allow_revoke = {m.strip() for m in resp_get_revoke.headers["allow"].split(",")}
    assert allow_revoke == {"POST"}


def test_role_to_status_mapping_for_bearer_keys(tmp_path):
    app, store, clock = _make_app(tmp_path)
    member = store.create_local_user(DEFAULT_ORG_ID, "m@example.test", hash_password("pw-123456"), role="member")
    admin = store.create_local_user(DEFAULT_ORG_ID, "a@example.test", hash_password("pw-123456"), role="admin")
    member_key, _ = _seed_key(store, member, "personal", clock())
    admin_key, _ = _seed_key(store, admin, "personal", clock())
    client = TestClient(app, base_url="http://localhost:3100")

    assert client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {member_key}"}).status_code == 200
    denied = client.get("/api/v1/actions/policies", headers={"Authorization": f"Bearer {member_key}"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    allowed = client.get("/api/v1/actions/policies", headers={"Authorization": f"Bearer {admin_key}"})
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "admin"


def test_revocation_takes_effect_on_next_request_with_fake_clock(tmp_path):
    app, store, clock = _make_app(tmp_path)
    user = store.create_local_user(DEFAULT_ORG_ID, "ada@example.test", hash_password("pw-123456"), role="member")
    plain, row = _seed_key(store, user, "personal", clock())
    client = TestClient(app, base_url="http://localhost:3100")

    clock.advance(seconds=10)
    ok = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {plain}"})
    assert ok.status_code == 200
    assert store.get_api_key(DEFAULT_ORG_ID, row.id).last_used_at == clock()

    clock.advance(seconds=5)
    revoked_at = clock()
    rev = client.post(f"/api/v1/keys/{row.id}/revoke", headers={"Authorization": f"Bearer {plain}"})
    assert rev.status_code == 200
    stored = store.get_api_key(DEFAULT_ORG_ID, row.id)
    assert stored.revoked_at == revoked_at
    assert stored.revoked_by == user.id

    # Very next request is rejected immediately.
    clock.advance(seconds=1)
    rejected = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {plain}"})
    assert rejected.status_code == 401
    assert rejected.headers["www-authenticate"] == "Bearer"


def test_no_plain_key_stored_in_any_column(tmp_path):
    app, store, clock = _make_app(tmp_path)
    user = store.create_local_user(DEFAULT_ORG_ID, "ada@example.test", hash_password("pw-123456"), role="member")
    plain, _ = _seed_key(store, user, "personal", clock())
    client = TestClient(app, base_url="http://localhost:3100")

    created = client.post("/api/v1/keys", json={"kind": "mcp"}, headers={"Authorization": f"Bearer {plain}"})
    assert created.status_code == 201
    new_plain = created.json()["plain_key"]
    new_id = created.json()["id"]

    row = store.get_api_key(DEFAULT_ORG_ID, new_id)
    assert row is not None
    assert row.key_hash == hash_api_key(new_plain)
    for field in dataclasses.fields(row):
        value = getattr(row, field.name)
        assert new_plain not in str(value), f"plain key leaked into column {field.name}"
    assert new_plain not in repr(store.api_keys)


def test_org_isolation_rejects_key_from_other_org(tmp_path):
    store = MemoryAuthStore()
    store.upsert_org(ORG_B, "org-b")
    clock = FakeClock()
    user_a = store.create_local_user(DEFAULT_ORG_ID, "a@org-a.test", hash_password("pw-123456"), role="admin")
    key_a, row_a = _seed_key(store, user_a, "personal", clock())
    assert row_a.org_id == DEFAULT_ORG_ID

    assert authenticate_bearer(store, DEFAULT_ORG_ID, f"Bearer {key_a}", clock()) is not None
    assert authenticate_bearer(store, ORG_B, f"Bearer {key_a}", clock()) is None

    app_b, _, _ = _make_app(tmp_path, store=store, org_id=ORG_B, clock=clock)
    client_b = TestClient(app_b, base_url="http://localhost:3100")
    resp = client_b.get("/api/v1/sessions", headers={"Authorization": f"Bearer {key_a}"})
    assert resp.status_code == 401
    assert resp.headers["www-authenticate"] == "Bearer"


def test_plain_http_refused_with_421_when_public_url_is_https(tmp_path):
    app, store, clock = _make_app(tmp_path, public_url="https://cinipal.example.test", dev_insecure=False)
    user = store.create_local_user(DEFAULT_ORG_ID, "ada@example.test", hash_password("pw-123456"), role="member")
    plain, _ = _seed_key(store, user, "personal", clock())
    client = TestClient(app, base_url="https://cinipal.example.test")

    # Missing X-Forwarded-Proto: https -> 421.
    no_proto = client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {plain}"})
    assert no_proto.status_code == 421

    http_proto = client.get(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {plain}", "X-Forwarded-Proto": "http"},
    )
    assert http_proto.status_code == 421

    # With X-Forwarded-Proto: https -> 200.
    ok = client.get(
        "/api/v1/sessions",
        headers={"Authorization": f"Bearer {plain}", "X-Forwarded-Proto": "https"},
    )
    assert ok.status_code == 200


def test_plain_key_never_appears_in_logs(tmp_path, caplog):
    app, store, clock = _make_app(tmp_path)
    user = store.create_local_user(DEFAULT_ORG_ID, "ada@example.test", hash_password("pw-123456"), role="member")
    seed_plain, _ = _seed_key(store, user, "personal", clock())
    client = TestClient(app, base_url="http://localhost:3100")

    with caplog.at_level(logging.DEBUG):
        created = client.post("/api/v1/keys", json={"kind": "personal"},
                              headers={"Authorization": f"Bearer {seed_plain}"})
        assert created.status_code == 201
        new_plain = created.json()["plain_key"]
        new_id = created.json()["id"]
        assert client.get("/api/v1/sessions", headers={"Authorization": f"Bearer {new_plain}"}).status_code == 200
        assert client.post(f"/api/v1/keys/{new_id}/revoke",
                           headers={"Authorization": f"Bearer {new_plain}"}).status_code == 200

    assert seed_plain not in caplog.text
    assert new_plain not in caplog.text
