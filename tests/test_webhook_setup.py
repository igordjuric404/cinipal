"""Unit tests for M05-02: webhook setup API, one-time tokens, rotation, health checks, and auto-join."""

from __future__ import annotations

import base64
import io
import json
import logging
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID, audit as store_audit, events as store_events
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from control.app import create_app
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.authz import check_route_permissions
from control.ingest.alerts import RedactingAccessLogFormatter
from control.ingest.store import (
    MemoryAlertStore,
    generate_ingest_token,
    hash_ingest_token,
    ingest_token_prefix,
    verify_ingest_token,
)
from control.settings import Settings
from control.store import ApiKey, MemoryAuthStore, User
from secrets_store import SecretStore

ROOT = Path(__file__).resolve().parent.parent


class _FakeSlackError(Exception):
    def __init__(self, response: dict) -> None:
        super().__init__(str(response))
        self.response = response


class _FakeSlackClient:
    def __init__(self, *, mode: str = "ok") -> None:
        self.mode = mode
        self.joined: list[str] = []

    def conversations_join(self, *, channel: str) -> dict:
        if self.mode == "missing_scope_exc":
            raise _FakeSlackError({"ok": False, "error": "missing_scope", "needed": "channels:join"})
        if self.mode == "missing_scope_dict":
            return {"ok": False, "error": "missing_scope", "needed": "channels:join"}
        if self.mode == "already_in_channel":
            self.joined.append(channel)
            return {"ok": False, "error": "already_in_channel"}
        self.joined.append(channel)
        return {"ok": True, "channel": {"id": channel}}


def _seed_user_key(auth_store: MemoryAuthStore, *, role: str) -> tuple[User, str]:
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    user = auth_store.upsert_oidc_user(
        DEFAULT_ORG_ID,
        "https://idp.cinipal.test",
        f"sub-{role}-{uuid.uuid4().hex[:8]}",
        f"{role}@cinipal.test",
    )
    if user.role != role:
        auth_store.set_user_role(DEFAULT_ORG_ID, user.id, role)
        user = auth_store.get_user(DEFAULT_ORG_ID, user.id)
        assert user is not None
    plain = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=DEFAULT_ORG_ID,
            kind="personal",
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=now,
        )
    )
    return user, plain


def _make_client(tmp_path: Path, *, slack_client=None, with_secret_store: bool = False):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>", encoding="utf-8")
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    auth_store = MemoryAuthStore()
    alert_store = MemoryAlertStore()
    secret_store = None
    if with_secret_store:
        kek_file = tmp_path / "kek.b64"
        kek_file.write_text(base64.b64encode(secrets.token_bytes(32)).decode("ascii"), encoding="utf-8")
        crypto = EnvelopeCrypto(LocalFileKekProvider(kek_file), auth_store.db)
        secret_store = SecretStore(crypto, auth_store.db)
    app = create_app(
        settings,
        auth_store,
        DEFAULT_ORG_ID,
        alert_store=alert_store,
        secret_store=secret_store,
        slack_client=slack_client,
    )
    _, admin_key = _seed_user_key(auth_store, role="admin")
    _, member_key = _seed_user_key(auth_store, role="member")
    client = TestClient(app, base_url=settings.public_url)
    return client, app, alert_store, auth_store.db, secret_store, admin_key, member_key


def test_migration_0502_schema() -> None:
    sql = (ROOT / "db" / "migrations" / "0502_alert_webhook_setup.sql").read_text(encoding="utf-8")
    lowered = sql.lower()
    assert "alter table alert_connections" in lowered
    assert "token_prefix" in lowered
    assert "token_created_at" in lowered
    assert "last_health_status" in lowered
    assert "'channel'" in lowered


