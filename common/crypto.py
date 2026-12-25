"""Envelope encryption shared by the credential store and encrypted columns (D19/D25).

The data-encryption key (DEK) is a random 32-byte AES-256 key per org and version. It is
wrapped with RFC 3394 AES key wrap for a local key-encryption key (KEK), or with the KMS
client when one is configured. Records are encrypted with AES-256-GCM, a fresh 12-byte
nonce, and canonical ``(org_id, purpose, record_id)`` authenticated data.
"""

import base64
import copy
import hashlib
import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Protocol

import psycopg
from psycopg.rows import dict_row
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.keywrap import aes_key_unwrap, aes_key_wrap

DEK_BYTES = 32
GCM_NONCE_BYTES = 12
DEFAULT_KEK_FILE = "~/.config/cinipal/kek"


class CryptoError(Exception):
    """Base class for crypto failures. Messages never contain key material or plaintext."""


class KeyProviderError(CryptoError):
    """The configured key-encryption key provider cannot wrap or unwrap a DEK."""


class KeyNotFoundError(CryptoError):
    """The requested org key does not exist."""


class CiphertextAuthenticationError(CryptoError):
    """The GCM authentication tag did not match the key and authenticated data."""

    def __init__(self):
        super().__init__("encrypted data could not be authenticated")


class KeyProvider(Protocol):
    @property
    def kek_id(self) -> str: ...

    def wrap(self, plaintext_dek: bytes) -> bytes: ...

    def unwrap(self, wrapped_dek: bytes) -> bytes: ...


@dataclass(frozen=True)
class OrgKeyMaterial:
    id: str
    org_id: str
    version: int
    dek: bytes = field(repr=False)
    kek_id: str = ""
    status: str = "active"


@dataclass(frozen=True)
class WrappedOrgKey:
    id: str
    org_id: str
    version: int
    wrapped_dek: bytes = field(repr=False)
    kek_id: str = ""
    status: str = "active"


@dataclass(frozen=True)
class EncryptedValue:
    key_id: str
    ciphertext: bytes = field(repr=False)
    key_version: int = 1


def aad_for(org_id: str, purpose: str, record_id: str) -> bytes:
    """Canonical additional authenticated data for one encrypted record."""
    return json.dumps([str(org_id), str(purpose), str(record_id)], separators=(",", ":")).encode("utf-8")


def generate_dek() -> bytes:
    return os.urandom(DEK_BYTES)


def encrypt_bytes(dek: bytes, plaintext: bytes, aad: bytes) -> bytes:
    """Return ``nonce || ciphertext || tag`` for AES-256-GCM."""
    if len(dek) != DEK_BYTES:
        raise ValueError("the data-encryption key must be 32 bytes")
    nonce = os.urandom(GCM_NONCE_BYTES)
    return nonce + AESGCM(dek).encrypt(nonce, plaintext, aad)


