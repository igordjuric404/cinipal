"""Unit tests for M17-01 AES-256 encryption at rest (REQ-DEP-160, D19, D25)."""

from __future__ import annotations

import os
import stat
import uuid

import pytest
from app.store import MemoryStore, events, investigations, ledger, migrate
from conftest import ROOT
from cryptography.hazmat.primitives.keywrap import aes_key_unwrap, aes_key_wrap

from common.crypto import (
    NONCE_BYTES,
    CryptoConfigError,
    DecryptionError,
    EnvelopeCrypto,
    KeyNotFoundError,
    KmsKekProvider,
    LocalFileKekProvider,
    extract_nonce,
    kek_provider_from_env,
)
from scripts import encryption_check as enc_check
from secrets_store import MemorySecretRepo, SecretStore

ORG_A = "00000000-0000-4000-8000-000000000001"
ORG_B = "00000000-0000-4000-8000-000000000002"


class _FakeKms:
    def __init__(self) -> None:
        self._keys: dict[str, bytes] = {}
        self.wrap_calls: list[str] = []
        self.unwrap_calls: list[str] = []

    def _k(self, key_id: str) -> bytes:
        return self._keys.setdefault(key_id, os.urandom(32))

    def wrap_key(self, key_id: str, plaintext: bytes) -> bytes:
        self.wrap_calls.append(key_id)
        return aes_key_wrap(self._k(key_id), plaintext)

    def unwrap_key(self, key_id: str, ciphertext: bytes) -> bytes:
        self.unwrap_calls.append(key_id)
        return aes_key_unwrap(self._k(key_id), ciphertext)


def _crypto(tmp_path, name: str = "kek.key") -> EnvelopeCrypto:
    return EnvelopeCrypto(LocalFileKekProvider(tmp_path / name))


def test_envelope_round_trip_bytes_text_and_json(tmp_path) -> None:
    crypto = _crypto(tmp_path)
    rec = str(uuid.uuid4())

    raw_pt = b"sensitive-customer-payload-42"
    token = crypto.encrypt(ORG_A, "evidence.raw", rec, raw_pt)
    assert raw_pt not in token
    assert crypto.decrypt(ORG_A, "evidence.raw", rec, token) == raw_pt

    text_pt = "SELECT * FROM orders WHERE tenant='acme-corp'"
    text_tok = crypto.encrypt_text(ORG_A, "evidence.query_text", rec, text_pt)
    assert text_pt.encode("utf-8") not in text_tok
    assert crypto.decrypt_text(ORG_A, "evidence.query_text", rec, text_tok) == text_pt

    json_pt = {"lines": ["error on host prod-db-01", "customer=acme"], "count": 2}
    json_tok = crypto.encrypt_json(ORG_A, "evidence.result", rec, json_pt)
    assert b"prod-db-01" not in json_tok
    assert crypto.decrypt_json(ORG_A, "evidence.result", rec, json_tok) == json_pt


def test_nonce_uniqueness_over_10000_encryptions(tmp_path) -> None:
    crypto = _crypto(tmp_path)
    rec = str(uuid.uuid4())
    plaintext = b"identical-plaintext-every-time"

    nonces: set[bytes] = set()
    for _ in range(10_000):
        token = crypto.encrypt(ORG_A, "bench.nonce", rec, plaintext)
        nonce = extract_nonce(token, envelope=True)
        assert len(nonce) == NONCE_BYTES
        nonces.add(nonce)

    assert len(nonces) == 10_000


