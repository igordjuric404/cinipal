"""Encrypted secret store with versioned secrets, caller isolation, and revocation (M02-02)."""

from __future__ import annotations

import logging
import re
import threading
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from common.crypto import CryptoError, EnvelopeCrypto

from .redaction import redact_text

log = logging.getLogger("cinipal.secrets_store")

SECRET_PURPOSES = ("read", "write", "mcp_auth")
SECRET_STATUSES = ("active", "previous", "revoked")
SECRET_AAD_PURPOSE = "secret"
DEFAULT_SECRET_NAME = "TOKEN"
SECRET_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")

DEFAULT_ALLOWED_CALLERS: dict[str, frozenset[str]] = {
    "read": frozenset({"tool_server"}),
    "write": frozenset({"action_executor"}),
    "mcp_auth": frozenset({"tool_server", "mcp_client"}),
}


class SecretStoreError(Exception):
    """Base error raised by SecretStore. Error text is always redacted."""

    def __init__(self, message: str, *, extra_secrets: tuple[bytes | str, ...] = ()) -> None:
        super().__init__(redact_text(message, extra_secrets))


class SecretNotFoundError(SecretStoreError):
    """Raised when a secret does not exist."""


class SecretRevokedError(SecretStoreError):
    """Raised when attempting to read or re-activate a revoked secret."""


class SecretNotActiveError(SecretStoreError):
    """Raised when attempting to use a non-active secret."""


class CallerNotAllowedError(SecretStoreError):
    """Raised when a caller is not permitted to load a secret of the given purpose."""


class SecretDecryptionError(SecretStoreError):
    """Raised when envelope decryption or authentication tag verification fails."""


class SecretVersion(int):
    """Integer version number returned by put(), also carrying metadata for activate()/get_for_use()."""

    secret_id: str
    org_id: str
    connection_id: str | None
    purpose: str

    def __new__(
        cls,
        version: int,
        *,
        secret_id: str,
        org_id: str,
        connection_id: str | None,
        purpose: str,
    ) -> SecretVersion:
        obj = super().__new__(cls, version)
        obj.secret_id = str(secret_id)
        obj.org_id = str(org_id)
        obj.connection_id = str(connection_id) if connection_id is not None else None
        obj.purpose = str(purpose)
        return obj


@dataclass(frozen=True)
class SecretRecord:
    """Stored row representation of a secret (ciphertext only, never plaintext)."""

    id: str
    org_id: str
    connection_id: str | None
    purpose: str
    version: int
    ciphertext: bytes
    key_id: str
    status: str
    created_at: datetime
    revoked_at: datetime | None = None
    name: str = DEFAULT_SECRET_NAME


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _validate_purpose(purpose: str) -> str:
    if purpose not in SECRET_PURPOSES:
        raise SecretStoreError(f"invalid secret purpose: {purpose!r}")
    return purpose


def _validate_name(name: str) -> str:
    if not isinstance(name, str) or not SECRET_NAME_RE.fullmatch(name):
        raise SecretStoreError("secret name must be letters, digits and underscores, not starting with a digit")
    return name