def decrypt_bytes(dek: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    """Decrypt ``nonce || ciphertext || tag``; authentication failure is intentionally generic."""
    if len(dek) != DEK_BYTES:
        raise ValueError("the data-encryption key must be 32 bytes")
    if len(ciphertext) < GCM_NONCE_BYTES + 16:
        raise CiphertextAuthenticationError()
    try:
        return AESGCM(dek).decrypt(ciphertext[:GCM_NONCE_BYTES], ciphertext[GCM_NONCE_BYTES:], aad)
    except InvalidTag:
        raise CiphertextAuthenticationError() from None


def wrap_dek(kek: bytes, plaintext_dek: bytes) -> bytes:
    if len(kek) != DEK_BYTES:
        raise ValueError("the key-encryption key must be 32 bytes")
    return aes_key_wrap(kek, plaintext_dek)


def unwrap_dek(kek: bytes, wrapped_dek: bytes) -> bytes:
    if len(kek) != DEK_BYTES:
        raise ValueError("the key-encryption key must be 32 bytes")
    try:
        dek = aes_key_unwrap(kek, wrapped_dek)
    except Exception as exc:
        raise KeyProviderError("a wrapped data key could not be unwrapped") from exc
    if len(dek) != DEK_BYTES:
        raise KeyProviderError("a wrapped data key has an invalid length")
    return dek


def _decode_kek(raw: bytes) -> bytes:
    try:
        key = base64.b64decode(raw.strip(), validate=True)
    except Exception as exc:
        raise KeyProviderError("the key-encryption key file must contain base64") from exc
    if len(key) != DEK_BYTES:
        raise KeyProviderError("the key-encryption key must be 32 bytes, base64 encoded")
    return key


def read_or_create_kek(path: str | os.PathLike) -> bytes:
    """Read a base64 32-byte KEK, creating the file atomically with mode 0600 when absent."""
    target = Path(path).expanduser()
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        key = os.urandom(DEK_BYTES)
        encoded = base64.b64encode(key) + b"\n"
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return read_or_create_kek(target)
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(encoded)
        return key
    raw = target.read_bytes()
    if not raw.strip():
        raise KeyProviderError("the key-encryption key file is empty")
    return _decode_kek(raw)


class LocalKekProvider:
    """RFC 3394 key wrapping with the local KEK file."""

    def __init__(self, kek: bytes):
        if len(kek) != DEK_BYTES:
            raise KeyProviderError("the key-encryption key must be 32 bytes")
        self._kek = kek

    @classmethod
    def from_file(cls, path: str | os.PathLike) -> "LocalKekProvider":
        return cls(read_or_create_kek(path))

    @property
    def kek_id(self) -> str:
        return f"local-sha256:{hashlib.sha256(self._kek).hexdigest()[:16]}"

    def wrap(self, plaintext_dek: bytes) -> bytes:
        return wrap_dek(self._kek, plaintext_dek)

    def unwrap(self, wrapped_dek: bytes) -> bytes:
        return unwrap_dek(self._kek, wrapped_dek)


class KmsKeyProvider:
    """Envelope wrapping through a KMS client.

    A production boto3 KMS client exposes ``encrypt``/``decrypt``. Tests can inject a fake
    with the same methods, or the smaller ``wrap_key``/``unwrap_key`` pair.
    """

    def __init__(self, client, key_id: str):
        if not str(key_id).strip():
            raise KeyProviderError("CINIPAL_KMS_KEY_ID must not be empty")
        self.client = client
        self.key_id = str(key_id).strip()

    @property
    def kek_id(self) -> str:
        return f"kms:{self.key_id}"

    def wrap(self, plaintext_dek: bytes) -> bytes:
        try:
            if hasattr(self.client, "wrap_key"):
                return bytes(self.client.wrap_key(self.key_id, plaintext_dek))
            response = self.client.encrypt(KeyId=self.key_id, Plaintext=plaintext_dek)
            return bytes(response["CiphertextBlob"])
        except Exception as exc:
            raise KeyProviderError("the KMS could not wrap a data key") from exc

    def unwrap(self, wrapped_dek: bytes) -> bytes:
        try:
            if hasattr(self.client, "unwrap_key"):
                return bytes(self.client.unwrap_key(self.key_id, wrapped_dek))
            response = self.client.decrypt(KeyId=self.key_id, CiphertextBlob=wrapped_dek)
            return bytes(response["Plaintext"])
        except Exception as exc:
            raise KeyProviderError("the KMS could not unwrap a data key") from exc


def key_provider_from_env(env: Mapping[str, str] | None = None, *, kms_client=None) -> KeyProvider:
    """Choose KMS when CINIPAL_KMS_KEY_ID is set, otherwise the local KEK file."""
    env = os.environ if env is None else env
    kms_key_id = (env.get("CINIPAL_KMS_KEY_ID") or "").strip()
    if kms_key_id:
        client = kms_client
        if client is None:
            try:
                import boto3
            except ImportError as exc:
                raise KeyProviderError("boto3 is required when CINIPAL_KMS_KEY_ID is set") from exc
            client = boto3.client("kms")
        return KmsKeyProvider(client, kms_key_id)
    path = (env.get("CINIPAL_KEK_FILE") or env.get("CINIPAL_KEK_PATH") or DEFAULT_KEK_FILE).strip()
    return LocalKekProvider.from_file(path)


class MemoryOrgKeyRepository:
    """In-memory org-key repository used by unit tests and fake deployments."""

    def __init__(self):
        self.lock = threading.RLock()
        self.rows: dict[str, dict] = {}
        self.active_by_org: dict[str, str] = {}

    def get_or_create_active(self, org_id: str, provider: KeyProvider) -> OrgKeyMaterial:
        with self.lock:
            key_id = self.active_by_org.get(org_id)
            if key_id:
                return self._material(self.rows[key_id], provider)
            version = 1 + max((row["version"] for row in self.rows.values() if row["org_id"] == org_id), default=0)
            dek = generate_dek()
            row = {
                "id": str(uuid.uuid4()),
                "org_id": org_id,
                "version": version,
                "wrapped_dek": provider.wrap(dek),
                "kek_id": provider.kek_id,
                "status": "active",
            }
            self.rows[row["id"]] = row
            self.active_by_org[org_id] = row["id"]
            return OrgKeyMaterial(row["id"], org_id, version, dek, provider.kek_id, "active")

    def get_key(self, key_id: str, provider: KeyProvider) -> OrgKeyMaterial:
        with self.lock:
            row = self.rows.get(str(key_id))
            if row is None:
                raise KeyNotFoundError("the org encryption key does not exist")
            return self._material(row, provider)

    def list_wrapped(self, org_id: str | None = None) -> list[WrappedOrgKey]:
        with self.lock:
            rows = [row for row in self.rows.values() if org_id is None or row["org_id"] == org_id]
        return [
            WrappedOrgKey(row["id"], row["org_id"], row["version"], row["wrapped_dek"], row["kek_id"], row["status"])
            for row in rows
        ]

    def update_wrapped(self, key_id: str, wrapped_dek: bytes, kek_id: str) -> None:
        with self.lock:
            row = self.rows.get(str(key_id))
            if row is None:
                raise KeyNotFoundError("the org encryption key does not exist")
            row["wrapped_dek"] = wrapped_dek
            row["kek_id"] = kek_id

    def _material(self, row: dict, provider: KeyProvider) -> OrgKeyMaterial:
        return OrgKeyMaterial(
            id=row["id"],
            org_id=row["org_id"],
            version=row["version"],
            dek=provider.unwrap(row["wrapped_dek"]),
            kek_id=row["kek_id"],
            status=row["status"],
        )


class PostgresOrgKeyRepository:
    """Org-key rows in Postgres. A connection or a database URL may be supplied."""

    def __init__(self, conn_or_url):
        self._conn = None if isinstance(conn_or_url, str) else conn_or_url
        self.database_url = conn_or_url if isinstance(conn_or_url, str) else None

    def _connection(self):
        if self._conn is not None:
            return _BorrowedConnection(self._conn)
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def get_or_create_active(self, org_id: str, provider: KeyProvider) -> OrgKeyMaterial:
        with self._connection() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"org-key:{org_id}",)).fetchone()
            row = conn.execute(
                "SELECT * FROM org_keys WHERE org_id = %s AND status = 'active' ORDER BY version DESC LIMIT 1",
                (org_id,),
            ).fetchone()
            if row:
                return self._material(row, provider)

            version_row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM org_keys WHERE org_id = %s",
                (org_id,),
            ).fetchone()
            version = int(version_row["next_version"] if isinstance(version_row, dict) else version_row[0])
            dek = generate_dek()
            key_id = str(uuid.uuid4())
            wrapped = provider.wrap(dek)
            conn.execute(
                """
                INSERT INTO org_keys (id, org_id, version, wrapped_dek, kek_id, status)
                VALUES (%s, %s, %s, %s, %s, 'active')
                """,
                (key_id, org_id, version, wrapped, provider.kek_id),
            )
            return OrgKeyMaterial(key_id, org_id, version, dek, provider.kek_id, "active")

    def get_key(self, key_id: str, provider: KeyProvider) -> OrgKeyMaterial:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM org_keys WHERE id = %s", (str(key_id),)).fetchone()
        if row is None:
            raise KeyNotFoundError("the org encryption key does not exist")
        return self._material(row, provider)

    def list_wrapped(self, org_id: str | None = None) -> list[WrappedOrgKey]:
        sql = "SELECT * FROM org_keys"
        params = []
        if org_id is not None:
            sql += " WHERE org_id = %s"
            params.append(org_id)
        with self._connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            WrappedOrgKey(
                str(self._value(row, "id", 0)), str(self._value(row, "org_id", 1)),
                int(self._value(row, "version", 2)), bytes(self._value(row, "wrapped_dek", 3)),
                self._value(row, "kek_id", 4), self._value(row, "status", 5),
            )
            for row in rows
        ]

    def update_wrapped(self, key_id: str, wrapped_dek: bytes, kek_id: str) -> None:
        with self._connection() as conn, conn.transaction():
            cursor = conn.execute(
                "UPDATE org_keys SET wrapped_dek = %s, kek_id = %s WHERE id = %s",
                (wrapped_dek, kek_id, str(key_id)),
            )
            if cursor.rowcount == 0:
                raise KeyNotFoundError("the org encryption key does not exist")

    @staticmethod
    def _value(row, name: str, index: int):
        return row[name] if isinstance(row, dict) else row[index]

    @classmethod
    def _material(cls, row, provider: KeyProvider) -> OrgKeyMaterial:
        return OrgKeyMaterial(
            id=str(cls._value(row, "id", 0)),
            org_id=str(cls._value(row, "org_id", 1)),
            version=int(cls._value(row, "version", 2)),
            dek=provider.unwrap(bytes(cls._value(row, "wrapped_dek", 3))),
            kek_id=cls._value(row, "kek_id", 4),
            status=cls._value(row, "status", 5),
        )