def test_decrypt_with_wrong_org_id_or_aad_fails(tmp_path) -> None:
    crypto = _crypto(tmp_path)
    rec = str(uuid.uuid4())
    token = crypto.encrypt(ORG_A, "evidence.query_text", rec, b"top-secret-query")

    # Wrong org_id: key does not belong to ORG_B -> KeyNotFoundError (subclass of CryptoError).
    with pytest.raises(KeyNotFoundError):
        crypto.decrypt(ORG_B, "evidence.query_text", rec, token)

    # Even if ORG_B has its own active key, ORG_A's ciphertext cannot decrypt under ORG_B.
    crypto.get_or_create_active_key(ORG_B)
    with pytest.raises(KeyNotFoundError):
        crypto.decrypt(ORG_B, "evidence.query_text", rec, token)

    # Wrong purpose or record_id (same org, same DEK) -> GCM tag mismatch -> DecryptionError.
    with pytest.raises(DecryptionError):
        crypto.decrypt(ORG_A, "wrong.purpose", rec, token)
    with pytest.raises(DecryptionError):
        crypto.decrypt(ORG_A, "evidence.query_text", str(uuid.uuid4()), token)


def test_wrong_kek_and_tampered_ciphertext_fail(tmp_path) -> None:
    provider_a = LocalFileKekProvider(tmp_path / "kek_a.key")
    provider_b = LocalFileKekProvider(tmp_path / "kek_b.key")
    crypto_a = EnvelopeCrypto(provider_a)
    rec = str(uuid.uuid4())
    token = crypto_a.encrypt(ORG_A, "evidence.result", rec, b"customer-log-line")

    # Wrong KEK provider sharing the same org_keys repo cannot unwrap the DEK.
    crypto_wrong = EnvelopeCrypto(provider_b, key_store=crypto_a.key_repo)
    with pytest.raises((KeyNotFoundError, DecryptionError)):
        crypto_wrong.decrypt(ORG_A, "evidence.result", rec, token)

    # Same kek_id with different key bytes fails RFC 3394 unwrap.
    provider_forged = LocalFileKekProvider.from_bytes(os.urandom(32), kek_id=provider_a.kek_id)
    crypto_forged = EnvelopeCrypto(provider_forged, key_store=crypto_a.key_repo)
    with pytest.raises(DecryptionError):
        crypto_forged.decrypt(ORG_A, "evidence.result", rec, token)

    # Flipping any byte in the ciphertext or GCM tag fails authentication.
    tampered = bytearray(token)
    tampered[-1] ^= 0x01
    with pytest.raises(DecryptionError):
        crypto_a.decrypt(ORG_A, "evidence.result", rec, bytes(tampered))


def test_dek_and_kek_rotation_keeps_old_ciphertext_readable(tmp_path) -> None:
    kek_v1 = LocalFileKekProvider(tmp_path / "kek_v1.key")
    kek_v2 = LocalFileKekProvider(tmp_path / "kek_v2.key")
    crypto = EnvelopeCrypto(kek_v1)

    rec1 = str(uuid.uuid4())
    rec2 = str(uuid.uuid4())
    tok_before_dek_rot = crypto.encrypt(ORG_A, "ledger.payload", rec1, b"written-with-dek-v1")

    # Rotate org DEK: new writes use v2, old ciphertext stays readable.
    new_dek_row = crypto.rotate_dek(ORG_A)
    assert new_dek_row.version == 2
    tok_after_dek_rot = crypto.encrypt(ORG_A, "ledger.payload", rec2, b"written-with-dek-v2")
    assert crypto.decrypt(ORG_A, "ledger.payload", rec1, tok_before_dek_rot) == b"written-with-dek-v1"
    assert crypto.decrypt(ORG_A, "ledger.payload", rec2, tok_after_dek_rot) == b"written-with-dek-v2"

    # Rotate KEK in O(1): only org_keys rows are re-wrapped; ciphertext tokens are untouched.
    rewrapped = crypto.rotate_kek(kek_v2)
    assert rewrapped == 2
    for key_row in crypto.key_repo.list_keys(ORG_A):
        assert key_row.kek_id == kek_v2.kek_id

    # Both pre-rotation and post-rotation ciphertexts remain readable under the new KEK.
    assert crypto.decrypt(ORG_A, "ledger.payload", rec1, tok_before_dek_rot) == b"written-with-dek-v1"
    assert crypto.decrypt(ORG_A, "ledger.payload", rec2, tok_after_dek_rot) == b"written-with-dek-v2"

    # Old KEK can no longer unwrap the re-wrapped keys.
    stale_crypto = EnvelopeCrypto(kek_v1, key_store=crypto.key_repo)
    with pytest.raises((KeyNotFoundError, DecryptionError)):
        stale_crypto.decrypt(ORG_A, "ledger.payload", rec1, tok_before_dek_rot)


