"""Shared AES-256-GCM envelope encryption with versioned per-org DEKs (M02-02, M17-01, D19, D25).

Key hierarchy:
- KEK (Key-Encryption Key): comes from a KMS when ``CINIPAL_KMS_KEY_ID`` is set,
  otherwise from the local key file ``CINIPAL_KEK_FILE`` (mode 0600, created on first start).
- DEK (Data-Encryption Key): one versioned 256-bit AES key per org stored wrapped in
  ``org_keys.wrapped_dek``. KEK rotation re-wraps ``org_keys`` rows in O(1) without
  re-encrypting stored ciphertext rows.
- Data encryption: AES-256-GCM with a fresh 96-bit random nonce per encryption and
  canonical ``(org_id, purpose, record_id)`` Additional Authenticated Data (AAD).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap, aes_key_unwrap, aes_key_wrap

DEK_BYTES = 32
NONCE_BYTES = 12
TAG_BYTES = 16
CIPHERTEXT_VERSION = b"\x01"
ENVELOPE_VERSION = b"\x01"
ORG_KEY_STATUSES = ("active", "previous", "retired")


class CryptoError(Exception):
    """Base error for envelope encryption operations. Never contains plaintext."""


class CryptoConfigError(CryptoError):
    """Raised when KEK configuration is missing or malformed."""


class KeyNotFoundError(CryptoError):
    """Raised when an org DEK or KEK identifier cannot be found."""


class DecryptionError(CryptoError):
    """Raised when authentication tag verification, key unwrap, or wire format fails."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def build_aad(org_id: str, purpose: str, record_id: str) -> bytes:
    """Canonical, unambiguous AAD binding ciphertext to (org_id, purpose, record_id)."""
    if not org_id or not purpose or not record_id:
        raise ValueError("org_id, purpose, and record_id must be non-empty strings")
    return json.dumps(
        [str(org_id), str(purpose), str(record_id)],
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


@runtime_checkable
class KekProvider(Protocol):
    """Interface for wrapping and unwrapping 32-byte org DEKs."""

    @property
    def kek_id(self) -> str: ...

    def wrap_key(self, dek: bytes) -> bytes: ...

    def unwrap_key(self, wrapped_dek: bytes, kek_id: str) -> bytes: ...


@runtime_checkable
class KmsClient(Protocol):
    """Minimal KMS client interface used by KmsKekProvider."""

    def wrap_key(self, key_id: str, plaintext: bytes) -> bytes: ...

    def unwrap_key(self, key_id: str, ciphertext: bytes) -> bytes: ...


def _decode_kek_bytes(raw: bytes) -> bytes:
    stripped = raw.strip()
    if not stripped:
        raise CryptoConfigError("KEK file is empty")
    try:
        decoded = base64.b64decode(stripped, validate=True)
        if len(decoded) == DEK_BYTES:
            return decoded
    except Exception:
        pass
    if len(raw) == DEK_BYTES:
        return raw
    raise CryptoConfigError("KEK must be 32 bytes (base64-encoded or raw)")


def _local_kek_id(key: bytes) -> str:
    return f"local:{hashlib.sha256(key).hexdigest()[:16]}"


class LocalFileKekProvider:
    """KEK loaded from a local 0600 file using RFC 3394 AES-256 key wrap."""

    def __init__(
        self,
        path: str | Path,
        *,
        kek_id: str | None = None,
        create_if_missing: bool = True,
        previous_keys: Mapping[str, bytes] | None = None,
    ) -> None:
        self.path = Path(path)
        self._key = self._load_or_create(create_if_missing=create_if_missing)
        self._kek_id = kek_id or _local_kek_id(self._key)
        self._keys_by_id: dict[str, bytes] = {self._kek_id: self._key}
        for prev_id, prev_key in (previous_keys or {}).items():
            if len(prev_key) != DEK_BYTES:
                raise CryptoConfigError("previous KEK must be 32 bytes")
            self._keys_by_id[prev_id] = prev_key

    @classmethod
    def from_bytes(
        cls,
        key: bytes,
        *,
        kek_id: str | None = None,
        previous_keys: Mapping[str, bytes] | None = None,
    ) -> LocalFileKekProvider:
        if len(key) != DEK_BYTES:
            raise CryptoConfigError("KEK must be 32 bytes")
        inst = cls.__new__(cls)
        inst.path = Path("<memory>")
        inst._key = key
        inst._kek_id = kek_id or _local_kek_id(key)
        inst._keys_by_id = {inst._kek_id: key}
        for prev_id, prev_key in (previous_keys or {}).items():
            if len(prev_key) != DEK_BYTES:
                raise CryptoConfigError("previous KEK must be 32 bytes")
            inst._keys_by_id[prev_id] = prev_key
        return inst

    def _load_or_create(self, *, create_if_missing: bool) -> bytes:
        if self.path.is_file() and self.path.stat().st_size > 0:
            return _decode_kek_bytes(self.path.read_bytes())
        if not create_if_missing:
            raise CryptoConfigError(f"KEK file does not exist or is empty: {self.path}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        key = os.urandom(DEK_BYTES)
        encoded = base64.b64encode(key) + b"\n"
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
            os.write(fd, encoded)
        finally:
            os.close(fd)
        return key

    @property
    def kek_id(self) -> str:
        return self._kek_id

    def wrap_key(self, dek: bytes) -> bytes:
        if len(dek) != DEK_BYTES:
            raise CryptoError("DEK must be 32 bytes")
        return aes_key_wrap(self._key, dek)

    def unwrap_key(self, wrapped_dek: bytes, kek_id: str) -> bytes:
        kek = self._keys_by_id.get(kek_id)
        if kek is None:
            raise KeyNotFoundError(f"unknown KEK id: {kek_id}")
        try:
            dek = aes_key_unwrap(kek, wrapped_dek)
        except InvalidUnwrap as exc:
            raise DecryptionError("failed to unwrap org DEK") from exc
        if len(dek) != DEK_BYTES:
            raise DecryptionError("unwrapped org DEK has invalid length")
        return dek


class KmsKekProvider:
    """KEK backed by an external KMS client (selected when CINIPAL_KMS_KEY_ID is set)."""

    def __init__(self, client: Any, key_id: str) -> None:
        if not key_id or not key_id.strip():
            raise CryptoConfigError("CINIPAL_KMS_KEY_ID must be non-empty")
        if client is None:
            raise CryptoConfigError("KMS client is required when CINIPAL_KMS_KEY_ID is set")
        self._client = client
        self._raw_key_id = key_id.strip()
        self._kek_id = self._raw_key_id if self._raw_key_id.startswith("kms:") else f"kms:{self._raw_key_id}"

    @property
    def kek_id(self) -> str:
        return self._kek_id

    def _strip_prefix(self, kek_id: str) -> str:
        return kek_id[4:] if kek_id.startswith("kms:") else kek_id

    def wrap_key(self, dek: bytes) -> bytes:
        if len(dek) != DEK_BYTES:
            raise CryptoError("DEK must be 32 bytes")
        raw_id = self._strip_prefix(self._kek_id)
        if hasattr(self._client, "wrap_key"):
            return bytes(self._client.wrap_key(raw_id, dek))
        if hasattr(self._client, "encrypt"):
            return bytes(self._client.encrypt(raw_id, dek))
        raise CryptoConfigError("KMS client must implement wrap_key/unwrap_key or encrypt/decrypt")

    def unwrap_key(self, wrapped_dek: bytes, kek_id: str) -> bytes:
        raw_id = self._strip_prefix(kek_id)
        try:
            if hasattr(self._client, "unwrap_key"):
                dek = bytes(self._client.unwrap_key(raw_id, wrapped_dek))
            elif hasattr(self._client, "decrypt"):
                dek = bytes(self._client.decrypt(raw_id, wrapped_dek))
            else:
                raise CryptoConfigError("KMS client must implement wrap_key/unwrap_key or encrypt/decrypt")
        except CryptoError:
            raise
        except Exception as exc:
            raise DecryptionError("KMS failed to unwrap org DEK") from exc
        if len(dek) != DEK_BYTES:
            raise DecryptionError("unwrapped org DEK has invalid length")
        return dek


class AwsKmsClient:
    """Adapter for the AWS SDK. Credentials come from the SDK's provider chain."""

    def __init__(self, sdk_client: Any) -> None:
        self._client = sdk_client

    def wrap_key(self, key_id: str, plaintext: bytes) -> bytes:
        return self._client.encrypt(KeyId=key_id, Plaintext=plaintext)["CiphertextBlob"]

    def unwrap_key(self, key_id: str, ciphertext: bytes) -> bytes:
        return self._client.decrypt(KeyId=key_id, CiphertextBlob=ciphertext)["Plaintext"]


def kek_provider_from_env(
    env: Mapping[str, str] | None = None,
    *,
    kms_client: Any = None,
    default_kek_file: str | Path | None = None,
    create_if_missing: bool = True,
) -> KekProvider:
    """Select KMS when CINIPAL_KMS_KEY_ID is set, otherwise the local CINIPAL_KEK_FILE."""
    src = os.environ if env is None else env
    kms_key_id = (src.get("CINIPAL_KMS_KEY_ID") or "").strip()
    if kms_key_id:
        if kms_client is None:
            import boto3

            try:
                kms_client = AwsKmsClient(boto3.client("kms", region_name=src.get("AWS_REGION") or src.get("AWS_DEFAULT_REGION")))
            except Exception as exc:
                raise CryptoConfigError("Could not configure the AWS KMS client") from exc
        return KmsKekProvider(kms_client, kms_key_id)
    kek_file = (src.get("CINIPAL_KEK_FILE") or src.get("CINIPAL_KEK_PATH") or "").strip()
    if not kek_file and default_kek_file is not None:
        kek_file = str(default_kek_file)
    if not kek_file:
        raise CryptoConfigError("Set CINIPAL_KMS_KEY_ID or CINIPAL_KEK_FILE")
    return LocalFileKekProvider(kek_file, create_if_missing=create_if_missing)


@dataclass(frozen=True)
class OrgKey:
    id: str
    org_id: str
    version: int
    wrapped_dek: bytes
    kek_id: str
    status: str
    created_at: datetime


class MemoryOrgKeyRepo:
    """Thread-safe in-memory org_keys repository for unit tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rows: dict[str, OrgKey] = {}

    def get_active(self, org_id: str) -> OrgKey | None:
        with self._lock:
            for row in self._rows.values():
                if row.org_id == org_id and row.status == "active":
                    return row
            return None

    def get_by_id(self, org_id: str, key_id: str) -> OrgKey | None:
        with self._lock:
            row = self._rows.get(str(key_id))
            if row is None or row.org_id != org_id:
                return None
            return row

    def create_active(self, org_id: str, wrapped_dek: bytes, kek_id: str) -> OrgKey:
        with self._lock:
            max_version = 0
            for key_id, row in list(self._rows.items()):
                if row.org_id == org_id:
                    max_version = max(max_version, row.version)
                    if row.status == "active":
                        self._rows[key_id] = OrgKey(
                            id=row.id,
                            org_id=row.org_id,
                            version=row.version,
                            wrapped_dek=row.wrapped_dek,
                            kek_id=row.kek_id,
                            status="previous",
                            created_at=row.created_at,
                        )
            new_row = OrgKey(
                id=str(uuid.uuid4()),
                org_id=org_id,
                version=max_version + 1,
                wrapped_dek=bytes(wrapped_dek),
                kek_id=kek_id,
                status="active",
                created_at=_now_utc(),
            )
            self._rows[new_row.id] = new_row
            return new_row

    def list_keys(self, org_id: str | None = None) -> list[OrgKey]:
        with self._lock:
            rows = list(self._rows.values())
        if org_id is not None:
            rows = [r for r in rows if r.org_id == org_id]
        return sorted(rows, key=lambda r: (r.org_id, r.version))

    def update_wrapped_dek(self, org_id: str, key_id: str, wrapped_dek: bytes, kek_id: str) -> OrgKey:
        with self._lock:
            row = self._rows.get(str(key_id))
            if row is None or row.org_id != org_id:
                raise KeyNotFoundError(f"org key not found: {key_id}")
            updated = OrgKey(
                id=row.id,
                org_id=row.org_id,
                version=row.version,
                wrapped_dek=bytes(wrapped_dek),
                kek_id=kek_id,
                status=row.status,
                created_at=row.created_at,
            )
            self._rows[updated.id] = updated
            return updated


class PostgresOrgKeyRepo:
    """Postgres org_keys repository backed by PostgresStore (or any object with .connection())."""

    def __init__(self, store: Any) -> None:
        self._store = store

    @staticmethod
    def _row_to_org_key(row: Mapping[str, Any]) -> OrgKey:
        return OrgKey(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            version=int(row["version"]),
            wrapped_dek=bytes(row["wrapped_dek"]),
            kek_id=str(row["kek_id"]),
            status=str(row["status"]),
            created_at=row["created_at"],
        )

    def get_active(self, org_id: str) -> OrgKey | None:
        with self._store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, version, wrapped_dek, kek_id, status, created_at
                FROM org_keys
                WHERE org_id = %s AND status = 'active'
                ORDER BY version DESC
                LIMIT 1
                """,
                (org_id,),
            ).fetchone()
        return self._row_to_org_key(row) if row else None

    def get_by_id(self, org_id: str, key_id: str) -> OrgKey | None:
        try:
            uuid.UUID(str(key_id))
        except ValueError:
            return None
        with self._store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, version, wrapped_dek, kek_id, status, created_at
                FROM org_keys
                WHERE org_id = %s AND id = %s
                """,
                (org_id, str(key_id)),
            ).fetchone()
        return self._row_to_org_key(row) if row else None

    def create_active(self, org_id: str, wrapped_dek: bytes, kek_id: str) -> OrgKey:
        with self._store.connection() as conn:
            with conn.transaction():
                conn.execute(
                    "UPDATE org_keys SET status = 'previous' WHERE org_id = %s AND status = 'active'",
                    (org_id,),
                )
                row = conn.execute(
                    """
                    INSERT INTO org_keys (org_id, version, wrapped_dek, kek_id, status)
                    VALUES (
                        %s,
                        COALESCE((SELECT MAX(version) FROM org_keys WHERE org_id = %s), 0) + 1,
                        %s,
                        %s,
                        'active'
                    )
                    RETURNING id, org_id, version, wrapped_dek, kek_id, status, created_at
                    """,
                    (org_id, org_id, wrapped_dek, kek_id),
                ).fetchone()
        return self._row_to_org_key(row)

    def list_keys(self, org_id: str | None = None) -> list[OrgKey]:
        with self._store.connection() as conn:
            if org_id is not None:
                rows = conn.execute(
                    """
                    SELECT id, org_id, version, wrapped_dek, kek_id, status, created_at
                    FROM org_keys
                    WHERE org_id = %s
                    ORDER BY version ASC
                    """,
                    (org_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, org_id, version, wrapped_dek, kek_id, status, created_at
                    FROM org_keys
                    ORDER BY org_id ASC, version ASC
                    """
                ).fetchall()
        return [self._row_to_org_key(r) for r in rows]

    def update_wrapped_dek(self, org_id: str, key_id: str, wrapped_dek: bytes, kek_id: str) -> OrgKey:
        with self._store.connection() as conn:
            with conn.transaction():
                row = conn.execute(
                    """
                    UPDATE org_keys
                    SET wrapped_dek = %s, kek_id = %s
                    WHERE org_id = %s AND id = %s
                    RETURNING id, org_id, version, wrapped_dek, kek_id, status, created_at
                    """,
                    (wrapped_dek, kek_id, org_id, str(key_id)),
                ).fetchone()
        if not row:
            raise KeyNotFoundError(f"org key not found: {key_id}")
        return self._row_to_org_key(row)


