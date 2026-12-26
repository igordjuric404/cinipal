"""Org-scoped channel intake rules and join webhook credentials."""

import hashlib
import hmac
import secrets
import uuid

from .db import now_utc

_TOKEN_FIELDS = ("org_id", "id", "label", "created_at", "revoked_at")
_TOKEN_COLS = ", ".join(_TOKEN_FIELDS)


def _normalize(row: dict) -> dict:
    return {**row, "id": str(row["id"]), "org_id": str(row["org_id"])}


def _list_memory(store, rows: dict, org_id: str) -> list[dict]:
    with store.db.lock:
        result = [dict(row) for row in rows.values() if row["org_id"] == org_id]
    return sorted(result, key=lambda row: (row["created_at"], row["id"]))


def list_intake_rules(store, org_id: str) -> list[dict]:
    if store.is_memory:
        return _list_memory(store, store.db.intake_rules, org_id)
    with store.connection() as conn:
        rows = conn.execute(
            "SELECT * FROM intake_rules WHERE org_id = %s ORDER BY created_at, id",
            (org_id,),
        ).fetchall()
    return [_normalize(row) for row in rows]


def create_intake_rule(
    store, org_id: str, *, pattern: str, channel_type: str, action: str, auto_deploy: bool = False,
) -> dict:
    if channel_type not in ("alert", "change_event", "general") or action not in ("investigate", "none"):
        raise ValueError("Invalid intake channel type or action")
    if store.is_memory:
        row = {
            "org_id": org_id, "id": str(uuid.uuid4()), "pattern": pattern, "channel_type": channel_type,
            "action": action, "auto_deploy": auto_deploy, "created_at": now_utc(),
        }
        with store.db.lock:
            store.db.intake_rules[row["id"]] = row
        return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO intake_rules (org_id, pattern, channel_type, action, auto_deploy)
            VALUES (%s, %s, %s, %s, %s) RETURNING *
            """,
            (org_id, pattern, channel_type, action, auto_deploy),
        ).fetchone()
    return _normalize(row)


def delete_intake_rule(store, org_id: str, rule_id: str) -> bool:
    if store.is_memory:
        with store.db.lock:
            row = store.db.intake_rules.get(rule_id)
            if row is None or row["org_id"] != org_id:
                return False
            del store.db.intake_rules[rule_id]
            return True
    with store.connection() as conn:
        return conn.execute(
            "DELETE FROM intake_rules WHERE org_id = %s AND id = %s",
            (org_id, rule_id),
        ).rowcount == 1


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_join_token(store, org_id: str, *, label: str = "") -> dict:
    """Return the bearer secret with its metadata; only the digest is persisted."""
    token = secrets.token_urlsafe(32)
    token_hash = _token_hash(token)
    if store.is_memory:
        row = {
            "org_id": org_id, "id": str(uuid.uuid4()), "label": label, "created_at": now_utc(),
            "revoked_at": None,
        }
        with store.db.lock:
            store.db.intake_join_tokens[row["id"]] = {**row, "token_hash": token_hash}
    else:
        with store.connection() as conn:
            row = conn.execute(
                f"INSERT INTO intake_join_tokens (org_id, label, token_hash) VALUES (%s, %s, %s) "
                f"RETURNING {_TOKEN_COLS}",
                (org_id, label, token_hash),
            ).fetchone()
    return {**_normalize(row), "token": token}


def list_join_tokens(store, org_id: str) -> list[dict]:
    if store.is_memory:
        rows = _list_memory(store, store.db.intake_join_tokens, org_id)
        return [{key: row[key] for key in _TOKEN_FIELDS} for row in rows]
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_TOKEN_COLS} FROM intake_join_tokens WHERE org_id = %s ORDER BY created_at, id",
            (org_id,),
        ).fetchall()
    return [_normalize(row) for row in rows]


def revoke_join_token(store, org_id: str, token_id: str) -> bool:
    if store.is_memory:
        with store.db.lock:
            row = store.db.intake_join_tokens.get(token_id)
            if row is None or row["org_id"] != org_id or row["revoked_at"] is not None:
                return False
            row["revoked_at"] = now_utc()
            return True
    with store.connection() as conn:
        return conn.execute(
            "UPDATE intake_join_tokens SET revoked_at = now() "
            "WHERE org_id = %s AND id = %s AND revoked_at IS NULL",
            (org_id, token_id),
        ).rowcount == 1


def verify_join_token(store, org_id: str, token: str) -> bool:
    if not token:
        return False
    digest = _token_hash(token)
    if store.is_memory:
        with store.db.lock:
            return any(
                hmac.compare_digest(row["token_hash"], digest)
                for row in store.db.intake_join_tokens.values()
                if row["org_id"] == org_id and row["revoked_at"] is None
            )
    with store.connection() as conn:
        row = conn.execute(
            "SELECT token_hash FROM intake_join_tokens "
            "WHERE org_id = %s AND token_hash = %s AND revoked_at IS NULL",
            (org_id, digest),
        ).fetchone()
    return row is not None and hmac.compare_digest(row["token_hash"], digest)