def test_token_generation_length_encoding_and_hash() -> None:
    token = generate_ingest_token()
    # 32 random bytes base64url (unpadded) is always 43 characters and decodes to 32 bytes.
    assert len(token) == 43
    padded = token + "=" * (-len(token) % 4)
    raw = base64.urlsafe_b64decode(padded.encode("ascii"))
    assert len(raw) == 32
    assert len(ingest_token_prefix(token)) == 8
    stored_hash = hash_ingest_token(token)
    assert verify_ingest_token(token, stored_hash) is True
    assert verify_ingest_token(token[:-1] + ("A" if token[-1] != "A" else "B"), stored_hash) is False


def test_route_permissions_and_admin_gate(tmp_path: Path) -> None:
    client, app, _, _, _, admin_key, member_key = _make_client(tmp_path)
    assert check_route_permissions(app) == []

    # Unauthenticated -> 401
    assert client.get("/api/v1/alert-connections").status_code == 401
    # Member -> 403
    assert client.get(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {member_key}"},
    ).status_code == 403
    # Admin -> 200
    assert client.get(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
    ).status_code == 200


def test_create_returns_token_once_and_stores_encrypted_copy(tmp_path: Path) -> None:
    client, _, alert_store, _, secret_store, admin_key, _ = _make_client(tmp_path, with_secret_store=True)
    assert secret_store is not None

    create_resp = client.post(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
        json={"name": "Grafana Primary", "source": "grafana", "min_severity": "warning"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    token = created["token"]
    assert len(token) == 43
    assert created["token_prefix"] == token[:8]
    assert created["token_created_at"]
    assert created["endpoint_url"] == f"http://localhost:3100/hooks/alerts/{created['id']}"
    assert "token_hash" not in created

    # Encrypted copy stored in M02 SecretStore and linked via token_ref.
    stored = alert_store.get_connection(DEFAULT_ORG_ID, created["id"])
    assert stored is not None
    assert stored.token_ref is not None
    decrypted = secret_store.get_for_use(stored.token_ref, "tool_server", org_id=DEFAULT_ORG_ID)
    assert decrypted.decode("utf-8") == token

    # Second read (GET by id and GET list) must NOT return the token.
    get_resp = client.get(
        f"/api/v1/alert-connections/{created['id']}",
        headers={"Authorization": f"Bearer {admin_key}"},
    )
    assert get_resp.status_code == 200
    fetched = get_resp.json()
    assert "token" not in fetched
    assert "token_hash" not in fetched
    assert fetched["token_prefix"] == token[:8]
    assert fetched["token_created_at"] == created["token_created_at"]

    list_resp = client.get(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
    )
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert "token" not in items[0]
    assert token not in list_resp.text


def test_rotate_token_invalidates_old_token_on_alert_webhook(tmp_path: Path) -> None:
    client, _, _, _, _, admin_key, _ = _make_client(tmp_path)
    created = client.post(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
        json={"name": "Generic Hook", "kind": "generic"},
    ).json()
    cid = created["id"]
    old_token = created["token"]

    sample_alert = {"id": "a-1", "time": "2026-12-25T10:00:00Z", "action": "fire"}
    assert client.post(
        f"/hooks/alerts/{cid}",
        headers={"Authorization": f"Bearer {old_token}"},
        json=sample_alert,
    ).status_code == 200

    rot_resp = client.post(
        f"/api/v1/alert-connections/{cid}/rotate-token",
        headers={"Authorization": f"Bearer {admin_key}"},
    )
    assert rot_resp.status_code == 200
    rotated = rot_resp.json()
    new_token = rotated["token"]
    assert new_token != old_token
    assert rotated["token_prefix"] == new_token[:8]

    # Old token must now fail with 401 on the alert webhook.
    assert client.post(
        f"/hooks/alerts/{cid}",
        headers={"Authorization": f"Bearer {old_token}"},
        json={"id": "a-2", "time": "2026-12-25T10:01:00Z", "action": "fire"},
    ).status_code == 401

    # New token succeeds.
    assert client.post(
        f"/hooks/alerts/{cid}",
        headers={"Authorization": f"Bearer {new_token}"},
        json={"id": "a-2", "time": "2026-12-25T10:01:00Z", "action": "fire"},
    ).status_code == 200


def test_health_check_missing_time_invalid_json_and_valid(tmp_path: Path) -> None:
    client, _, _, _, _, admin_key, _ = _make_client(tmp_path)
    created = client.post(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
        json={"name": "Health Check Hook", "kind": "generic"},
    ).json()
    cid = created["id"]
    headers = {"Authorization": f"Bearer {admin_key}"}

    # Missing `time` returns health-check error naming `time` (REQ-INT-122).
    missing_resp = client.post(
        f"/api/v1/alert-connections/{cid}/test",
        headers=headers,
        json={"id": "evt-1", "action": "fire"},
    )
    assert missing_resp.status_code == 200
    missing_body = missing_resp.json()
    assert missing_body["ok"] is False
    assert missing_body["status"] == "unhealthy"
    assert "time" in missing_body["missing_fields"]
    assert any("time" in err.lower() for err in missing_body["errors"])

    # Invalid raw JSON returns a parse error.
    bad_json_resp = client.post(
        f"/api/v1/alert-connections/{cid}/test",
        headers={**headers, "Content-Type": "application/json"},
        content="{not valid json",
    )
    assert bad_json_resp.status_code == 200
    bad_body = bad_json_resp.json()
    assert bad_body["ok"] is False
    assert bad_body["status"] == "unhealthy"
    assert any("json" in err.lower() for err in bad_body["errors"])

    # Wrapped invalid JSON string (UI textarea format) also returns a parse error.
    wrapped_bad = client.post(
        f"/api/v1/alert-connections/{cid}/test",
        headers=headers,
        json={"payload": "{broken"},
    )
    assert wrapped_bad.status_code == 200
    assert wrapped_bad.json()["ok"] is False
    assert any("json" in err.lower() for err in wrapped_bad.json()["errors"])

    # Valid payload marks connection healthy and returns normalized alert.
    ok_resp = client.post(
        f"/api/v1/alert-connections/{cid}/test",
        headers=headers,
        json={"id": "evt-2", "time": "2026-12-25T10:00:00Z", "action": "fire"},
    )
    assert ok_resp.status_code == 200
    ok_body = ok_resp.json()
    assert ok_body["ok"] is True
    assert ok_body["status"] == "healthy"
    assert ok_body["errors"] == []
    assert ok_body["alerts"][0]["id"] == "evt-2"
    assert ok_body["alerts"][0]["action"] == "fire"

    # Connection read reflects persisted healthy status.
    conn_resp = client.get(f"/api/v1/alert-connections/{cid}", headers=headers)
    assert conn_resp.json()["health_status"] == "healthy"
    assert conn_resp.json()["last_health_errors"] == []


def test_auto_join_channel_webhook_success_401_and_409_missing_scope(tmp_path: Path) -> None:
    fake_slack = _FakeSlackClient(mode="ok")
    client, _, _, db, _, admin_key, _ = _make_client(tmp_path, slack_client=fake_slack)

    created = client.post(
        "/api/v1/alert-connections",
        headers={"Authorization": f"Bearer {admin_key}"},
        json={"name": "Incident Channels Hook", "source": "incident_channel"},
    ).json()
    cid = created["id"]
    token = created["token"]
    assert created["kind"] == "channel"
    assert created["endpoint_url"] == f"http://localhost:3100/hooks/channels/{cid}"
    assert client.post(f"/hooks/alerts/{cid}", headers={"Authorization": f"Bearer {token}"}, json={}).status_code == 401
    vendor = client.post("/api/v1/alert-connections", headers={"Authorization": f"Bearer {admin_key}"},
                         json={"name": "Vendor Alerts", "source": "grafana"}).json()
    assert client.post(f"/hooks/channels/{vendor['id']}", headers={"Authorization": f"Bearer {vendor['token']}"},
                       json={"channelId": "C01234567"}).status_code == 401
    assert client.post(f"/hooks/channels/{cid}", headers={"Authorization": f"Bearer {token}"},
                       json={"channelId": "C01234567", "padding": "x" * 8192}).status_code == 413

    # Bad or missing token -> 401 with empty body.
    bad = client.post(
        f"/hooks/channels/{cid}",
        headers={"Authorization": "Bearer wrong-token"},
        json={"channelId": "C01234567", "channelType": "public"},
    )
    assert bad.status_code == 401
    assert bad.content == b""

    missing_auth = client.post(
        f"/hooks/channels/{cid}",
        json={"channelId": "C01234567", "channelType": "public"},
    )
    assert missing_auth.status_code == 401

    # Valid bearer token joins the channel and records `channel_seen`.
    ok = client.post(
        f"/hooks/channels/{cid}",
        headers={"Authorization": f"Bearer {token}"},
        json={"channelId": "C01234567", "channelType": "public"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["ok"] is True
    assert body["channel_id"] == "C01234567"
    assert body["channel_type"] == "public"
    assert body["joined"] is True
    assert fake_slack.joined == ["C01234567"]

    events = store_events.list_events(db, DEFAULT_ORG_ID, incident_id="C01234567")
    assert any(ev["type"] == "channel_seen" for ev in events)

    # Missing `channels:join` scope (exception form and dict form) -> 409 naming the scope.
    for mode in ("missing_scope_exc", "missing_scope_dict"):
        fake_slack.mode = mode
        resp_409 = client.post(
            f"/hooks/channels/{cid}",
            headers={"Authorization": f"Bearer {token}"},
            json={"channelId": "C09999999", "channelType": "public"},
        )
        assert resp_409.status_code == 409
        err_body = resp_409.json()
        assert "channels:join" in err_body["error"]["message"]
        assert err_body["missing_scope"] == "channels:join"


def test_token_never_appears_in_logs_or_audit_events(tmp_path: Path) -> None:
    fake_slack = _FakeSlackClient(mode="ok")
    client, _, _, db, _, admin_key, _ = _make_client(tmp_path, slack_client=fake_slack)

    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setFormatter(RedactingAccessLogFormatter("%(levelname)s:%(name)s:%(message)s"))
    loggers = [
        logging.getLogger("cinipal.control"),
        logging.getLogger("cinipal.control.alert_connections"),
        logging.getLogger("cinipal.control.channels"),
        logging.getLogger("cinipal.control.access"),
    ]
    for lg in loggers:
        lg.addHandler(handler)
        lg.setLevel(logging.INFO)
    try:
        created = client.post(
            "/api/v1/alert-connections",
            headers={"Authorization": f"Bearer {admin_key}"},
            json={"name": "No Leak Hook", "kind": "generic"},
        ).json()
        cid = created["id"]
        token_1 = created["token"]

        client.post(
            f"/hooks/alerts/{cid}?token={token_1}",
            json={"id": "n-1", "time": "2026-12-25T10:00:00Z", "action": "fire"},
        )
        client.post(
            f"/hooks/channels/{cid}",
            headers={"Authorization": f"Bearer {token_1}"},
            json={"channelId": "C0LEAKCHK", "channelType": "public"},
        )
        rotated = client.post(
            f"/api/v1/alert-connections/{cid}/rotate-token",
            headers={"Authorization": f"Bearer {admin_key}"},
        ).json()
        token_2 = rotated["token"]
    finally:
        for lg in loggers:
            lg.removeHandler(handler)

    log_output = buf.getvalue()
    assert token_1 not in log_output
    assert token_2 not in log_output

    audit_rows = store_audit.list_audit_events(db, DEFAULT_ORG_ID)
    audit_blob = json.dumps(audit_rows, default=str)
    assert token_1 not in audit_blob
    assert token_2 not in audit_blob
