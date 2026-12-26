"""Postgres connection wrapper and org helpers for connector/app/store."""

import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

DEFAULT_ORG_ID = "00000000-0000-4000-8000-000000000001"
DEFAULT_ORG_NAME = "default"


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: datetime | str | None, timespec: str = "milliseconds") -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return value.astimezone(timezone.utc).isoformat(timespec=timespec)


def str_uuid(value) -> str | None:
    return str(value) if value is not None else None


def database_url_from_env() -> str:
    url = (os.environ.get("CINIPAL_RUNTIME_DATABASE_URL") or os.environ.get("DATABASE_URL", "")).strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    host = os.environ.get("POSTGRES_HOST", "postgres")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


class PostgresStore:
    """Thread-safe Postgres store client with an optional bounded connection pool."""

    is_memory = False

    def __init__(self, database_url: str, *, crypto=None, pool_size: int = 0):
        self.database_url = database_url
        self.crypto = crypto
        self.pool = None
        if pool_size:
            from psycopg_pool import ConnectionPool

            self.pool = ConnectionPool(
                database_url, min_size=0, max_size=pool_size, max_waiting=pool_size * 4,
                timeout=5, kwargs={"row_factory": dict_row}, open=True,
            )
        self._transaction_connection: ContextVar[psycopg.Connection | None] = ContextVar(
            "postgres_transaction_connection", default=None,
        )

    @contextmanager
    def connection(self) -> Iterator[psycopg.Connection]:
        active = self._transaction_connection.get()
        if active is not None:
            yield active
            return
        if self.pool is not None:
            with self.pool.connection() as conn:
                yield conn
            return
        with psycopg.connect(self.database_url, row_factory=dict_row) as conn:
            yield conn

    def close(self) -> None:
        if self.pool is not None:
            self.pool.close()

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection]:
        with self.connection() as conn, conn.transaction():
            token = self._transaction_connection.set(conn)
            try:
                yield conn
            finally:
                self._transaction_connection.reset(token)


def create_org(store, name: str, org_id: str | None = None, *, timezone_name: str = "UTC") -> dict:
    oid = org_id or str(uuid.uuid4())
    if store.is_memory:
        with store.db.lock:
            for existing in store.db.orgs.values():
                if existing["name"] == name:
                    return dict(existing)
            row = {
                "id": oid,
                "org_id": oid,
                "name": name,
                "timezone": timezone_name,
                "block_manual_work": False,
                "cap_notify_channel": None,
                "cap_thresholds": [80, 100],
                "created_at": now_utc(),
            }
            store.db.orgs[oid] = row
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO orgs (id, org_id, name, timezone)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
            RETURNING id, org_id, name, timezone, block_manual_work, cap_notify_channel, cap_thresholds, created_at
            """,
            (oid, oid, name, timezone_name),
        ).fetchone()
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "name": row["name"],
        "timezone": row.get("timezone") or "UTC",
        "block_manual_work": bool(row.get("block_manual_work", False)),
        "cap_notify_channel": row.get("cap_notify_channel"),
        "cap_thresholds": list(row.get("cap_thresholds") or [80, 100]),
        "created_at": row["created_at"],
    }


def get_org(store, org_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.orgs.get(org_id)
            return dict(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, name, timezone, block_manual_work, cap_notify_channel, cap_thresholds, created_at
            FROM orgs
            WHERE org_id = %s
            """,
            (org_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "name": row["name"],
        "timezone": row.get("timezone") or "UTC",
        "block_manual_work": bool(row.get("block_manual_work", False)),
        "cap_notify_channel": row.get("cap_notify_channel"),
        "cap_thresholds": list(row.get("cap_thresholds") or [80, 100]),
        "created_at": row["created_at"],
    }
