"""Unit tests for M02-02: envelope encryption, credential versions, revocation and redaction."""

import logging
import os
import stat
import uuid
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from common.crypto import (
    CiphertextAuthenticationError,
    EnvelopeCipher,
    KmsKeyProvider,
    LocalKekProvider,
    MemoryOrgKeyRepository,
    key_provider_from_env,
    read_or_create_kek,
)
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore
from secrets_store import (
    InMemorySecretStore,
    SecretAccessDeniedError,
    SecretDecryptionError,
    SecretInactiveError,
    SecretRevokedError,
    redact,
)

ORG = DEFAULT_ORG_ID
CONN_A = "00000000-0000-4000-8000-00000000a001"
CONN_B = "00000000-0000-4000-8000-00000000b001"
MARKER = b"integration-token-MARKER-9f27c1"


def memory_store() -> InMemorySecretStore:
    return InMemorySecretStore.with_local_key(b"\x11" * 32)


def test_put_get_round_trip_and_raw_row_has_only_ciphertext_and_key_id():
    store = memory_store()
    version = store.put(ORG, CONN_A, "read", MARKER)

    assert version == 1
    row = store.active_secret(CONN_A, "read", org_id=ORG)
    assert row is not None
    assert row.version == 1
    assert row.key_id
    assert row.ciphertext
    assert row.ciphertext != MARKER
    assert MARKER not in row.ciphertext
    assert store.get_for_use(row.id, "tool_server") == MARKER
    assert store.get_for_use(version, "tool_server") == MARKER


def test_caller_allowlist_separates_read_and_write_credentials():
    store = memory_store()
    store.put(ORG, CONN_A, "read", b"read-token")
    store.put(ORG, CONN_A, "write", b"write-token")
    read_row = store.active_secret(CONN_A, "read", org_id=ORG)
    write_row = store.active_secret(CONN_A, "write", org_id=ORG)

    assert store.get_for_use(read_row.id, "tool_server") == b"read-token"
    assert store.get_for_use(write_row.id, "action_executor") == b"write-token"
    with pytest.raises(SecretAccessDeniedError):
        store.get_for_use(read_row.id, "action_executor")
    with pytest.raises(SecretAccessDeniedError):
        store.get_for_use(write_row.id, "tool_server")


def test_gcm_tag_check_flipped_byte_wrong_key_and_wrong_org_aad_all_raise():
    store = memory_store()
    store.put(ORG, CONN_A, "read", MARKER)
    row = store.active_secret(CONN_A, "read", org_id=ORG)

    tampered = bytearray(row.ciphertext)
    tampered[-1] ^= 1
    store.rows[row.id] = replace(row, ciphertext=bytes(tampered))
    with pytest.raises(SecretDecryptionError) as err:
        store.get_for_use(row.id, "tool_server")
    assert MARKER.decode() not in str(err.value)

    # Restore the ciphertext but point the row at a different valid DEK: the tag must fail.
    other_dek = os.urandom(32)
    provider = store.cipher.provider
    wrong_key_id = str(uuid.uuid4())
    store.cipher.keys.rows[wrong_key_id] = {
        "id": wrong_key_id,
        "org_id": ORG,
        "version": 99,
        "wrapped_dek": provider.wrap(other_dek),
        "kek_id": provider.kek_id,
        "status": "previous",
    }
    store.rows[row.id] = replace(row, key_id=wrong_key_id)
    with pytest.raises(SecretDecryptionError):
        store.get_for_use(row.id, "tool_server")

    encrypted = store.cipher.encrypt(ORG, "secret", "record-1", MARKER)
    with pytest.raises(CiphertextAuthenticationError):
        store.cipher.decrypt(encrypted.key_id, "00000000-0000-4000-8000-000000000099", "secret", "record-1",
                             encrypted.ciphertext)


def test_rollback_reactivates_previous_version_and_without_one_leaves_no_active_secret():
    store = memory_store()
    store.put(ORG, CONN_A, "read", b"first-token")
    first = store.active_secret(CONN_A, "read", org_id=ORG)
    store.put(ORG, CONN_A, "read", b"second-token")

    assert store.active_secret(CONN_A, "read", org_id=ORG).version == 2
    assert store.rollback(CONN_A, "read", org_id=ORG) == 1
    restored = store.active_secret(CONN_A, "read", org_id=ORG)
    assert restored.id == first.id
    assert store.get_for_use(restored.id, "tool_server") == b"first-token"

    store.put(ORG, CONN_B, "read", b"only-token")
    assert store.rollback(CONN_B, "read", org_id=ORG) is None
    assert store.active_secret(CONN_B, "read", org_id=ORG) is None