def org_key_repo_for_store(store: Any | None) -> MemoryOrgKeyRepo | PostgresOrgKeyRepo:
    if store is None:
        return MemoryOrgKeyRepo()
    if isinstance(store, (MemoryOrgKeyRepo, PostgresOrgKeyRepo)):
        return store
    if getattr(store, "is_memory", False):
        db = getattr(store, "db", store)
        repo = getattr(db, "_org_key_repo", None)
        if repo is None:
            repo = MemoryOrgKeyRepo()
            db._org_key_repo = repo
        return repo
    return PostgresOrgKeyRepo(store)


class EnvelopeCrypto:
    """Unified envelope-encryption service shared by secrets_store/ and M17-01."""

    def __init__(self, kek_provider: KekProvider, key_store: Any | None = None) -> None:
        self.kek_provider = kek_provider
        self.key_repo = org_key_repo_for_store(key_store)

    def verify_ready(self, org_id: str) -> None:
        """Check access to this organization's key before accepting production requests."""
        sample = b"cinipal-startup-check"
        ciphertext = self.encrypt(org_id, "startup", "keystore", sample)
        if self.decrypt(org_id, "startup", "keystore", ciphertext) != sample:
            raise CryptoConfigError("The configured key provider did not round-trip the startup check.")

    def get_or_create_active_key(self, org_id: str) -> OrgKey:
        active = self.key_repo.get_active(org_id)
        if active is not None:
            return active
        dek = os.urandom(DEK_BYTES)
        wrapped = self.kek_provider.wrap_key(dek)
        return self.key_repo.create_active(org_id, wrapped, self.kek_provider.kek_id)

    def rotate_dek(self, org_id: str) -> OrgKey:
        """Create a new active DEK version for org_id; previous DEKs remain readable."""
        dek = os.urandom(DEK_BYTES)
        wrapped = self.kek_provider.wrap_key(dek)
        return self.key_repo.create_active(org_id, wrapped, self.kek_provider.kek_id)

    def rotate_kek(self, new_provider: KekProvider, *, org_id: str | None = None) -> int:
        """Re-wrap org_keys.wrapped_dek in O(1) per key without touching secret rows."""
        keys = self.key_repo.list_keys(org_id=org_id)
        count = 0
        for row in keys:
            dek = self.kek_provider.unwrap_key(row.wrapped_dek, row.kek_id)
            rewrapped = new_provider.wrap_key(dek)
            self.key_repo.update_wrapped_dek(row.org_id, row.id, rewrapped, new_provider.kek_id)
            count += 1
        if org_id is None:
            self.kek_provider = new_provider
        return count

    def encrypt_with_key(
        self,
        org_id: str,
        purpose: str,
        record_id: str,
        plaintext: bytes,
    ) -> tuple[bytes, str]:
        """Encrypt plaintext with the org's active DEK. Returns (ciphertext, key_id)."""
        if not isinstance(plaintext, (bytes, bytearray)):
            raise TypeError("plaintext must be bytes")
        org_key = self.get_or_create_active_key(org_id)
        dek = self.kek_provider.unwrap_key(org_key.wrapped_dek, org_key.kek_id)
        nonce = os.urandom(NONCE_BYTES)
        aad = build_aad(org_id, purpose, record_id)
        ct = AESGCM(dek).encrypt(nonce, bytes(plaintext), aad)
        return CIPHERTEXT_VERSION + nonce + ct, org_key.id

    def decrypt_with_key(
        self,
        org_id: str,
        purpose: str,
        record_id: str,
        key_id: str,
        ciphertext: bytes,
    ) -> bytes:
        """Decrypt ciphertext produced by encrypt_with_key, verifying GCM tag and AAD."""
        raw = bytes(ciphertext)
        if len(raw) < 1 + NONCE_BYTES + TAG_BYTES or raw[:1] != CIPHERTEXT_VERSION:
            raise DecryptionError("ciphertext is malformed or truncated")
        org_key = self.key_repo.get_by_id(org_id, key_id)
        if org_key is None:
            raise KeyNotFoundError(f"org key not found for org: {key_id}")
        dek = self.kek_provider.unwrap_key(org_key.wrapped_dek, org_key.kek_id)
        nonce = raw[1 : 1 + NONCE_BYTES]
        body = raw[1 + NONCE_BYTES :]
        aad = build_aad(org_id, purpose, record_id)
        try:
            return AESGCM(dek).decrypt(nonce, body, aad)
        except InvalidTag as exc:
            raise DecryptionError("decryption failed: authentication tag mismatch") from exc

    def encrypt(self, org_id: str, purpose: str, record_id: str, plaintext: bytes) -> bytes:
        """Self-contained envelope token (embeds key_id UUID) for general encrypted columns (M17-01)."""
        ct, key_id = self.encrypt_with_key(org_id, purpose, record_id, plaintext)
        return ENVELOPE_VERSION + uuid.UUID(key_id).bytes + ct

    def decrypt(self, org_id: str, purpose: str, record_id: str, token: bytes) -> bytes:
        """Decrypt a self-contained envelope token produced by encrypt()."""
        raw = bytes(token)
        if len(raw) < 1 + 16 + 1 + NONCE_BYTES + TAG_BYTES or raw[:1] != ENVELOPE_VERSION:
            raise DecryptionError("envelope token is malformed or truncated")
        key_id = str(uuid.UUID(bytes=raw[1:17]))
        return self.decrypt_with_key(org_id, purpose, record_id, key_id, raw[17:])

    def encrypt_text(self, org_id: str, purpose: str, record_id: str, text: str) -> bytes:
        """Encrypt a UTF-8 string into a self-contained envelope token."""
        if not isinstance(text, str):
            raise TypeError("text must be str")
        return self.encrypt(org_id, purpose, record_id, text.encode("utf-8"))

    def decrypt_text(self, org_id: str, purpose: str, record_id: str, token: bytes) -> str:
        """Decrypt a self-contained envelope token back to a UTF-8 string."""
        raw = self.decrypt(org_id, purpose, record_id, token)
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DecryptionError("decrypted payload is not valid UTF-8") from exc

    def encrypt_json(self, org_id: str, purpose: str, record_id: str, value: Any) -> bytes:
        """Encrypt a JSON-serializable value into a self-contained envelope token."""
        encoded = json.dumps(value, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return self.encrypt(org_id, purpose, record_id, encoded)

    def decrypt_json(self, org_id: str, purpose: str, record_id: str, token: bytes) -> Any:
        """Decrypt a self-contained envelope token back to a JSON value."""
        text = self.decrypt_text(org_id, purpose, record_id, token)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise DecryptionError("decrypted payload is not valid JSON") from exc


def extract_nonce(token: bytes, *, envelope: bool = True) -> bytes:
    """Return the 12-byte AES-256-GCM nonce from an envelope token or raw ciphertext."""
    raw = bytes(token)
    if envelope:
        if len(raw) < 1 + 16 + 1 + NONCE_BYTES + TAG_BYTES or raw[:1] != ENVELOPE_VERSION:
            raise DecryptionError("envelope token is malformed or truncated")
        if raw[17:18] != CIPHERTEXT_VERSION:
            raise DecryptionError("ciphertext version is unsupported")
        return raw[18 : 18 + NONCE_BYTES]
    if len(raw) < 1 + NONCE_BYTES + TAG_BYTES or raw[:1] != CIPHERTEXT_VERSION:
        raise DecryptionError("ciphertext is malformed or truncated")
    return raw[1 : 1 + NONCE_BYTES]