def test_secret_stored_as_ciphertext_no_plaintext_in_raw_column(tmp_path) -> None:
    kek_path = tmp_path / "cinipal.kek"
    provider = kek_provider_from_env({"CINIPAL_KEK_FILE": str(kek_path)})
    assert stat.S_IMODE(kek_path.stat().st_mode) == 0o600

    crypto = EnvelopeCrypto(provider)
    repo = MemorySecretRepo()
    store = SecretStore(crypto, repo)

    plaintext = b"ghp_live_customer_token_9876543210"
    ver = store.put(ORG_A, str(uuid.uuid4()), "read", plaintext)

    raw_row = repo.get_by_id(ver.secret_id)
    assert raw_row is not None
    assert plaintext not in raw_row.ciphertext
    assert store.get_for_use(ver.secret_id, "tool_server") == plaintext


def test_kms_kek_provider_round_trip() -> None:
    fake_kms = _FakeKms()
    provider = kek_provider_from_env({"CINIPAL_KMS_KEY_ID": "alias/cinipal-at-rest"}, kms_client=fake_kms)
    assert isinstance(provider, KmsKekProvider)

    crypto = EnvelopeCrypto(provider)
    rec = str(uuid.uuid4())
    tok = crypto.encrypt(ORG_A, "evidence.query_text", rec, b"rate(http_requests_total[5m])")
    assert crypto.decrypt(ORG_A, "evidence.query_text", rec, tok) == b"rate(http_requests_total[5m])"
    assert fake_kms.wrap_calls == ["alias/cinipal-at-rest"]


def test_customer_and_tool_text_columns_encrypted_at_rest(tmp_path) -> None:
    crypto = _crypto(tmp_path)
    store = MemoryStore(crypto=crypto)
    inv = investigations.create_investigation(store, ORG_A, slack_channel_id="C_ENC", thread_ts="1700.1")

    query_secret = '{service="checkout-api", customer="acme-secret-tenant"}'
    result_secret = {"lines": ["timeout talking to billing-db-prod-07"]}
    ev = ledger.add_evidence(
        store,
        ORG_A,
        inv["id"],
        source="loki",
        query_text=query_secret,
        result_hash="sha256:abc",
        result=result_secret,
    )
    assert ev["query_text"] == query_secret
    assert ev["result"] == result_secret

    # Inspect raw stored evidence row: plaintext columns are empty, ciphertext columns hold encrypted bytes.
    raw_ev = store.db.evidence[ev["id"]]
    assert raw_ev["query_text"] == ""
    assert raw_ev["result"] == {}
    assert raw_ev["query_text_ciphertext"] is not None
    assert raw_ev["result_ciphertext"] is not None
    assert b"acme-secret-tenant" not in raw_ev["query_text_ciphertext"]
    assert b"billing-db-prod-07" not in raw_ev["result_ciphertext"]

    # Matching evidence ledger entry is also encrypted at rest.
    raw_ledger = store.db.ledger_entries[0]
    assert raw_ledger["payload"] == {}
    assert raw_ledger["payload_ciphertext"] is not None
    assert b"acme-secret-tenant" not in raw_ledger["payload_ciphertext"]

    # Explicit analysis ledger entry and event data are encrypted at rest.
    ledger.append_ledger_entry(
        store,
        ORG_A,
        inv["id"],
        "analysis",
        {"root_cause": "pool exhausted on acme-secret-tenant"},
    )
    raw_analysis = store.db.ledger_entries[1]
    assert raw_analysis["payload"] == {}
    assert b"acme-secret-tenant" not in raw_analysis["payload_ciphertext"]

    events.append_event(
        store,
        ORG_A,
        incident_id="C_ENC",
        investigation_id=inv["id"],
        type_="investigate.done",
        data={"summary": "private customer incident summary"},
    )
    raw_event = store.db.events[0]
    assert raw_event["data"] == {}
    assert raw_event["data_ciphertext"] is not None
    assert b"private customer incident summary" not in raw_event["data_ciphertext"]

    # Transparent reads return original plaintext.
    ev_list = ledger.list_evidence_by_investigation(store, ORG_A, inv["id"])
    assert ev_list[0]["query_text"] == query_secret
    assert ev_list[0]["result"] == result_secret

    entries = ledger.list_ledger_entries(store, ORG_A, inv["id"])
    assert entries[0]["payload"]["query_text"] == query_secret
    assert entries[1]["payload"]["root_cause"] == "pool exhausted on acme-secret-tenant"

    evts = events.list_events(store, ORG_A, incident_id="C_ENC")
    assert evts[0]["data"]["summary"] == "private customer incident summary"

    # Reading encrypted rows without crypto fails closed.
    plain_store = MemoryStore(store.db, crypto=None)
    with pytest.raises(CryptoConfigError):
        ledger.list_evidence_by_investigation(plain_store, ORG_A, inv["id"])
    with pytest.raises(CryptoConfigError):
        ledger.list_ledger_entries(plain_store, ORG_A, inv["id"])
    with pytest.raises(CryptoConfigError):
        events.list_events(plain_store, ORG_A, incident_id="C_ENC")