class MemorySecretRepo:
    """Thread-safe in-memory secrets repository for unit tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.rows: dict[str, SecretRecord] = {}
        self.connection_statuses: dict[str, str] = {}

    def insert_active(
        self,
        *,
        secret_id: str,
        org_id: str,
        connection_id: str | None,
        purpose: str,
        ciphertext: bytes,
        key_id: str,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretRecord:
        with self._lock:
            max_version = 0
            for sid, row in list(self.rows.items()):
                if row.connection_id == connection_id and row.purpose == purpose:
                    max_version = max(max_version, row.version)
                    if row.org_id == org_id and row.name == name and row.status == "active":
                        self.rows[sid] = SecretRecord(
                            id=row.id,
                            org_id=row.org_id,
                            connection_id=row.connection_id,
                            purpose=row.purpose,
                            version=row.version,
                            ciphertext=row.ciphertext,
                            key_id=row.key_id,
                            status="previous",
                            created_at=row.created_at,
                            revoked_at=row.revoked_at,
                            name=row.name,
                        )
            rec = SecretRecord(
                id=secret_id,
                org_id=org_id,
                connection_id=connection_id,
                purpose=purpose,
                version=max_version + 1,
                ciphertext=bytes(ciphertext),
                key_id=key_id,
                status="active",
                created_at=_now_utc(),
                revoked_at=None,
                name=name,
            )
            self.rows[rec.id] = rec
            return rec

    def get_by_id(self, secret_id: str) -> SecretRecord | None:
        with self._lock:
            return self.rows.get(str(secret_id))

    def find_version(
        self,
        *,
        version: int,
        connection_id: str | None,
        purpose: str,
        org_id: str | None = None,
    ) -> SecretRecord | None:
        with self._lock:
            for row in self.rows.values():
                if (
                    row.version == version
                    and row.connection_id == connection_id
                    and row.purpose == purpose
                    and (org_id is None or row.org_id == org_id)
                ):
                    return row
            return None

    def activate(self, secret_id: str) -> SecretRecord:
        with self._lock:
            target = self.rows.get(str(secret_id))
            if target is None:
                raise SecretNotFoundError(f"secret not found: {secret_id}")
            if target.status == "revoked":
                raise SecretRevokedError("cannot re-activate a revoked secret")
            for sid, row in list(self.rows.items()):
                if (
                    sid != target.id
                    and row.org_id == target.org_id
                    and row.connection_id == target.connection_id
                    and row.purpose == target.purpose
                    and row.name == target.name
                    and row.status == "active"
                ):
                    self.rows[sid] = SecretRecord(
                        id=row.id,
                        org_id=row.org_id,
                        connection_id=row.connection_id,
                        purpose=row.purpose,
                        version=row.version,
                        ciphertext=row.ciphertext,
                        key_id=row.key_id,
                        status="previous",
                        created_at=row.created_at,
                        revoked_at=row.revoked_at,
                        name=row.name,
                    )
            activated = SecretRecord(
                id=target.id,
                org_id=target.org_id,
                connection_id=target.connection_id,
                purpose=target.purpose,
                version=target.version,
                ciphertext=target.ciphertext,
                key_id=target.key_id,
                status="active",
                created_at=target.created_at,
                revoked_at=target.revoked_at,
                name=target.name,
            )
            self.rows[target.id] = activated
            return activated

    def rollback(
        self,
        connection_id: str,
        purpose: str,
        *,
        org_id: str | None = None,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretRecord | None:
        with self._lock:
            matching = [
                row
                for row in self.rows.values()
                if row.connection_id == connection_id
                and row.purpose == purpose
                and row.name == name
                and (org_id is None or row.org_id == org_id)
            ]
            current_active = next((r for r in matching if r.status == "active"), None)
            previous_candidates = [
                r
                for r in matching
                if r.status == "previous"
                and (current_active is None or r.version < current_active.version)
            ]
            if current_active is not None:
                self.rows[current_active.id] = SecretRecord(
                    id=current_active.id,
                    org_id=current_active.org_id,
                    connection_id=current_active.connection_id,
                    purpose=current_active.purpose,
                    version=current_active.version,
                    ciphertext=current_active.ciphertext,
                    key_id=current_active.key_id,
                    status="previous",
                    created_at=current_active.created_at,
                    revoked_at=current_active.revoked_at,
                    name=current_active.name,
                )
            if not previous_candidates:
                return None
            target = max(previous_candidates, key=lambda r: r.version)
            restored = SecretRecord(
                id=target.id,
                org_id=target.org_id,
                connection_id=target.connection_id,
                purpose=target.purpose,
                version=target.version,
                ciphertext=target.ciphertext,
                key_id=target.key_id,
                status="active",
                created_at=target.created_at,
                revoked_at=target.revoked_at,
                name=target.name,
            )
            self.rows[restored.id] = restored
            return restored

    def revoke_all(self, connection_id: str, *, org_id: str | None = None) -> int:
        now = _now_utc()
        count = 0
        with self._lock:
            for sid, row in list(self.rows.items()):
                if row.connection_id == connection_id and (org_id is None or row.org_id == org_id):
                    zeroed = b"\x00" * len(row.ciphertext)
                    self.rows[sid] = SecretRecord(
                        id=row.id,
                        org_id=row.org_id,
                        connection_id=row.connection_id,
                        purpose=row.purpose,
                        version=row.version,
                        ciphertext=zeroed,
                        key_id=row.key_id,
                        status="revoked",
                        created_at=row.created_at,
                        revoked_at=row.revoked_at or now,
                        name=row.name,
                    )
                    count += 1
            self.connection_statuses[str(connection_id)] = "credentials_revoked"
        return count

    def list_for_connection(
        self,
        connection_id: str,
        *,
        org_id: str | None = None,
        purpose: str | None = None,
    ) -> list[SecretRecord]:
        with self._lock:
            out = [
                row
                for row in self.rows.values()
                if row.connection_id == connection_id
                and (org_id is None or row.org_id == org_id)
                and (purpose is None or row.purpose == purpose)
            ]
        return sorted(out, key=lambda r: (r.purpose, r.version))

    def get_connection_status(self, connection_id: str) -> str | None:
        with self._lock:
            return self.connection_statuses.get(str(connection_id))


class PostgresSecretRepo:
    """Postgres secrets repository backed by PostgresStore (or any object with .connection())."""

    def __init__(self, store: Any) -> None:
        self._store = store

    @staticmethod
    def _row_to_record(row: Mapping[str, Any]) -> SecretRecord:
        return SecretRecord(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            connection_id=str(row["connection_id"]) if row["connection_id"] is not None else None,
            purpose=str(row["purpose"]),
            version=int(row["version"]),
            ciphertext=bytes(row["ciphertext"]),
            key_id=str(row["key_id"]),
            status=str(row["status"]),
            created_at=row["created_at"],
            revoked_at=row.get("revoked_at"),
            name=str(row["name"]),
        )

    def insert_active(
        self,
        *,
        secret_id: str,
        org_id: str,
        connection_id: str | None,
        purpose: str,
        ciphertext: bytes,
        key_id: str,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretRecord:
        with self._store.connection() as conn:
            with conn.transaction():
                if connection_id is None:
                    conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'previous'
                        WHERE org_id = %s AND connection_id IS NULL AND purpose = %s AND name = %s
                          AND status = 'active'
                        """,
                        (org_id, purpose, name),
                    )
                    max_row = conn.execute(
                        """
                        SELECT COALESCE(MAX(version), 0) AS max_v
                        FROM secrets
                        WHERE connection_id IS NULL AND purpose = %s
                        """,
                        (purpose,),
                    ).fetchone()
                else:
                    conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'previous'
                        WHERE org_id = %s AND connection_id = %s AND purpose = %s AND name = %s
                          AND status = 'active'
                        """,
                        (org_id, connection_id, purpose, name),
                    )
                    max_row = conn.execute(
                        """
                        SELECT COALESCE(MAX(version), 0) AS max_v
                        FROM secrets
                        WHERE connection_id = %s AND purpose = %s
                        """,
                        (connection_id, purpose),
                    ).fetchone()
                next_version = int(max_row["max_v"]) + 1
                row = conn.execute(
                    """
                    INSERT INTO secrets (id, org_id, connection_id, purpose, version, ciphertext, key_id, name, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'active')
                    RETURNING id, org_id, connection_id, purpose, version, ciphertext, key_id, status,
                              created_at, revoked_at, name
                    """,
                    (secret_id, org_id, connection_id, purpose, next_version, ciphertext, key_id, name),
                ).fetchone()
        return self._row_to_record(row)

    def get_by_id(self, secret_id: str) -> SecretRecord | None:
        try:
            uuid.UUID(str(secret_id))
        except ValueError:
            return None
        with self._store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, connection_id, purpose, version, ciphertext, key_id, status,
                       created_at, revoked_at, name
                FROM secrets
                WHERE id = %s
                """,
                (str(secret_id),),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def find_version(
        self,
        *,
        version: int,
        connection_id: str | None,
        purpose: str,
        org_id: str | None = None,
    ) -> SecretRecord | None:
        clauses = ["version = %s", "purpose = %s"]
        params: list[Any] = [version, purpose]
        if connection_id is None:
            clauses.append("connection_id IS NULL")
        else:
            clauses.append("connection_id = %s")
            params.append(connection_id)
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        sql = (
            "SELECT id, org_id, connection_id, purpose, version, ciphertext, key_id, status, "
            "created_at, revoked_at, name FROM secrets WHERE " + " AND ".join(clauses) + " LIMIT 1"
        )
        with self._store.connection() as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
        return self._row_to_record(row) if row else None

    def activate(self, secret_id: str) -> SecretRecord:
        with self._store.connection() as conn:
            with conn.transaction():
                row = conn.execute(
                    """
                    SELECT id, org_id, connection_id, purpose, version, ciphertext, key_id, status,
                           created_at, revoked_at, name
                    FROM secrets
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (str(secret_id),),
                ).fetchone()
                if not row:
                    raise SecretNotFoundError(f"secret not found: {secret_id}")
                if row["status"] == "revoked":
                    raise SecretRevokedError("cannot re-activate a revoked secret")
                if row["connection_id"] is None:
                    conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'previous'
                        WHERE org_id = %s AND connection_id IS NULL AND purpose = %s AND name = %s
                          AND status = 'active' AND id <> %s
                        """,
                        (row["org_id"], row["purpose"], row["name"], row["id"]),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'previous'
                        WHERE org_id = %s AND connection_id = %s AND purpose = %s AND name = %s
                          AND status = 'active' AND id <> %s
                        """,
                        (row["org_id"], row["connection_id"], row["purpose"], row["name"], row["id"]),
                    )
                updated = conn.execute(
                    """
                    UPDATE secrets
                    SET status = 'active'
                    WHERE id = %s
                    RETURNING id, org_id, connection_id, purpose, version, ciphertext, key_id, status,
                              created_at, revoked_at, name
                    """,
                    (row["id"],),
                ).fetchone()
        return self._row_to_record(updated)

    def rollback(
        self,
        connection_id: str,
        purpose: str,
        *,
        org_id: str | None = None,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretRecord | None:
        with self._store.connection() as conn:
            with conn.transaction():
                org_clause = "AND org_id = %s" if org_id is not None else ""
                params: list[Any] = [connection_id, purpose, name]
                if org_id is not None:
                    params.append(org_id)
                active_row = conn.execute(
                    f"""
                    SELECT id, version
                    FROM secrets
                    WHERE connection_id = %s AND purpose = %s AND name = %s {org_clause} AND status = 'active'
                    ORDER BY version DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    tuple(params),
                ).fetchone()
                if active_row is not None:
                    conn.execute(
                        "UPDATE secrets SET status = 'previous' WHERE id = %s",
                        (active_row["id"],),
                    )
                prev_params = list(params)
                version_clause = ""
                if active_row is not None:
                    version_clause = "AND version < %s"
                    prev_params.append(active_row["version"])
                prev_row = conn.execute(
                    f"""
                    SELECT id
                    FROM secrets
                    WHERE connection_id = %s AND purpose = %s AND name = %s {org_clause}
                      AND status = 'previous' {version_clause}
                    ORDER BY version DESC
                    LIMIT 1
                    FOR UPDATE
                    """,
                    tuple(prev_params),
                ).fetchone()
                if not prev_row:
                    return None
                restored = conn.execute(
                    """
                    UPDATE secrets
                    SET status = 'active'
                    WHERE id = %s
                    RETURNING id, org_id, connection_id, purpose, version, ciphertext, key_id, status,
                              created_at, revoked_at, name
                    """,
                    (prev_row["id"],),
                ).fetchone()
        return self._row_to_record(restored)

    def revoke_all(self, connection_id: str, *, org_id: str | None = None) -> int:
        with self._store.connection() as conn:
            with conn.transaction():
                if org_id is not None:
                    rows = conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'revoked',
                            ciphertext = decode(repeat('00', octet_length(ciphertext)), 'hex'),
                            revoked_at = COALESCE(revoked_at, now())
                        WHERE connection_id = %s AND org_id = %s
                        RETURNING id
                        """,
                        (connection_id, org_id),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        UPDATE secrets
                        SET status = 'revoked',
                            ciphertext = decode(repeat('00', octet_length(ciphertext)), 'hex'),
                            revoked_at = COALESCE(revoked_at, now())
                        WHERE connection_id = %s
                        RETURNING id
                        """,
                        (connection_id,),
                    ).fetchall()
                has_connections = conn.execute(
                    "SELECT to_regclass('public.connections') IS NOT NULL AS present"
                ).fetchone()["present"]
                if has_connections:
                    if org_id is not None:
                        conn.execute(
                            """
                            UPDATE connections
                            SET status = 'credentials_revoked', updated_at = now()
                            WHERE id = %s AND org_id = %s
                            """,
                            (connection_id, org_id),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE connections
                            SET status = 'credentials_revoked', updated_at = now()
                            WHERE id = %s
                            """,
                            (connection_id,),
                        )
        return len(rows)

    def list_for_connection(
        self,
        connection_id: str,
        *,
        org_id: str | None = None,
        purpose: str | None = None,
    ) -> list[SecretRecord]:
        clauses = ["connection_id = %s"]
        params: list[Any] = [connection_id]
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        if purpose is not None:
            clauses.append("purpose = %s")
            params.append(purpose)
        sql = (
            "SELECT id, org_id, connection_id, purpose, version, ciphertext, key_id, status, "
            "created_at, revoked_at, name FROM secrets WHERE "
            + " AND ".join(clauses)
            + " ORDER BY purpose ASC, version ASC"
        )
        with self._store.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_record(r) for r in rows]


def secret_repo_for_store(store: Any | None) -> MemorySecretRepo | PostgresSecretRepo:
    if store is None:
        return MemorySecretRepo()
    if isinstance(store, (MemorySecretRepo, PostgresSecretRepo)):
        return store
    if getattr(store, "is_memory", False):
        db = getattr(store, "db", store)
        repo = getattr(db, "_secret_repo", None)
        if repo is None:
            repo = MemorySecretRepo()
            db._secret_repo = repo
        return repo
    return PostgresSecretRepo(store)


class SecretStore:
    """High-level encrypted secret store API for connection credentials (M02-02)."""

    def __init__(
        self,
        crypto: EnvelopeCrypto,
        store: Any | None = None,
        *,
        allowed_callers: Mapping[str, frozenset[str]] | None = None,
        on_connection_revoked: Callable[[str | None, str], None] | None = None,
    ) -> None:
        self.crypto = crypto
        self.repo = secret_repo_for_store(store)
        self.allowed_callers: dict[str, frozenset[str]] = (
            {k: frozenset(v) for k, v in allowed_callers.items()}
            if allowed_callers is not None
            else dict(DEFAULT_ALLOWED_CALLERS)
        )
        self._on_connection_revoked = on_connection_revoked

    def put(
        self,
        org: str,
        connection: str | None,
        purpose: str,
        value: bytes | str,
        *,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretVersion:
        """Encrypt and store a new active credential version for (org, connection, purpose, name)."""
        purpose = _validate_purpose(purpose)
        name = _validate_name(name)
        raw_bytes = value.encode("utf-8") if isinstance(value, str) else bytes(value)
        if not raw_bytes:
            raise SecretStoreError("secret value must not be empty")
        secret_id = str(uuid.uuid4())
        try:
            ciphertext, key_id = self.crypto.encrypt_with_key(
                org,
                SECRET_AAD_PURPOSE,
                secret_id,
                raw_bytes,
            )
            record = self.repo.insert_active(
                secret_id=secret_id,
                org_id=org,
                connection_id=connection,
                purpose=purpose,
                ciphertext=ciphertext,
                key_id=key_id,
                name=name,
            )
        except SecretStoreError:
            raise
        except Exception as exc:
            raise SecretStoreError(
                f"failed to store secret for connection={connection} purpose={purpose}: {exc}",
                extra_secrets=(raw_bytes,),
            ) from None
        log.info(
            "secret stored: id=%s org=%s connection=%s purpose=%s version=%d",
            record.id,
            record.org_id,
            record.connection_id,
            record.purpose,
            record.version,
        )
        return SecretVersion(
            record.version,
            secret_id=record.id,
            org_id=record.org_id,
            connection_id=record.connection_id,
            purpose=record.purpose,
        )

    def get_for_use(
        self,
        secret_id: str,
        caller: str,
        *,
        org_id: str | None = None,
    ) -> bytes:
        """Decrypt and return an active secret only for an allowed caller."""
        record = self.repo.get_by_id(secret_id)
        if record is None:
            raise SecretNotFoundError(f"secret not found: {secret_id}")
        allowed = self.allowed_callers.get(record.purpose, frozenset())
        if caller not in allowed:
            raise CallerNotAllowedError(
                f"caller {caller!r} is not allowed to load purpose {record.purpose!r}"
            )
        if record.status == "revoked":
            raise SecretRevokedError(f"secret {secret_id} is revoked")
        if record.status != "active":
            raise SecretNotActiveError(f"secret {secret_id} is not active (status={record.status})")
        aad_org = org_id if org_id is not None else record.org_id
        try:
            plaintext = self.crypto.decrypt_with_key(
                aad_org,
                SECRET_AAD_PURPOSE,
                record.id,
                record.key_id,
                record.ciphertext,
            )
        except CryptoError as exc:
            raise SecretDecryptionError(f"failed to decrypt secret {secret_id}: {exc}") from None
        except Exception as exc:
            raise SecretDecryptionError(f"failed to decrypt secret {secret_id}: {exc}") from None
        return plaintext

    def activate(
        self,
        version: SecretVersion | str | int,
        *,
        connection: str | None = None,
        purpose: str | None = None,
        org: str | None = None,
    ) -> SecretVersion:
        """Activate a non-revoked secret version. Refuses revoked secrets."""
        if isinstance(version, SecretVersion):
            target_id = version.secret_id
        elif isinstance(version, str):
            target_id = version
        else:
            if purpose is None:
                raise SecretStoreError("purpose is required when activating by integer version")
            _validate_purpose(purpose)
            found = self.repo.find_version(
                version=int(version),
                connection_id=connection,
                purpose=purpose,
                org_id=org,
            )
            if found is None:
                raise SecretNotFoundError(
                    f"secret version {version} not found for connection={connection} purpose={purpose}"
                )
            target_id = found.id
        activated = self.repo.activate(target_id)
        log.info(
            "secret activated: id=%s org=%s connection=%s purpose=%s version=%d",
            activated.id,
            activated.org_id,
            activated.connection_id,
            activated.purpose,
            activated.version,
        )
        return SecretVersion(
            activated.version,
            secret_id=activated.id,
            org_id=activated.org_id,
            connection_id=activated.connection_id,
            purpose=activated.purpose,
        )

    def rollback(
        self,
        connection: str,
        purpose: str,
        *,
        org: str | None = None,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretVersion | None:
        """Restore the previous non-revoked secret version, or leave none active if none exists."""
        purpose = _validate_purpose(purpose)
        restored = self.repo.rollback(connection, purpose, org_id=org, name=name)
        if restored is None:
            log.info("secret rollback left no active secret: connection=%s purpose=%s", connection, purpose)
            return None
        log.info(
            "secret rolled back: id=%s org=%s connection=%s purpose=%s version=%d",
            restored.id,
            restored.org_id,
            restored.connection_id,
            restored.purpose,
            restored.version,
        )
        return SecretVersion(
            restored.version,
            secret_id=restored.id,
            org_id=restored.org_id,
            connection_id=restored.connection_id,
            purpose=restored.purpose,
        )

    def active_secret(
        self,
        connection: str,
        purpose: str,
        *,
        org: str | None = None,
        name: str = DEFAULT_SECRET_NAME,
    ) -> SecretRecord | None:
        """Return the active secret record whose name equals `name` exactly, or None."""
        purpose = _validate_purpose(purpose)
        rows = self.repo.list_for_connection(connection, org_id=org, purpose=purpose)
        return next((r for r in rows if r.status == "active" and r.name == name), None)

    def revoke_all(self, connection: str, *, org: str | None = None) -> int:
        """Revoke and zero every secret for a connection and mark it credentials_revoked."""
        count = self.repo.revoke_all(connection, org_id=org)
        if self._on_connection_revoked is not None:
            self._on_connection_revoked(org, connection)
        log.info("connection credentials revoked: connection=%s org=%s count=%d", connection, org, count)
        return count
