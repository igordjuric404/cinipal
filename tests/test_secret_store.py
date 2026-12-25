"""Unit and API tests for M02-02: encrypted secret store and unified org DEK crypto."""

from __future__ import annotations

import logging
import os
import re
import stat
import uuid

import pytest
from conftest import ROOT
from cryptography.hazmat.primitives.keywrap import aes_key_unwrap, aes_key_wrap
from fastapi.testclient import TestClient

from common.crypto import (
    CryptoConfigError,
    DecryptionError,
    EnvelopeCrypto,
    KeyNotFoundError,
    KmsKekProvider,
    LocalFileKekProvider,
    kek_provider_from_env,
)
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore
from secrets_store import (
    CallerNotAllowedError,
    MemorySecretRepo,
    SecretDecryptionError,
    SecretNotActiveError,
    SecretRecord,
    SecretRevokedError,
    SecretStore,
    SecretStoreError,
)

ORG_A = DEFAULT_ORG_ID
ORG_B = "00000000-0000-4000-8000-000000000002"


class FakeKmsClient:
    """In-memory fake KMS implementing RFC 3394 wrap/unwrap and recording calls."""

    def __init__(self) -> None:
        self._keys: dict[str, bytes] = {}
        self.wrap_calls: list[str] = []
        self.unwrap_calls: list[str] = []

    def _key_for(self, key_id: str) -> bytes:
        if key_id not in self._keys:
            self._keys[key_id] = os.urandom(32)
        return self._keys[key_id]

    def wrap_key(self, key_id: str, plaintext: bytes) -> bytes:
        self.wrap_calls.append(key_id)
        return aes_key_wrap(self._key_for(key_id), plaintext)

    def unwrap_key(self, key_id: str, ciphertext: bytes) -> bytes:
        self.unwrap_calls.append(key_id)
        return aes_key_unwrap(self._key_for(key_id), ciphertext)


def _make_store(tmp_path) -> tuple[SecretStore, MemorySecretRepo, EnvelopeCrypto]:
    kek_path = tmp_path / "cinipal.kek"
    provider = LocalFileKekProvider(kek_path)
    crypto = EnvelopeCrypto(provider)
    repo = MemorySecretRepo()
    return SecretStore(crypto, repo), repo, crypto


def test_local_key_file_created_with_0600_permissions(tmp_path):
    kek_path = tmp_path / "keys" / "master.kek"
    assert not kek_path.exists()

    provider = LocalFileKekProvider(kek_path)
    assert kek_path.is_file()
    mode = stat.S_IMODE(kek_path.stat().st_mode)
    assert mode == 0o600

    # Reloading the same file yields the same kek_id and can unwrap keys wrapped before.
    dek = os.urandom(32)
    wrapped = provider.wrap_key(dek)
    reloaded = LocalFileKekProvider(kek_path)
    assert reloaded.kek_id == provider.kek_id
    assert reloaded.unwrap_key(wrapped, reloaded.kek_id) == dek


def test_kek_provider_selection_local_vs_kms(tmp_path):
    kek_path = tmp_path / "local.kek"
    local = kek_provider_from_env({"CINIPAL_KEK_FILE": str(kek_path)})
    assert isinstance(local, LocalFileKekProvider)
    assert stat.S_IMODE(kek_path.stat().st_mode) == 0o600

    fake_kms = FakeKmsClient()
    kms = kek_provider_from_env(
        {"CINIPAL_KMS_KEY_ID": "alias/cinipal-prod", "CINIPAL_KEK_FILE": str(kek_path)},
        kms_client=fake_kms,
    )
    assert isinstance(kms, KmsKekProvider)

    crypto = EnvelopeCrypto(kms)
    store = SecretStore(crypto)
    conn_id = str(uuid.uuid4())
    v = store.put(ORG_A, conn_id, "read", b"kms-protected-secret")
    assert store.get_for_use(v.secret_id, "tool_server") == b"kms-protected-secret"
    assert fake_kms.wrap_calls == ["alias/cinipal-prod"]
    assert fake_kms.unwrap_calls == ["alias/cinipal-prod", "alias/cinipal-prod"]

    with pytest.raises(CryptoConfigError):
        kek_provider_from_env({"CINIPAL_KMS_KEY_ID": "alias/missing-client"}, kms_client=None)

    with pytest.raises(CryptoConfigError):
        kek_provider_from_env({})


