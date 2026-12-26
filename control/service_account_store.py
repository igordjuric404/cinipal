"""Storage for service accounts and their API key hashes."""

from dataclasses import dataclass, replace
from datetime import datetime
from threading import RLock
from typing import Protocol


@dataclass(frozen=True)
class ServiceAccount:
    id: str
    org_id: str
    name: str
    created_at: datetime
    status: str = "active"
    disabled_at: datetime | None = None


@dataclass(frozen=True)
class ServiceAccountKey:
    id: str
    org_id: str
    service_account_id: str
    prefix: str
    key_hash: str
    created_at: datetime
    status: str = "active"
    revoked_at: datetime | None = None


class ServiceAccountStore(Protocol):
    def add_account(self, row: ServiceAccount) -> ServiceAccount: ...
    def get_account(self, org_id: str, account_id: str) -> ServiceAccount | None: ...
    def list_accounts(self, org_id: str) -> list[ServiceAccount]: ...
    def set_disabled(self, org_id: str, account_id: str, disabled: bool, now: datetime) -> ServiceAccount | None: ...
    def add_key(self, row: ServiceAccountKey) -> ServiceAccountKey: ...
    def get_key(self, org_id: str, account_id: str, key_id: str) -> ServiceAccountKey | None: ...
    def list_keys(self, org_id: str, account_id: str) -> list[ServiceAccountKey]: ...
    def revoke_key(self, org_id: str, account_id: str, key_id: str, now: datetime) -> ServiceAccountKey | None: ...
    def find_active_key(self, org_id: str, key_hash: str) -> ServiceAccountKey | None: ...


class MemoryServiceAccountStore:
    def __init__(self) -> None:
        self._lock = RLock()
        self._accounts: dict[str, ServiceAccount] = {}
        self._keys: dict[str, ServiceAccountKey] = {}
        self._key_ids_by_hash: dict[str, str] = {}

    def add_account(self, row: ServiceAccount) -> ServiceAccount:
        with self._lock:
            if row.id in self._accounts:
                raise ValueError("Duplicate service account id.")
            self._accounts[row.id] = row
            return row

    def get_account(self, org_id: str, account_id: str) -> ServiceAccount | None:
        with self._lock:
            row = self._accounts.get(account_id)
            return row if row and row.org_id == org_id else None

    def list_accounts(self, org_id: str) -> list[ServiceAccount]:
        with self._lock:
            return sorted((r for r in self._accounts.values() if r.org_id == org_id),
                          key=lambda r: (r.created_at, r.id))

    def set_disabled(self, org_id: str, account_id: str, disabled: bool, now: datetime) -> ServiceAccount | None:
        with self._lock:
            row = self.get_account(org_id, account_id)
            if row is None:
                return None
            updated = replace(row, status="disabled" if disabled else "active",
                              disabled_at=(row.disabled_at or now) if disabled else None)
            self._accounts[account_id] = updated
            return updated

    def add_key(self, row: ServiceAccountKey) -> ServiceAccountKey:
        with self._lock:
            if not self.get_account(row.org_id, row.service_account_id):
                raise ValueError("Unknown service account.")
            if row.id in self._keys or row.key_hash in self._key_ids_by_hash:
                raise ValueError("Duplicate service account key.")
            self._keys[row.id] = row
            self._key_ids_by_hash[row.key_hash] = row.id
            return row

    def get_key(self, org_id: str, account_id: str, key_id: str) -> ServiceAccountKey | None:
        with self._lock:
            row = self._keys.get(key_id)
            return row if row and (row.org_id, row.service_account_id) == (org_id, account_id) else None

    def list_keys(self, org_id: str, account_id: str) -> list[ServiceAccountKey]:
        with self._lock:
            return sorted((r for r in self._keys.values() if (r.org_id, r.service_account_id) == (org_id, account_id)),
                          key=lambda r: (r.created_at, r.id))

    def revoke_key(self, org_id: str, account_id: str, key_id: str, now: datetime) -> ServiceAccountKey | None:
        with self._lock:
            row = self.get_key(org_id, account_id, key_id)
            if row is None:
                return None
            updated = replace(row, status="revoked", revoked_at=row.revoked_at or now)
            self._keys[key_id] = updated
            return updated

    def find_active_key(self, org_id: str, key_hash: str) -> ServiceAccountKey | None:
        with self._lock:
            key_id = self._key_ids_by_hash.get(key_hash)
            if key_id is None:
                return None
            row = self._keys[key_id]
            account = self.get_account(org_id, row.service_account_id)
            if row.org_id == org_id and row.status == "active" and account and account.status == "active":
                return row
            return None


