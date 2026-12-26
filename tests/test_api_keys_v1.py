"""Unit tests for M11-02 API keys: hash-only storage, show-once, immediate revoke, surface scopes, log redaction."""

import hashlib
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


def _setup():
    store = MemoryAuthStore()
    admin = store.create_local_user(ORG_ID, "admin@example.com", "hash-a", role="admin")
    member = store.create_local_user(ORG_ID, "member@example.com", "hash-m", role="member")

    admin_plain = generate_api_key("personal")
    store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=ORG_ID,
            kind="personal",
            owner_user_id=admin.id,
            prefix=key_prefix(admin_plain),
            key_hash=hash_api_key(admin_plain),
            created_by=admin.id,
            created_at=NOW,
        )
    )
    member_plain = generate_api_key("personal")
    store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=ORG_ID,
            kind="personal",
            owner_user_id=member.id,
            prefix=key_prefix(member_plain),
            key_hash=hash_api_key(member_plain),
            created_by=member.id,
            created_at=NOW,
        )
    )
    app = create_app(auth_store=store, org_id=ORG_ID, clock=lambda: NOW)
    client = TestClient(app)
    return store, client, admin, member, admin_plain, member_plain


def test_show_once_hash_only_storage_and_log_redaction(caplog):
    store, client, _admin, _member, admin_plain, _member_plain = _setup()

    with caplog.at_level(logging.INFO, logger="cinipal.api.auth"):
        resp = client.post(
            "/api/v1/api-keys",
            headers={"Authorization": f"Bearer {admin_plain}"},
            json={"kind": "personal", "name": "ci-bot"},
        )
    assert resp.status_code == 200
    body = resp.json()
    plain_secret = body["key"]
    assert plain_secret.startswith("nk_personal_")
    assert body["prefix"] == plain_secret[:8]

    # Plaintext secret must never appear in application logs.
    assert plain_secret not in caplog.text

    # Stored row contains only SHA-256 hex digest, never the plaintext secret.
    stored = store.get_api_key(ORG_ID, body["id"])
    assert stored is not None
    assert stored.key_hash == hashlib.sha256(plain_secret.encode()).hexdigest()
    assert plain_secret not in repr(stored)

    # Later GET returns only metadata and prefix, never the secret or key_hash.
    listed = client.get("/api/v1/api-keys", headers={"Authorization": f"Bearer {admin_plain}"})
    assert listed.status_code == 200
    keys = listed.json()["api_keys"]
    match = next(k for k in keys if k["id"] == body["id"])
    assert match["prefix"] == plain_secret[:8]
    assert "key" not in match
    assert "key_hash" not in match


def test_immediate_revoke_with_no_grace_period_and_admin_only_role_check():
    _store, client, _admin, _member, admin_plain, member_plain = _setup()

    created = client.post(
        "/api/v1/api-keys",
        headers={"Authorization": f"Bearer {member_plain}"},
        json={"kind": "personal", "name": "dev-key"},
    ).json()
    target_key = created["key"]
    target_id = created["id"]

    # Request 1 before revoke succeeds.
    before = client.get("/api/v1/api-keys", headers={"Authorization": f"Bearer {target_key}"})
    assert before.status_code == 200

    # Non-admin member cannot revoke a key -> 403 permission_denied.
    denied = client.post(
        f"/api/v1/api-keys/{target_id}/revoke",
        headers={"Authorization": f"Bearer {member_plain}"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    # Admin revokes the key.
    revoked = client.post(
        f"/api/v1/api-keys/{target_id}/revoke",
        headers={"Authorization": f"Bearer {admin_plain}"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None

    # Request 2 immediately after revoke -> 401 unauthenticated (zero grace period).
    after = client.get("/api/v1/api-keys", headers={"Authorization": f"Bearer {target_key}"})
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "unauthenticated"
    assert after.headers.get("www-authenticate") == "Bearer"


def test_surface_scope_matrix_mcp_vs_rest_vs_knowledge():
    _store, client, _admin, _member, admin_plain, _member_plain = _setup()

    mcp_key = client.post(
        "/api/v1/api-keys",
        headers={"Authorization": f"Bearer {admin_plain}"},
        json={"kind": "mcp", "name": "ide-mcp"},
    ).json()["key"]

    # kind=mcp key is rejected with 401 on /api/v1 REST and knowledge routes.
    assert client.get("/api/v1/api-keys", headers={"Authorization": f"Bearer {mcp_key}"}).status_code == 401
    assert client.get("/api/v1/knowledge/files", headers={"Authorization": f"Bearer {mcp_key}"}).status_code == 401
    # kind=mcp key is accepted on /mcp/v2.
    assert client.get("/mcp/v2/ping", headers={"Authorization": f"Bearer {mcp_key}"}).status_code == 200

    # kind=personal key works on /api/v1 REST and knowledge routes, rejected on /mcp/v2.
    assert client.get("/api/v1/knowledge/files", headers={"Authorization": f"Bearer {admin_plain}"}).status_code == 200
    assert client.get("/mcp/v2/ping", headers={"Authorization": f"Bearer {admin_plain}"}).status_code == 401