def test_put_and_get_for_use_round_trip_and_no_plaintext_in_storage(tmp_path):
    store, repo, crypto = _make_store(tmp_path)
    conn_id = str(uuid.uuid4())
    plaintext = b"super-secret-api-token-987654321"

    v1 = store.put(ORG_A, conn_id, "read", plaintext)
    assert int(v1) == 1
    assert store.get_for_use(v1.secret_id, "tool_server") == plaintext

    # Plain SELECT equivalent: raw stored row holds only ciphertext + key_id, never plaintext.
    raw_row = repo.get_by_id(v1.secret_id)
    assert raw_row is not None
    assert plaintext not in raw_row.ciphertext
    assert raw_row.key_id

    # org_keys stores only wrapped_dek, never plaintext or raw DEK.
    org_key = crypto.key_repo.get_by_id(ORG_A, raw_row.key_id)
    assert org_key is not None
    assert len(org_key.wrapped_dek) > 32
    assert plaintext not in org_key.wrapped_dek


def test_gcm_tag_check_wrong_key_wrong_aad_and_flipped_byte(tmp_path):
    store, repo, crypto = _make_store(tmp_path)
    conn_id = str(uuid.uuid4())
    v1 = store.put(ORG_A, conn_id, "read", b"integrity-checked-secret")
    row = repo.get_by_id(v1.secret_id)
    assert row is not None

    # Wrong org_id (AAD mismatch) raises.
    with pytest.raises(SecretDecryptionError):
        store.get_for_use(v1.secret_id, "tool_server", org_id=ORG_B)

    # Wrong key_id raises.
    other_key = crypto.rotate_dek(ORG_A)
    with pytest.raises(DecryptionError):
        crypto.decrypt_with_key(ORG_A, "secret", row.id, other_key.id, row.ciphertext)

    # Unknown key_id raises.
    with pytest.raises(KeyNotFoundError):
        crypto.decrypt_with_key(ORG_A, "secret", row.id, str(uuid.uuid4()), row.ciphertext)

    # Wrong record_id (AAD mismatch) raises.
    with pytest.raises(DecryptionError):
        crypto.decrypt_with_key(ORG_A, "secret", str(uuid.uuid4()), row.key_id, row.ciphertext)

    # Flipped byte in ciphertext raises GCM tag mismatch.
    tampered = bytearray(row.ciphertext)
    tampered[-1] ^= 0x01
    repo.rows[row.id] = SecretRecord(
        id=row.id,
        org_id=row.org_id,
        connection_id=row.connection_id,
        purpose=row.purpose,
        version=row.version,
        ciphertext=bytes(tampered),
        key_id=row.key_id,
        status=row.status,
        created_at=row.created_at,
        revoked_at=row.revoked_at,
    )
    with pytest.raises(SecretDecryptionError):
        store.get_for_use(v1.secret_id, "tool_server")


def test_kek_rotation_rewraps_org_keys_in_o1_without_reencrypting_secrets(tmp_path):
    store, repo, crypto = _make_store(tmp_path)
    conn_id = str(uuid.uuid4())
    v1 = store.put(ORG_A, conn_id, "read", b"before-kek-rotation")
    original_ct = repo.get_by_id(v1.secret_id).ciphertext

    new_provider = LocalFileKekProvider(tmp_path / "rotated.kek")
    rewrapped = crypto.rotate_kek(new_provider)
    assert rewrapped == 1

    # Secret ciphertext is untouched; decrypting still succeeds under the new KEK.
    assert repo.get_by_id(v1.secret_id).ciphertext == original_ct
    assert store.get_for_use(v1.secret_id, "tool_server") == b"before-kek-rotation"


def test_envelope_encrypt_decrypt_self_contained_for_m17_01(tmp_path):
    _, _, crypto = _make_store(tmp_path)
    rec_id = str(uuid.uuid4())
    token = crypto.encrypt(ORG_A, "evidence", rec_id, b"customer log line")
    assert b"customer log line" not in token
    assert crypto.decrypt(ORG_A, "evidence", rec_id, token) == b"customer log line"

    with pytest.raises((DecryptionError, KeyNotFoundError)):
        crypto.decrypt(ORG_B, "evidence", rec_id, token)
    with pytest.raises(DecryptionError):
        crypto.decrypt(ORG_A, "other_table", rec_id, token)