class _BorrowedConnection:
    """Context manager adapter for a caller-owned psycopg connection."""

    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        return False


class EnvelopeCipher:
    """High-level encrypt/decrypt using versioned per-org DEKs."""

    def __init__(self, keys, provider: KeyProvider):
        self.keys = keys
        self.provider = provider

    def encrypt(self, org_id: str, purpose: str, record_id: str, plaintext: bytes) -> EncryptedValue:
        if not isinstance(plaintext, bytes):
            raise TypeError("plaintext must be bytes")
        key = self.keys.get_or_create_active(str(org_id), self.provider)
        aad = aad_for(org_id, purpose, record_id)
        return EncryptedValue(key.id, encrypt_bytes(key.dek, plaintext, aad), key.version)

    def decrypt(self, key_id: str, org_id: str, purpose: str, record_id: str, ciphertext: bytes) -> bytes:
        key = self.keys.get_key(str(key_id), self.provider)
        if key.org_id != str(org_id):
            raise CiphertextAuthenticationError()
        return decrypt_bytes(key.dek, bytes(ciphertext), aad_for(org_id, purpose, record_id))

    def rewrap_org_keys(self, org_id: str, unwrap_provider: KeyProvider,
                        wrap_provider: KeyProvider | None = None) -> int:
        """Re-wrap every DEK of one org after a KEK rotation, without touching secret rows."""
        wrap_provider = wrap_provider or self.provider
        count = 0
        for row in self.keys.list_wrapped(str(org_id)):
            dek = unwrap_provider.unwrap(row.wrapped_dek)
            self.keys.update_wrapped(row.id, wrap_provider.wrap(dek), wrap_provider.kek_id)
            count += 1
        return count