def test_migration_1701_declares_encrypted_columns() -> None:
    files = {num: path for num, _, path in migrate.list_migration_files(ROOT / "db" / "migrations")}
    assert "1701" in files
    sql = files["1701"].read_text(encoding="utf-8")
    for col in (
        "query_text_ciphertext",
        "result_ciphertext",
        "payload_ciphertext",
        "payload_aad_id",
        "data_ciphertext",
    ):
        assert col in sql


def test_encryption_check_detects_luks_and_rejects_unencrypted() -> None:
    def runner_luks(cmd):
        if cmd[:2] == ["docker", "info"]:
            return enc_check.CommandResult(0, "/var/lib/docker\n")
        if cmd[0] == "findmnt":
            return enc_check.CommandResult(0, "/var/lib/docker /dev/mapper/cinipal-docker ext4\n")
        if cmd[0] == "lsblk":
            return enc_check.CommandResult(0, "crypt cinipal-docker ext4\ndisk sdb crypto_LUKS\n")
        return enc_check.CommandResult(1, "")

    ok_report = enc_check.check_docker_root_encryption(runner=runner_luks)
    assert ok_report.encrypted is True
    assert ok_report.mechanism == "dm-crypt"
    assert ok_report.docker_root_dir == "/var/lib/docker"
    assert ok_report.mount_source == "/dev/mapper/cinipal-docker"

    def runner_plain(cmd):
        if cmd[:2] == ["docker", "info"]:
            return enc_check.CommandResult(0, "/var/lib/docker\n")
        if cmd[0] == "findmnt":
            return enc_check.CommandResult(0, "/ /dev/nvme0n1p1 ext4\n")
        if cmd[0] == "lsblk":
            return enc_check.CommandResult(0, "part nvme0n1p1 ext4\ndisk nvme0n1\n")
        return enc_check.CommandResult(1, "")

    fail_report = enc_check.check_docker_root_encryption(runner=runner_plain)
    assert fail_report.encrypted is False
    assert fail_report.mechanism == "none"

    kms_report = enc_check.check_docker_root_encryption(runner=runner_plain, cloud_kms_verified=True)
    assert kms_report.encrypted is True
    assert kms_report.mechanism == "cloud-kms"


def test_encryption_check_mountinfo_fallback() -> None:
    sample = (
        "29 1 259:1 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p1 rw\n"
        "84 29 253:0 / /var/lib/docker rw,noatime shared:42 - ext4 /dev/mapper/cinipal-docker rw\n"
    )
    info = enc_check.parse_mountinfo("/var/lib/docker/volumes", sample)
    assert info == enc_check.MountInfo(
        target="/var/lib/docker",
        source="/dev/mapper/cinipal-docker",
        fstype="ext4",
    )