def test_caller_allow_list_enforced(tmp_path):
    store, _, _ = _make_store(tmp_path)
    conn_id = str(uuid.uuid4())
    read_v = store.put(ORG_A, conn_id, "read", b"read-token")
    write_v = store.put(ORG_A, conn_id, "write", b"write-token")

    assert store.get_for_use(read_v.secret_id, "tool_server") == b"read-token"
    with pytest.raises(CallerNotAllowedError):
        store.get_for_use(read_v.secret_id, "action_executor")
    with pytest.raises(CallerNotAllowedError):
        store.get_for_use(read_v.secret_id, "agent")

    assert store.get_for_use(write_v.secret_id, "action_executor") == b"write-token"
    with pytest.raises(CallerNotAllowedError):
        store.get_for_use(write_v.secret_id, "tool_server")


def test_revoke_all_zeroes_ciphertext_blocks_reads_and_refuses_reactivation(tmp_path):
    store, repo, crypto = _make_store(tmp_path)
    conn_a = str(uuid.uuid4())
    conn_b = str(uuid.uuid4())

    a_read = store.put(ORG_A, conn_a, "read", b"conn-a-read-secret")
    a_write = store.put(ORG_A, conn_a, "write", b"conn-a-write-secret")
    b_read = store.put(ORG_A, conn_b, "read", b"conn-b-read-secret")

    revoked_count = store.revoke_all(conn_a, org=ORG_A)
    assert revoked_count == 2
    assert repo.get_connection_status(conn_a) == "credentials_revoked"

    # No active row remains for conn_a and ciphertext is zeroed.
    conn_a_rows = repo.list_for_connection(conn_a, org_id=ORG_A)
    assert all(r.status == "revoked" for r in conn_a_rows)
    assert all(r.revoked_at is not None for r in conn_a_rows)
    assert all(r.ciphertext == b"\x00" * len(r.ciphertext) and len(r.ciphertext) > 0 for r in conn_a_rows)

    # Every later get_for_use fails.
    with pytest.raises(SecretRevokedError):
        store.get_for_use(a_read.secret_id, "tool_server")
    with pytest.raises(SecretRevokedError):
        store.get_for_use(a_write.secret_id, "action_executor")

    # A revoked secret cannot be re-activated.
    with pytest.raises(SecretRevokedError):
        store.activate(a_read)
    with pytest.raises(SecretRevokedError):
        store.activate(int(a_read), connection=conn_a, purpose="read", org=ORG_A)

    # Revoking conn_a does not touch conn_b or org_keys.
    assert store.get_for_use(b_read.secret_id, "tool_server") == b"conn-b-read-secret"
    assert crypto.key_repo.get_active(ORG_A) is not None

    # A new credential requires a new version.
    a_read_v2 = store.put(ORG_A, conn_a, "read", b"conn-a-read-v2")
    assert int(a_read_v2) == 2
    assert store.get_for_use(a_read_v2.secret_id, "tool_server") == b"conn-a-read-v2"


def test_activate_and_rollback_lifecycle(tmp_path):
    store, repo, _ = _make_store(tmp_path)
    conn_id = str(uuid.uuid4())

    v1 = store.put(ORG_A, conn_id, "read", b"cred-v1")
    v2 = store.put(ORG_A, conn_id, "read", b"cred-v2")
    assert int(v1) == 1
    assert int(v2) == 2

    # v1 is previous, v2 is active.
    with pytest.raises(SecretNotActiveError):
        store.get_for_use(v1.secret_id, "tool_server")
    assert store.get_for_use(v2.secret_id, "tool_server") == b"cred-v2"

    # Rollback restores v1.
    restored = store.rollback(conn_id, "read", org=ORG_A)
    assert restored is not None
    assert int(restored) == 1
    assert store.get_for_use(v1.secret_id, "tool_server") == b"cred-v1"
    with pytest.raises(SecretNotActiveError):
        store.get_for_use(v2.secret_id, "tool_server")

    # Explicit activate(v2) switches back to v2.
    store.activate(v2)
    assert store.get_for_use(v2.secret_id, "tool_server") == b"cred-v2"

    # Rollback when there is no previous version leaves no active secret.
    conn_single = str(uuid.uuid4())
    only_v = store.put(ORG_A, conn_single, "read", b"only-version")
    assert store.rollback(conn_single, "read", org=ORG_A) is None
    with pytest.raises(SecretNotActiveError):
        store.get_for_use(only_v.secret_id, "tool_server")
    assert all(r.status != "active" for r in repo.list_for_connection(conn_single, org_id=ORG_A))