def test_activate_restores_a_non_revoked_version_by_the_handle_returned_from_put():
    store = memory_store()
    first_version = store.put(ORG, CONN_A, "read", b"first-token")
    first_row = store.active_secret(CONN_A, "read", org_id=ORG)
    second_version = store.put(ORG, CONN_A, "read", b"second-token")
    second_row = store.active_secret(CONN_A, "read", org_id=ORG)

    assert first_version == 1
    assert second_version == 2
    assert store.activate(first_version) == 1
    assert store.active_secret(CONN_A, "read", org_id=ORG).id == first_row.id
    assert store.get_for_use(first_version, "tool_server") == b"first-token"
    with pytest.raises(SecretInactiveError):
        store.get_for_use(second_row.id, "tool_server")


def test_revoke_all_erases_ciphertext_blocks_use_and_reactivation_but_not_other_connection():
    store = memory_store()
    store.put(ORG, CONN_A, "read", MARKER)
    store.put(ORG, CONN_A, "write", b"write-token")
    store.put(ORG, CONN_B, "read", b"other-connection-token")
    revoked_row = store.active_secret(CONN_A, "read", org_id=ORG)
    other_row = store.active_secret(CONN_B, "read", org_id=ORG)

    assert store.revoke_all(CONN_A, org_id=ORG) == 2
    rows = store.list_connection_secrets(CONN_A, org_id=ORG)
    assert rows
    assert all(row.status == "revoked" for row in rows)
    assert all(row.ciphertext == b"" for row in rows)
    assert all(row.revoked_at is not None for row in rows)
    assert store.connection_status(CONN_A) == "credentials_revoked"

    with pytest.raises(SecretRevokedError) as err:
        store.get_for_use(revoked_row.id, "tool_server")
    assert MARKER.decode() not in str(err.value)
    with pytest.raises(SecretRevokedError):
        store.activate(CONN_A, "read", 1)

    assert store.active_secret(CONN_B, "read", org_id=ORG).status == "active"
    assert store.get_for_use(other_row.id, "tool_server") == b"other-connection-token"


def test_new_version_can_be_put_after_revocation_and_has_next_version_number():
    store = memory_store()
    assert store.put(ORG, CONN_A, "read", b"old-token") == 1
    store.revoke_all(CONN_A, org_id=ORG)

    assert store.put(ORG, CONN_A, "read", b"new-token") == 2
    row = store.active_secret(CONN_A, "read", org_id=ORG)
    assert row.version == 2
    assert store.get_for_use(row.id, "tool_server") == b"new-token"


def test_kek_rotation_rewraps_org_keys_without_reencrypting_secret_rows():
    old_provider = LocalKekProvider(b"\x21" * 32)
    new_provider = LocalKekProvider(b"\x22" * 32)
    keys = MemoryOrgKeyRepository()
    cipher = EnvelopeCipher(keys, old_provider)
    store = InMemorySecretStore(cipher)
    store.put(ORG, CONN_A, "read", MARKER)
    row_before = store.active_secret(CONN_A, "read", org_id=ORG)

    assert cipher.rewrap_org_keys(ORG, old_provider, new_provider) == 1
    cipher.provider = new_provider

    row_after = store.active_secret(CONN_A, "read", org_id=ORG)
    assert row_after.ciphertext == row_before.ciphertext
    assert keys.rows[row_after.key_id]["kek_id"] == new_provider.kek_id
    assert store.get_for_use(row_after.id, "tool_server") == MARKER


def test_key_file_is_created_with_mode_0600_and_rereading_returns_same_key(tmp_path):
    path = tmp_path / "keys" / "kek"
    first = read_or_create_kek(path)

    assert len(first) == 32
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_or_create_kek(path) == first


class FakeKms:
    def __init__(self):
        self.calls = []

    def wrap_key(self, key_id, plaintext):
        self.calls.append(("wrap", key_id))
        return b"KMSWRAP" + plaintext

    def unwrap_key(self, key_id, wrapped):
        self.calls.append(("unwrap", key_id))
        assert wrapped.startswith(b"KMSWRAP")
        return wrapped[len(b"KMSWRAP"):]