def _account(row: dict) -> ServiceAccount:
    return ServiceAccount(**{**row, "id": str(row["id"]), "org_id": str(row["org_id"])})


def _key(row: dict) -> ServiceAccountKey:
    return ServiceAccountKey(**{**row, "id": str(row["id"]), "org_id": str(row["org_id"]),
                                "service_account_id": str(row["service_account_id"])})


class PostgresServiceAccountStore:
    def __init__(self, db) -> None:
        self.db = db

    def add_account(self, row: ServiceAccount) -> ServiceAccount:
        with self.db.connection() as conn:
            stored = conn.execute(
                "INSERT INTO service_accounts (id, org_id, name, created_at) VALUES (%s, %s, %s, %s) RETURNING *",
                (row.id, row.org_id, row.name, row.created_at),
            ).fetchone()
        return _account(stored)

    def get_account(self, org_id: str, account_id: str) -> ServiceAccount | None:
        with self.db.connection() as conn:
            row = conn.execute("SELECT * FROM service_accounts WHERE org_id = %s AND id = %s",
                               (org_id, account_id)).fetchone()
        return _account(row) if row else None

    def list_accounts(self, org_id: str) -> list[ServiceAccount]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT * FROM service_accounts WHERE org_id = %s ORDER BY created_at, id",
                                (org_id,)).fetchall()
        return [_account(row) for row in rows]

    def set_disabled(self, org_id: str, account_id: str, disabled: bool, now: datetime) -> ServiceAccount | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE service_accounts SET status = %s, disabled_at = CASE WHEN %s"
                " THEN COALESCE(disabled_at, %s) ELSE NULL END WHERE org_id = %s AND id = %s RETURNING *",
                ("disabled" if disabled else "active", disabled, now, org_id, account_id),
            ).fetchone()
        return _account(row) if row else None

    def add_key(self, row: ServiceAccountKey) -> ServiceAccountKey:
        with self.db.connection() as conn:
            stored = conn.execute(
                "INSERT INTO service_account_auth.api_keys (id, org_id, service_account_id, prefix, key_hash, created_at)"
                " VALUES (%s, %s, %s, %s, %s, %s) RETURNING *",
                (row.id, row.org_id, row.service_account_id, row.prefix, row.key_hash, row.created_at),
            ).fetchone()
        return _key(stored)

    def get_key(self, org_id: str, account_id: str, key_id: str) -> ServiceAccountKey | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM service_account_auth.api_keys WHERE org_id = %s AND service_account_id = %s AND id = %s",
                (org_id, account_id, key_id),
            ).fetchone()
        return _key(row) if row else None

    def list_keys(self, org_id: str, account_id: str) -> list[ServiceAccountKey]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM service_account_auth.api_keys WHERE org_id = %s AND service_account_id = %s"
                " ORDER BY created_at, id",
                (org_id, account_id),
            ).fetchall()
        return [_key(row) for row in rows]

    def revoke_key(self, org_id: str, account_id: str, key_id: str, now: datetime) -> ServiceAccountKey | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE service_account_auth.api_keys SET status = 'revoked', revoked_at = COALESCE(revoked_at, %s)"
                " WHERE org_id = %s AND service_account_id = %s AND id = %s RETURNING *",
                (now, org_id, account_id, key_id),
            ).fetchone()
        return _key(row) if row else None

    def find_active_key(self, org_id: str, key_hash: str) -> ServiceAccountKey | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT k.* FROM service_account_auth.api_keys k"
                " JOIN service_accounts a ON a.org_id = k.org_id AND a.id = k.service_account_id"
                " WHERE k.key_hash = %s AND k.org_id = %s AND k.status = 'active' AND a.status = 'active'",
                (key_hash, org_id),
            ).fetchone()
        return _key(row) if row else None