def test_plaintext_never_appears_in_logs_or_exception_text(tmp_path, caplog):
    marker = "CINIPAL_MARKER_SECRET_7749201_DO_NOT_LEAK"
    kek_path = tmp_path / "kek"

    class ExplodingCrypto(EnvelopeCrypto):
        def encrypt_with_key(self, org_id, purpose, record_id, plaintext):
            raise RuntimeError(f"boom while handling {plaintext.decode()}")

    provider = LocalFileKekProvider(kek_path)
    normal_store = SecretStore(EnvelopeCrypto(provider))
    exploding_store = SecretStore(ExplodingCrypto(provider))
    conn_id = str(uuid.uuid4())

    with caplog.at_level(logging.DEBUG, logger="cinipal.secrets_store"):
        v1 = normal_store.put(ORG_A, conn_id, "read", marker.encode())
        assert normal_store.get_for_use(v1.secret_id, "tool_server") == marker.encode()
        normal_store.revoke_all(conn_id, org=ORG_A)

        with pytest.raises(SecretStoreError) as exc_info:
            exploding_store.put(ORG_A, conn_id, "read", marker.encode())

    assert marker not in str(exc_info.value)
    assert "[redacted]" in str(exc_info.value)
    assert marker not in caplog.text


def test_revoke_api_route_requires_admin_and_revokes_connection(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    auth_store = MemoryAuthStore()
    auth_store.set_org_sign_in(ORG_A, local_sign_in_enabled=True)
    admin = auth_store.create_local_user(ORG_A, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    member = auth_store.create_local_user(ORG_A, "member@example.test", hash_password("member-pass-1234"), role="member")
    assert admin.role == "admin"
    assert member.role == "member"

    secret_store, repo, _ = _make_store(tmp_path)
    conn_target = str(uuid.uuid4())
    conn_other = str(uuid.uuid4())
    target_v = secret_store.put(ORG_A, conn_target, "read", b"target-secret")
    other_v = secret_store.put(ORG_A, conn_other, "read", b"other-secret")

    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth_store, ORG_A, secret_store=secret_store)
    assert check_route_permissions(app) == []

    # Unauthenticated -> 401
    anon = TestClient(app, base_url=settings.public_url)
    resp = anon.post(f"/connections/{conn_target}/credentials/revoke")
    assert resp.status_code == 401

    def _login(email: str, password: str) -> tuple[TestClient, str]:
        client = TestClient(app, base_url=settings.public_url)
        assert client.get("/auth/providers").status_code == 200
        csrf = client.cookies.get("cinipal_csrf", "")
        r = client.post("/auth/local/login", json={"email": email, "password": password}, headers={"X-CSRF-Token": csrf})
        assert r.status_code == 200
        return client, client.cookies.get("cinipal_csrf", "")

    # Member -> 403
    member_client, member_csrf = _login("member@example.test", "member-pass-1234")
    resp = member_client.post(
        f"/connections/{conn_target}/credentials/revoke",
        headers={"X-CSRF-Token": member_csrf},
    )
    assert resp.status_code == 403
    assert secret_store.get_for_use(target_v.secret_id, "tool_server") == b"target-secret"

    # Admin with invalid UUID -> 400
    admin_client, admin_csrf = _login("admin@example.test", "admin-pass-1234")
    bad_resp = admin_client.post(
        "/connections/not-a-uuid/credentials/revoke",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert bad_resp.status_code == 400

    # Admin with valid connection id -> 200 and credentials revoked
    ok_resp = admin_client.post(
        f"/connections/{conn_target}/credentials/revoke",
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body == {
        "connection_id": conn_target,
        "status": "credentials_revoked",
        "revoked_count": 1,
    }
    assert repo.get_connection_status(conn_target) == "credentials_revoked"
    with pytest.raises(SecretRevokedError):
        secret_store.get_for_use(target_v.secret_id, "tool_server")
    assert secret_store.get_for_use(other_v.secret_id, "tool_server") == b"other-secret"


def test_migration_0202_schema_and_constraints():
    migration = ROOT / "db" / "migrations" / "0202_secret_store.sql"
    assert migration.is_file()
    sql = migration.read_text(encoding="utf-8")

    assert re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+org_keys\b", sql, re.IGNORECASE)
    assert re.search(r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+secrets\b", sql, re.IGNORECASE)
    assert re.search(r"UNIQUE\s*\(\s*org_id\s*,\s*version\s*\)", sql, re.IGNORECASE)
    assert re.search(r"UNIQUE\s*\(\s*connection_id\s*,\s*purpose\s*,\s*version\s*\)", sql, re.IGNORECASE)
    assert "REFERENCES org_keys(id)" in sql