ENVELOPE_VERSION = 1
JSON_ENVELOPE_KEY = "$cinipal_enc"
TEXT_ENVELOPE_PREFIX = "cinipal-enc:v1:"


def _canonical_json_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def encrypt_json_value(cipher: EnvelopeCipher, org_id: str, purpose: str, record_id: str, value) -> dict:
    """Encrypt one JSON value as a ciphertext-only envelope for a JSONB column."""
    encrypted = cipher.encrypt(str(org_id), str(purpose), str(record_id), _canonical_json_bytes(value))
    return {
        JSON_ENVELOPE_KEY: ENVELOPE_VERSION,
        "key_id": encrypted.key_id,
        "record_id": str(record_id),
        "ciphertext": base64.b64encode(encrypted.ciphertext).decode("ascii"),
    }


def is_encrypted_json(value) -> bool:
    return isinstance(value, dict) and value.get(JSON_ENVELOPE_KEY) == ENVELOPE_VERSION


def decrypt_json_value(
    cipher: EnvelopeCipher,
    org_id: str,
    purpose: str,
    value,
    *,
    expected_record_id: str | None = None,
):
    """Decrypt a JSONB envelope. Unmarked values pass through for pre-encryption rows."""
    if not is_encrypted_json(value):
        return copy.deepcopy(value)
    try:
        key_id = str(value["key_id"])
        record_id = str(value["record_id"])
        ciphertext = base64.b64decode(str(value["ciphertext"]), validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise CiphertextAuthenticationError() from exc
    if expected_record_id is not None and record_id != str(expected_record_id):
        raise CiphertextAuthenticationError()
    plaintext = cipher.decrypt(key_id, str(org_id), str(purpose), record_id, ciphertext)
    try:
        return json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CiphertextAuthenticationError() from exc


def encrypt_text_value(cipher: EnvelopeCipher, org_id: str, purpose: str, record_id: str, value: str) -> str:
    """Encrypt text for a text column as one prefixed, ciphertext-only string."""
    envelope = encrypt_json_value(cipher, org_id, purpose, record_id, str(value))
    raw = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return TEXT_ENVELOPE_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def is_encrypted_text(value) -> bool:
    return isinstance(value, str) and value.startswith(TEXT_ENVELOPE_PREFIX)


def decrypt_text_value(
    cipher: EnvelopeCipher,
    org_id: str,
    purpose: str,
    value: str,
    *,
    expected_record_id: str | None = None,
) -> str:
    """Decrypt a text-column envelope. Unmarked values pass through for pre-encryption rows."""
    if not is_encrypted_text(value):
        return "" if value is None else str(value)
    encoded = value[len(TEXT_ENVELOPE_PREFIX):]
    try:
        padded = encoded + "=" * (-len(encoded) % 4)
        envelope = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CiphertextAuthenticationError() from exc
    plaintext = decrypt_json_value(cipher, org_id, purpose, envelope, expected_record_id=expected_record_id)
    if not isinstance(plaintext, str):
        raise CiphertextAuthenticationError()
    return plaintext


def _database_url_from_env() -> str:
    url = (os.environ.get("DATABASE_URL") or "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    host = os.environ.get("POSTGRES_HOST", "postgres")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


_default_cipher: EnvelopeCipher | None = None


def configure_cipher(cipher: EnvelopeCipher | None) -> None:
    """Install the process cipher used by the module-level encrypt/decrypt helpers."""
    global _default_cipher
    _default_cipher = cipher


def default_cipher() -> EnvelopeCipher:
    global _default_cipher
    if _default_cipher is None:
        provider = key_provider_from_env()
        _default_cipher = EnvelopeCipher(PostgresOrgKeyRepository(_database_url_from_env()), provider)
    return _default_cipher


def encrypt(org_id: str, purpose: str, record_id: str, plaintext: bytes) -> bytes:
    """Encrypt bytes with the process envelope cipher; store the returned key id separately."""
    return default_cipher().encrypt(org_id, purpose, record_id, plaintext).ciphertext


def decrypt(key_id: str, org_id: str, purpose: str, record_id: str, ciphertext: bytes) -> bytes:
    """Decrypt bytes encrypted by ``encrypt`` when their org key id is supplied."""
    return default_cipher().decrypt(key_id, org_id, purpose, record_id, ciphertext)
