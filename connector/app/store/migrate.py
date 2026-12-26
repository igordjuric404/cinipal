"""Plain SQL migration runner for db/migrations/NNNN_name.sql."""

import os
import re
from pathlib import Path

import psycopg

from .db import database_url_from_env

# The connector and the web service both migrate at start; this lock makes them take turns.
MIGRATION_LOCK_ID = 40110

MIGRATION_RE = re.compile(r"^(\d{4})_([a-zA-Z0-9_-]+)\.sql$")

SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version text PRIMARY KEY,
    name text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now()
);
"""


def default_migrations_dir() -> Path:
    env_dir = os.environ.get("MIGRATIONS_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    docker_dir = Path("/opt/cinipal/migrations")
    if docker_dir.is_dir():
        return docker_dir
    return Path(__file__).resolve().parents[3] / "db" / "migrations"


def list_migration_files(migrations_dir: Path | None = None) -> list[tuple[str, str, Path]]:
    root = migrations_dir or default_migrations_dir()
    if not root.is_dir():
        raise FileNotFoundError(f"migrations directory not found: {root}")
    found: list[tuple[str, str, Path]] = []
    for path in sorted(root.iterdir()):
        if not path.is_file():
            continue
        match = MIGRATION_RE.match(path.name)
        if match:
            found.append((match.group(1), path.name, path))
    return found


def apply_migrations(conn_or_url: str | psycopg.Connection, migrations_dir: Path | None = None) -> list[str]:
    """Apply pending SQL migrations in order and record each in schema_migrations.

    Idempotent: calling again after all migrations are applied returns [].
    """
    files = list_migration_files(migrations_dir)
    if isinstance(conn_or_url, str):
        with psycopg.connect(conn_or_url) as conn:
            return _apply_with_conn(conn, files)
    return _apply_with_conn(conn_or_url, files)


def check_startup_schema(database_url: str) -> list[str]:
    """Apply migrations in development, or verify them under a restricted runtime role."""
    restricted = bool(os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip())
    if not restricted and os.environ.get("CINIPAL_AUTO_MIGRATE", "1") != "0":
        return apply_migrations(database_url)
    with psycopg.connect(database_url) as conn:
        if restricted and conn.execute(
            """SELECT rolsuper OR rolcreatedb OR rolcreaterole OR rolbypassrls OR
                      has_schema_privilege(current_user, 'public', 'CREATE')
               FROM pg_roles WHERE rolname = current_user""",
        ).fetchone()[0]:
            raise RuntimeError("CINIPAL_RUNTIME_DATABASE_URL must use a non-owner application role.")
        rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        if restricted:
            can_write, can_administer = conn.execute(
                "SELECT pg_has_role(current_user, 'cinipal_app', 'SET'), "
                "pg_has_role(current_user, 'audit_retention', 'SET') OR "
                "COALESCE(has_function_privilege(current_user, "
                "to_regprocedure('public.audit_events_prune(timestamptz)'), 'EXECUTE'), false)"
            ).fetchone()
            if not can_write or can_administer:
                raise RuntimeError("Provision the runtime login with the audit writer role only.")
    installed = {row[0] for row in rows}
    missing = [version for version, _, _ in list_migration_files() if version not in installed]
    if missing:
        raise RuntimeError(f"Apply the pending Cinipal migrations before starting this service: {', '.join(missing)}")
    return []


def _apply_with_conn(conn: psycopg.Connection, files: list[tuple[str, str, Path]]) -> list[str]:
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
        conn.execute(SCHEMA_MIGRATIONS_DDL)
        rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
        applied = {row[0] for row in rows}

    newly_applied: list[str] = []
    for version, name, path in files:
        if version in applied:
            continue
        sql = path.read_text(encoding="utf-8")
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK_ID,))
            # Re-check inside transaction in case another worker applied it concurrently.
            exists = conn.execute(
                "SELECT 1 FROM schema_migrations WHERE version = %s",
                (version,),
            ).fetchone()
            if exists:
                continue
            conn.execute(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, name) VALUES (%s, %s)",
                (version, name),
            )
            newly_applied.append(version)
    return newly_applied


if __name__ == "__main__":
    migration_url = os.environ.get("CINIPAL_MIGRATION_DATABASE_URL") or database_url_from_env()
    print(f"Applied {len(apply_migrations(migration_url))} Cinipal migrations.")
