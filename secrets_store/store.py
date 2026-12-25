"""Versioned encrypted integration credentials.

The public methods implement the M02-02 contract: put, get_for_use, activate,
rollback and revoke_all. Plaintext exists only in memory for the duration of an
encrypt/decrypt call; rows and exceptions carry ciphertext, ids and statuses only.
"""

import base64
import os
import re
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Mapping

import psycopg
from psycopg.rows import dict_row

from common.crypto import (
    CiphertextAuthenticationError,
    EnvelopeCipher,
    KeyProvider,
    MemoryOrgKeyRepository,
    PostgresOrgKeyRepository,
    key_provider_from_env,
)

PURPOSES = frozenset({"read", "write", "mcp_auth"})
STATUSES = frozenset({"active", "previous", "revoked"})
CALLER_TOOL_SERVER = "tool_server"
CALLER_ACTION_EXECUTOR = "action_executor"
ALLOWED_CALLERS = {
    "read": frozenset({CALLER_TOOL_SERVER}),
    "write": frozenset({CALLER_ACTION_EXECUTOR}),
    "mcp_auth": frozenset({CALLER_TOOL_SERVER}),
}

_TOKEN_RE = re.compile(r"(xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|sk-ant-[A-Za-z0-9_-]+)")
_SECRET_ENV_KEYS = (
    "SLACK_BOT_TOKEN",
    "SLACK_APP_TOKEN",
    "STANDIN_SLACK_BOT_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CINIPAL_CONNECTOR_SERVICE_KEY",
    "E2E_TEST_TOKEN",
    "CURSOR_API_KEY",
)
_WINDOW = 16
_FORMS_CACHE: tuple = (None, (), frozenset())


def redact(text: object) -> str:
    """Remove token-shaped text and configured environment secrets without importing connector code.

    This mirrors connector/app/messages.py: exact values plus reversed, hex, base64 and
    base64url forms, including whitespace-split forms, are scrubbed from error text.
    """
    out = str(text)
    exact, windows = _secret_forms()
    for form in exact:
        out = out.replace(form, "[redacted]")
    out = _TOKEN_RE.sub("[redacted]", out)
    return _scrub_windows(out, windows) if windows else out


