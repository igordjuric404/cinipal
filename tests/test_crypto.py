"""Unit tests for M17-01 AES-256-GCM envelope encryption at rest and host-disk check."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

from common.crypto import (
    DEK_BYTES,
    ENVELOPE_VERSION,
    NONCE_BYTES,
    DecryptionError,
    EnvelopeCrypto,
    KeyNotFoundError,
    LocalFileKekProvider,
)
from scripts.encryption_check import find_mount_source, is_device_encrypted
from secrets_store import MemorySecretRepo, SecretStore

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


def _make_crypto(tmp_path: Path, name: str = "kek.key") -> EnvelopeCrypto:
    kek_path = tmp_path / name
    provider = LocalFileKekProvider(kek_path)
    return EnvelopeCrypto(provider)


def test_envelope_round_trip_and_secrets_table_has_no_plaintext(tmp_path: Path):
    crypto = _make_crypto(tmp_path)
    secret_val = b"sk-ant-api03-super-secret-customer-token-123456"
    token = crypto.encrypt(ORG_A, "customer_text", "rec-001", secret_val)
    assert token[:1] == ENVELOPE_VERSION
    assert secret_val not in token
    assert crypto.decrypt(ORG_A, "customer_text", "rec-001", token) == secret_val

    # Verify SecretStore stores ciphertext only (no plaintext in raw stored row)
    repo = MemorySecretRepo()
    store = SecretStore(crypto, repo)
    conn_id = str(uuid.uuid4())
    v = store.put(
        ORG_A,
        conn_id,
        "read",
        b"pd-live-secret-token-xyz987",
    )
    raw = repo.get_by_id(v.secret_id)
    assert raw is not None
    assert b"pd-live-secret-token-xyz987" not in raw.ciphertext
    assert store.get_for_use(v.secret_id, "tool_server") == b"pd-live-secret-token-xyz987"


def test_nonce_uniqueness_over_10000_encryptions(tmp_path: Path):
    crypto = _make_crypto(tmp_path)
    nonces: set[bytes] = set()
    # Envelope format: 1B env_ver + 16B key_id + 1B ct_ver + 12B nonce + ct+tag
    nonce_start = 1 + 16 + 1
    nonce_end = nonce_start + NONCE_BYTES
    for i in range(10_000):
        token = crypto.encrypt(ORG_A, "notes", f"rec-{i}", b"same-plaintext")
        nonces.add(token[nonce_start:nonce_end])
    assert len(nonces) == 10_000


def test_aad_mismatch_fails_decryption(tmp_path: Path):
    crypto = _make_crypto(tmp_path)
    token = crypto.encrypt(ORG_A, "customer_text", "rec-1", b"sensitive-payload")

    # Wrong org_id (key does not belong to ORG_B)
    with pytest.raises((KeyNotFoundError, DecryptionError)):
        crypto.decrypt(ORG_B, "customer_text", "rec-1", token)

    # Wrong purpose
    with pytest.raises(DecryptionError):
        crypto.decrypt(ORG_A, "other_purpose", "rec-1", token)

    # Wrong record_id
    with pytest.raises(DecryptionError):
        crypto.decrypt(ORG_A, "customer_text", "rec-2", token)


def test_kek_and_dek_rotation_keep_old_ciphertext_readable(tmp_path: Path):
    kek1 = LocalFileKekProvider(tmp_path / "kek1.key")
    crypto = EnvelopeCrypto(kek1)

    old_token = crypto.encrypt(ORG_A, "customer_text", "rec-old", b"before-rotation")
    crypto.rotate_dek(ORG_A)
    mid_token = crypto.encrypt(ORG_A, "customer_text", "rec-mid", b"after-dek-rotation")

    kek2 = LocalFileKekProvider(tmp_path / "kek2.key")
    rewrapped = crypto.rotate_kek(kek2)
    assert rewrapped >= 2

    new_token = crypto.encrypt(ORG_A, "customer_text", "rec-new", b"after-kek-rotation")
    assert crypto.decrypt(ORG_A, "customer_text", "rec-old", old_token) == b"before-rotation"
    assert crypto.decrypt(ORG_A, "customer_text", "rec-mid", mid_token) == b"after-dek-rotation"
    assert crypto.decrypt(ORG_A, "customer_text", "rec-new", new_token) == b"after-kek-rotation"


def test_wrong_kek_fails_decryption_without_leaking_plaintext(tmp_path: Path):
    kek1 = LocalFileKekProvider(tmp_path / "kek1.key")
    crypto = EnvelopeCrypto(kek1)
    secret = b"do-not-leak-this-secret-value"
    token = crypto.encrypt(ORG_A, "customer_text", "rec-1", secret)

    # Swap to a different KEK without calling rotate_kek
    wrong_kek_file = tmp_path / "wrong.key"
    wrong_kek_file.write_bytes(os.urandom(DEK_BYTES))
    os.chmod(wrong_kek_file, 0o600)
    crypto.kek_provider = LocalFileKekProvider(wrong_kek_file)

    with pytest.raises((KeyNotFoundError, DecryptionError)) as exc_info:
        crypto.decrypt(ORG_A, "customer_text", "rec-1", token)
    assert "do-not-leak-this-secret-value" not in str(exc_info.value)


def test_encryption_check_detects_luks_and_unencrypted_mounts():
    mounts = (
        "/dev/sda1 / ext4 rw,relatime 0 0\n"
        "/dev/mapper/docker-data /var/lib/docker ext4 rw,relatime 0 0\n"
    )
    src, mp, fstype = find_mount_source("/var/lib/docker", mounts_text=mounts)
    assert (src, mp, fstype) == ("/dev/mapper/docker-data", "/var/lib/docker", "ext4")

    ok, reason = is_device_encrypted(
        "/dev/mapper/docker-data",
        lsblk_devices=[
            {
                "name": "sda2",
                "path": "/dev/sda2",
                "type": "part",
                "fstype": "crypto_LUKS",
                "children": [
                    {
                        "name": "docker-data",
                        "path": "/dev/mapper/docker-data",
                        "type": "crypt",
                        "fstype": "ext4",
                        "pkname": "sda2",
                    }
                ],
            }
        ],
    )
    assert ok is True
    assert "encrypted" in reason

    ok_plain, _ = is_device_encrypted(
        "/dev/sda1",
        lsblk_devices=[{"name": "sda1", "path": "/dev/sda1", "type": "part", "fstype": "ext4"}],
        dm_uuid="",
        cloud_encrypted_env="",
    )
    assert ok_plain is False