def test_key_provider_selection_local_file_and_fake_kms(tmp_path):
    local_path = tmp_path / "local-kek"
    local = key_provider_from_env({"CINIPAL_KEK_FILE": str(local_path), "CINIPAL_KMS_KEY_ID": ""})
    assert isinstance(local, LocalKekProvider)
    assert local_path.exists()

    fake = FakeKms()
    kms = key_provider_from_env({"CINIPAL_KMS_KEY_ID": "arn:test:kms:key"}, kms_client=fake)
    assert isinstance(kms, KmsKeyProvider)
    keys = MemoryOrgKeyRepository()
    store = InMemorySecretStore(EnvelopeCipher(keys, kms))
    store.put(ORG, CONN_A, "read", MARKER)
    row = store.active_secret(CONN_A, "read", org_id=ORG)
    assert store.get_for_use(row.id, "tool_server") == MARKER
    assert ("wrap", "arn:test:kms:key") in fake.calls
    assert ("unwrap", "arn:test:kms:key") in fake.calls


def test_redact_removes_configured_secret_values_and_token_shapes(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "exact-secret-marker")
    assert "exact-secret-marker" not in redact("token exact-secret-marker and xoxb-1234-abcd")
    assert "[redacted]" in redact("xoxb-1234-abcd")


def test_exception_text_and_logs_never_contain_plaintext_marker(caplog):
    store = memory_store()
    store.put(ORG, CONN_A, "read", MARKER)
    row = store.active_secret(CONN_A, "read", org_id=ORG)
    store.revoke_all(CONN_A, org_id=ORG)

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SecretRevokedError) as err:
            store.get_for_use(row.id, "tool_server")
    assert MARKER.decode() not in str(err.value)
    assert MARKER.decode() not in caplog.text


def test_migration_secret_store_tables_constraints_and_indexes():
    sql = open("db/migrations/0202_secret_store.sql", encoding="utf-8").read().lower()
    compact = " ".join(sql.split())

    assert "create table if not exists org_keys" in compact
    assert "create table if not exists secrets" in compact
    assert "wrapped_dek bytea not null" in compact
    assert "ciphertext bytea not null" in compact
    assert "unique (org_id, version)" in compact
    assert "unique (connection_id, purpose, version)" in compact
    assert "status in ('active', 'previous', 'retired')" in compact
    assert "purpose in ('read', 'write', 'mcp_auth')" in compact
    assert "references org_keys(id)" in compact
    assert "foreign key" not in compact.split("connection_id uuid", 1)[1].split(",", 1)[0]


def _signed_in_client(app, email: str, password: str) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100", follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    response = client.post("/auth/local/login", json={"email": email, "password": password},
                           headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    return client


def _post_with_csrf(client: TestClient, path: str):
    return client.post(path, headers={"X-CSRF-Token": client.cookies.get("cinipal_csrf", "")})


def test_revoke_api_is_admin_only_revokes_store_and_never_returns_plaintext(tmp_path, caplog):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    auth_store = MemoryAuthStore()
    auth_store.set_org_sign_in(ORG, local_sign_in_enabled=True)
    secret_store = memory_store()
    secret_store.put(ORG, CONN_A, "read", MARKER)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth_store, ORG, secret_store=secret_store)
    assert check_route_permissions(app) == []
    auth_store.create_local_user(ORG, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    auth_store.create_local_user(ORG, "member@example.test", hash_password("member-pass-1234"), role="member")

    member = _signed_in_client(app, "member@example.test", "member-pass-1234")
    path = f"/api/v1/connections/{CONN_A}/credentials/revoke"
    assert _post_with_csrf(member, path).status_code == 403
    assert secret_store.active_secret(CONN_A, "read", org_id=ORG) is not None

    admin = _signed_in_client(app, "admin@example.test", "admin-pass-1234")
    with caplog.at_level(logging.DEBUG):
        response = _post_with_csrf(admin, path)
    assert response.status_code == 200
    assert response.json() == {"id": CONN_A, "credentials_revoked": True, "revoked_count": 1}
    assert MARKER.decode() not in response.text
    assert MARKER.decode() not in caplog.text
    assert all(row.status == "revoked" for row in secret_store.list_connection_secrets(CONN_A, org_id=ORG))