def _forms_of(value: str) -> list[str]:
    raw = value.encode()
    forms = [value, value[::-1], raw.hex(), raw.hex().upper()]
    for offset in range(3):
        encoded = base64.b64encode(b"\0" * offset + raw).decode()
        stable = encoded[(4 if offset else 0): 4 * ((offset + len(raw)) // 3)]
        forms += [stable, stable.replace("+", "-").replace("/", "_")]
    return forms


def _secret_forms() -> tuple[tuple, frozenset]:
    global _FORMS_CACHE
    values = tuple(os.environ.get(key, "") for key in _SECRET_ENV_KEYS)
    if _FORMS_CACHE[0] == values:
        return _FORMS_CACHE[1], _FORMS_CACHE[2]
    exact, windows = set(), set()
    for value in values:
        if len(value) <= 8:
            continue
        for form in _forms_of(value):
            if len(form) >= _WINDOW:
                windows.update(form[index:index + _WINDOW] for index in range(len(form) - _WINDOW + 1))
            elif len(form) >= 8 or form == value:
                exact.add(form)
    exact_tuple = tuple(sorted(exact, key=len, reverse=True))
    _FORMS_CACHE = (values, exact_tuple, frozenset(windows))
    return exact_tuple, _FORMS_CACHE[2]


def _scrub_windows(text: str, windows: frozenset) -> str:
    keep = [index for index, char in enumerate(text) if not char.isspace()]
    if len(keep) < _WINDOW:
        return text
    squeezed = "".join(text[index] for index in keep)
    hit = bytearray(len(text))
    for index in range(len(squeezed) - _WINDOW + 1):
        if squeezed[index:index + _WINDOW] in windows:
            start, end = keep[index], keep[index + _WINDOW - 1]
            hit[start:end + 1] = b"\x01" * (end + 1 - start)
    if not any(hit):
        return text
    out, index = [], 0
    while index < len(text):
        if hit[index]:
            while index < len(text) and hit[index]:
                index += 1
            out.append("[redacted]")
        else:
            out.append(text[index])
            index += 1
    return "".join(out)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class SecretRecord:
    id: str
    org_id: str
    connection_id: str | None
    purpose: str
    version: int
    ciphertext: bytes = field(repr=False)
    key_id: str = ""
    status: str = "active"
    created_at: datetime = field(default_factory=utc_now)
    revoked_at: datetime | None = None

    def public_dict(self) -> dict:
        """Metadata safe to return or log: no ciphertext and, of course, no plaintext."""
        return {
            "id": self.id,
            "org_id": self.org_id,
            "connection_id": self.connection_id,
            "purpose": self.purpose,
            "version": self.version,
            "key_id": self.key_id,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
        }


class SecretVersion(int):
    """Integer version returned by put, carrying the new row's opaque secret id."""

    def __new__(cls, value: int, secret_id: str):
        obj = int.__new__(cls, value)
        obj.secret_id = secret_id
        return obj


class SecretStoreError(Exception):
    """Base secret-store failure with deliberately generic, redacted text."""


class SecretNotFoundError(SecretStoreError):
    def __init__(self):
        super().__init__("the requested credential version does not exist")


class SecretRevokedError(SecretStoreError):
    def __init__(self):
        super().__init__("the requested credential version has been revoked")


class SecretInactiveError(SecretStoreError):
    def __init__(self):
        super().__init__("the requested credential version is not active")


class SecretAccessDeniedError(SecretStoreError, PermissionError):
    def __init__(self):
        super().__init__("this caller is not allowed to use the requested credential")


class SecretDecryptionError(SecretStoreError):
    def __init__(self):
        super().__init__("the stored credential could not be decrypted")


def _purpose(value: str) -> str:
    purpose = str(value or "").strip().lower()
    if purpose not in PURPOSES:
        raise ValueError("purpose must be one of read, write or mcp_auth")
    return purpose


def _bytes(value: bytes | bytearray | memoryview | str) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, (bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, str):
        return value.encode("utf-8")
    raise TypeError("credential value must be bytes or text")


def _connection(value) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    return str(value).strip()


class SecretStoreBase:
    def __init__(self, cipher: EnvelopeCipher):
        self.cipher = cipher

    def put(self, org, connection, purpose, value) -> int:
        """Store a new active credential version and return its integer version."""
        org_id = str(org or "").strip()
        if not org_id:
            raise ValueError("org must not be empty")
        connection_id = _connection(connection)
        purpose = _purpose(purpose)
        plaintext = _bytes(value)
        version = self._next_version(connection_id, purpose)
        secret_id = str(uuid.uuid4())
        encrypted = self.cipher.encrypt(org_id, "secret", secret_id, plaintext)
        row = SecretRecord(
            id=secret_id,
            org_id=org_id,
            connection_id=connection_id,
            purpose=purpose,
            version=version,
            ciphertext=encrypted.ciphertext,
            key_id=encrypted.key_id,
            status="active",
        )
        stored_version = self._insert_new_active(row)
        if stored_version is not None:
            version = stored_version
        return SecretVersion(version, secret_id)

    def get_for_use(self, secret_id, caller) -> bytes:
        """Decrypt an active credential for the one caller class allowed for its purpose."""
        if hasattr(secret_id, "secret_id"):
            secret_id = secret_id.secret_id
        row = self._get(str(secret_id))
        if row is None:
            raise SecretNotFoundError()
        if row.status == "revoked":
            raise SecretRevokedError()
        if row.status != "active":
            raise SecretInactiveError()
        if str(caller or "").strip() not in ALLOWED_CALLERS[row.purpose]:
            raise SecretAccessDeniedError()
        try:
            return self.cipher.decrypt(row.key_id, row.org_id, "secret", row.id, row.ciphertext)
        except CiphertextAuthenticationError:
            raise SecretDecryptionError() from None

    def activate(self, connection=None, purpose=None, version=None) -> int:
        """Re-activate a non-revoked version.

        Production callers pass ``(connection, purpose, version)``. For the ticket-shaped
        shorthand ``activate(version)``, a globally unique version number is accepted.
        """
        if purpose is None and version is None:
            if hasattr(connection, "secret_id"):
                row = self._get(connection.secret_id)
                if row is None:
                    raise SecretNotFoundError()
            else:
                try:
                    only_version = int(connection)
                except (TypeError, ValueError) as exc:
                    raise ValueError("activate needs connection, purpose and version") from exc
                matches = self._rows_with_version(only_version)
                if len(matches) != 1:
                    raise ValueError("activate(version) is only valid when the version is globally unique")
                row = matches[0]
        else:
            if connection is None or purpose is None or version is None:
                raise ValueError("activate needs connection, purpose and version")
            row = self._get_by_coordinates(_connection(connection), _purpose(purpose), int(version))
            if row is None:
                raise SecretNotFoundError()
        if row.status == "revoked":
            raise SecretRevokedError()
        self._activate(row)
        return row.version

    def rollback(self, connection, purpose, *, org_id: str | None = None) -> int | None:
        """Re-activate the newest previous version; leave no active version when there is none."""
        connection_id = _connection(connection)
        purpose = _purpose(purpose)
        previous = self._latest_previous(connection_id, purpose, org_id=org_id)
        self._rollback(connection_id, purpose, previous, org_id=org_id)
        return previous.version if previous else None

    def revoke_all(self, connection, *, org_id: str | None = None) -> int:
        """Irreversibly revoke and erase every credential version of one connection."""
        connection_id = _connection(connection)
        if connection_id is None:
            raise ValueError("connection must not be empty")
        count = self._revoke_connection(connection_id, org_id=org_id)
        self._mark_connection_credentials_revoked(connection_id, org_id=org_id)
        return count

    def active_secret(self, connection, purpose, *, org_id: str | None = None) -> SecretRecord | None:
        """The active row metadata for callers that need its id; never the plaintext."""
        return self._active(_connection(connection), _purpose(purpose), org_id=org_id)

    def list_connection_secrets(self, connection, *, org_id: str | None = None) -> list[SecretRecord]:
        return self._list_connection(_connection(connection), org_id=org_id)

    # Persistence primitives implemented by the memory and Postgres backends.
    def _next_version(self, connection_id: str | None, purpose: str) -> int:
        raise NotImplementedError

    def _insert_new_active(self, row: SecretRecord) -> int | None:
        raise NotImplementedError

    def _get(self, secret_id: str) -> SecretRecord | None:
        raise NotImplementedError

    def _get_by_coordinates(self, connection_id: str | None, purpose: str, version: int) -> SecretRecord | None:
        raise NotImplementedError

    def _rows_with_version(self, version: int) -> list[SecretRecord]:
        raise NotImplementedError

    def _activate(self, row: SecretRecord) -> None:
        raise NotImplementedError

    def _latest_previous(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        raise NotImplementedError

    def _rollback(self, connection_id: str | None, purpose: str, previous: SecretRecord | None,
                  *, org_id: str | None) -> None:
        raise NotImplementedError

    def _revoke_connection(self, connection_id: str, *, org_id: str | None) -> int:
        raise NotImplementedError

    def _mark_connection_credentials_revoked(self, connection_id: str, *, org_id: str | None) -> None:
        raise NotImplementedError

    def _active(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        raise NotImplementedError

    def _list_connection(self, connection_id: str | None, *, org_id: str | None) -> list[SecretRecord]:
        raise NotImplementedError


class InMemorySecretStore(SecretStoreBase):
    """Thread-safe backend for unit tests; it keeps ciphertext only, never plaintext."""

    def __init__(self, cipher: EnvelopeCipher):
        super().__init__(cipher)
        self.lock = threading.RLock()
        self.rows: dict[str, SecretRecord] = {}
        self.connection_marks: dict[str, str] = {}

    @classmethod
    def with_local_key(cls, kek: bytes | None = None) -> "InMemorySecretStore":
        from common.crypto import LocalKekProvider

        provider = LocalKekProvider(kek or os.urandom(32))
        return cls(EnvelopeCipher(MemoryOrgKeyRepository(), provider))

    def connection_status(self, connection_id: str) -> str | None:
        return self.connection_marks.get(str(connection_id))

    def _matches(self, row: SecretRecord, connection_id: str | None, purpose: str | None = None,
                 org_id: str | None = None) -> bool:
        return (
            row.connection_id == connection_id
            and (purpose is None or row.purpose == purpose)
            and (org_id is None or row.org_id == org_id)
        )

    def _next_version(self, connection_id: str | None, purpose: str) -> int:
        with self.lock:
            return 1 + max(
                (row.version for row in self.rows.values() if self._matches(row, connection_id, purpose)),
                default=0,
            )

    def _insert_new_active(self, row: SecretRecord) -> int:
        with self.lock:
            for key, existing in list(self.rows.items()):
                if self._matches(existing, row.connection_id, row.purpose) and existing.status == "active":
                    self.rows[key] = replace(existing, status="previous")
            self.rows[row.id] = row
            return row.version

    def _get(self, secret_id: str) -> SecretRecord | None:
        with self.lock:
            return self.rows.get(secret_id)

    def _get_by_coordinates(self, connection_id: str | None, purpose: str, version: int) -> SecretRecord | None:
        with self.lock:
            for row in self.rows.values():
                if self._matches(row, connection_id, purpose) and row.version == version:
                    return row
            return None

    def _rows_with_version(self, version: int) -> list[SecretRecord]:
        with self.lock:
            return [row for row in self.rows.values() if row.version == version]

    def _activate(self, row: SecretRecord) -> None:
        with self.lock:
            for key, existing in list(self.rows.items()):
                if self._matches(existing, row.connection_id, row.purpose) and existing.status == "active":
                    self.rows[key] = replace(existing, status="previous")
            self.rows[row.id] = replace(row, status="active", revoked_at=None)

    def _latest_previous(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        with self.lock:
            rows = [
                row for row in self.rows.values()
                if self._matches(row, connection_id, purpose, org_id) and row.status == "previous"
            ]
            return max(rows, key=lambda row: row.version, default=None)

    def _rollback(self, connection_id: str | None, purpose: str, previous: SecretRecord | None,
                  *, org_id: str | None) -> None:
        with self.lock:
            for key, existing in list(self.rows.items()):
                if self._matches(existing, connection_id, purpose, org_id) and existing.status == "active":
                    self.rows[key] = replace(existing, status="previous")
            if previous is not None:
                self.rows[previous.id] = replace(self.rows[previous.id], status="active", revoked_at=None)

    def _revoke_connection(self, connection_id: str, *, org_id: str | None) -> int:
        now = utc_now()
        count = 0
        with self.lock:
            for key, row in list(self.rows.items()):
                if not self._matches(row, connection_id, org_id=org_id):
                    continue
                if row.status != "revoked":
                    count += 1
                self.rows[key] = replace(row, status="revoked", ciphertext=b"", revoked_at=row.revoked_at or now)
        return count

    def _mark_connection_credentials_revoked(self, connection_id: str, *, org_id: str | None) -> None:
        del org_id
        self.connection_marks[connection_id] = "credentials_revoked"

    def _active(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        with self.lock:
            for row in self.rows.values():
                if self._matches(row, connection_id, purpose, org_id) and row.status == "active":
                    return row
            return None

    def _list_connection(self, connection_id: str | None, *, org_id: str | None) -> list[SecretRecord]:
        with self.lock:
            rows = [row for row in self.rows.values() if self._matches(row, connection_id, org_id=org_id)]
        return sorted(rows, key=lambda row: (row.purpose, row.version))


class PostgresSecretStore(SecretStoreBase):
    """Postgres-backed credential store. Each write is a transaction; plaintext is never persisted."""

    def __init__(self, database_url: str, key_provider: KeyProvider | None = None):
        self.database_url = database_url
        self.key_provider = key_provider or key_provider_from_env()
        super().__init__(EnvelopeCipher(PostgresOrgKeyRepository(database_url), self.key_provider))

    def _connect(self):
        return psycopg.connect(self.database_url, row_factory=dict_row)

    @staticmethod
    def _record(row: Mapping) -> SecretRecord:
        return SecretRecord(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            connection_id=str(row["connection_id"]) if row["connection_id"] is not None else None,
            purpose=row["purpose"],
            version=int(row["version"]),
            ciphertext=bytes(row["ciphertext"]),
            key_id=str(row["key_id"]),
            status=row["status"],
            created_at=row["created_at"],
            revoked_at=row["revoked_at"],
        )

    def _next_version(self, connection_id: str | None, purpose: str) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(MAX(version), 0) + 1 AS next_version
                FROM secrets
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s
                """,
                (connection_id, purpose),
            ).fetchone()
        return int(row["next_version"])

    def _insert_new_active(self, row: SecretRecord) -> int:
        with self._connect() as conn, conn.transaction():
            lock_key = f"secret-version:{row.connection_id or '<null>'}:{row.purpose}"
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (lock_key,)).fetchone()
            conn.execute(
                """
                UPDATE secrets
                SET status = 'previous'
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND status = 'active'
                """,
                (row.connection_id, row.purpose),
            )
            version_row = conn.execute(
                """
                SELECT COALESCE(MAX(version), 0) + 1 AS next_version
                FROM secrets
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s
                """,
                (row.connection_id, row.purpose),
            ).fetchone()
            version = int(version_row["next_version"])
            conn.execute(
                """
                INSERT INTO secrets
                    (id, org_id, connection_id, purpose, version, ciphertext, key_id, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (row.id, row.org_id, row.connection_id, row.purpose, version,
                 row.ciphertext, row.key_id, row.status),
            )
            return version

    def _get(self, secret_id: str) -> SecretRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM secrets WHERE id = %s", (secret_id,)).fetchone()
        return self._record(row) if row else None

    def _get_by_coordinates(self, connection_id: str | None, purpose: str, version: int) -> SecretRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM secrets
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND version = %s
                """,
                (connection_id, purpose, version),
            ).fetchone()
        return self._record(row) if row else None

    def _rows_with_version(self, version: int) -> list[SecretRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM secrets WHERE version = %s", (version,)).fetchall()
        return [self._record(row) for row in rows]

    def _activate(self, row: SecretRecord) -> None:
        with self._connect() as conn, conn.transaction():
            current = conn.execute("SELECT status FROM secrets WHERE id = %s FOR UPDATE", (row.id,)).fetchone()
            if current is None:
                raise SecretNotFoundError()
            if current["status"] == "revoked":
                raise SecretRevokedError()
            conn.execute(
                """
                UPDATE secrets
                SET status = 'previous'
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND status = 'active'
                """,
                (row.connection_id, row.purpose),
            )
            conn.execute("UPDATE secrets SET status = 'active', revoked_at = NULL WHERE id = %s", (row.id,))

    def _latest_previous(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        sql = """
            SELECT * FROM secrets
            WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND status = 'previous'
        """
        params: list = [connection_id, purpose]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        sql += " ORDER BY version DESC LIMIT 1"
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
        return self._record(row) if row else None

    def _rollback(self, connection_id: str | None, purpose: str, previous: SecretRecord | None,
                  *, org_id: str | None) -> None:
        where_org = " AND org_id = %s" if org_id is not None else ""
        params: list = [connection_id, purpose]
        if org_id is not None:
            params.append(org_id)
        with self._connect() as conn, conn.transaction():
            conn.execute(
                f"""
                UPDATE secrets
                SET status = 'previous'
                WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND status = 'active'{where_org}
                """,
                params,
            )
            if previous is not None:
                state = conn.execute("SELECT status FROM secrets WHERE id = %s FOR UPDATE", (previous.id,)).fetchone()
                if state and state["status"] != "revoked":
                    conn.execute("UPDATE secrets SET status = 'active', revoked_at = NULL WHERE id = %s", (previous.id,))

    def _revoke_connection(self, connection_id: str, *, org_id: str | None) -> int:
        sql = """
            UPDATE secrets
            SET status = 'revoked', ciphertext = %s, revoked_at = COALESCE(revoked_at, now())
            WHERE connection_id = %s AND status <> 'revoked'
        """
        params: list = [b"", connection_id]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        with self._connect() as conn, conn.transaction():
            cursor = conn.execute(sql, params)
            return int(cursor.rowcount if cursor.rowcount is not None else 0)

    def _mark_connection_credentials_revoked(self, connection_id: str, *, org_id: str | None) -> None:
        # M02-03 introduces connections. Until then the table is absent and the secret
        # rows are the complete revocation record; afterwards this update marks the connection.
        sql = """
            UPDATE connections
            SET status = 'credentials_revoked', updated_at = now()
            WHERE id = %s
        """
        params: list = [connection_id]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        with self._connect() as conn, conn.transaction():
            exists = conn.execute("SELECT to_regclass('connections') AS table_name").fetchone()["table_name"]
            if exists:
                conn.execute(sql, params)

    def _active(self, connection_id: str | None, purpose: str, *, org_id: str | None) -> SecretRecord | None:
        sql = """
            SELECT * FROM secrets
            WHERE connection_id IS NOT DISTINCT FROM %s AND purpose = %s AND status = 'active'
        """
        params: list = [connection_id, purpose]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        with self._connect() as conn:
            row = conn.execute(sql + " LIMIT 1", params).fetchone()
        return self._record(row) if row else None

    def _list_connection(self, connection_id: str | None, *, org_id: str | None) -> list[SecretRecord]:
        sql = "SELECT * FROM secrets WHERE connection_id IS NOT DISTINCT FROM %s"
        params: list = [connection_id]
        if org_id is not None:
            sql += " AND org_id = %s"
            params.append(org_id)
        sql += " ORDER BY purpose, version"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._record(row) for row in rows]


def _database_url_from_env(env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    url = (env.get("DATABASE_URL") or "").strip()
    if url:
        return url
    user = env.get("POSTGRES_USER", "cinipal")
    password = env.get("POSTGRES_PASSWORD", "cinipal")
    db = env.get("POSTGRES_DB", "cinipal")
    host = env.get("POSTGRES_HOST", "postgres")
    port = env.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


_default_store: SecretStoreBase | None = None


def configure(store: SecretStoreBase | None) -> None:
    """Install the process-wide store used by the ticket-shaped module functions."""
    global _default_store
    _default_store = store


def default_store() -> SecretStoreBase:
    global _default_store
    if _default_store is None:
        _default_store = PostgresSecretStore(_database_url_from_env())
    return _default_store


def put(org, connection, purpose, value) -> int:
    return default_store().put(org, connection, purpose, value)


def get_for_use(secret_id, caller) -> bytes:
    return default_store().get_for_use(secret_id, caller)


def activate(connection=None, purpose=None, version=None) -> int:
    return default_store().activate(connection, purpose, version)


def rollback(connection, purpose, *, org_id: str | None = None) -> int | None:
    return default_store().rollback(connection, purpose, org_id=org_id)


def revoke_all(connection, *, org_id: str | None = None) -> int:
    return default_store().revoke_all(connection, org_id=org_id)
