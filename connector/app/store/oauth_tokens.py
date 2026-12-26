"""Encrypted per-person GitHub user tokens (M03-15, REQ-WF-091)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from common.crypto import CryptoConfigError
from common.github_identity import (
    PROVIDER_GITHUB,
    PURPOSE_USER_OAUTH_TOKEN,
    token_expires_at,
)

from .db import now_utc, to_iso


class TokenStoreError(RuntimeError):
    """Raised when a user token cannot be stored or read."""


def _crypto(store, crypto=None):
    enc = crypto if crypto is not None else getattr(store, "crypto", None)
    if enc is None:
        raise CryptoConfigError("user oauth tokens require envelope encryption")
    return enc


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        parsed = value
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _norm(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "person_id": str(row["person_id"]),
        "provider": row["provider"],
        "ciphertext": bytes(row["ciphertext"]),
        "key_id": str(row["key_id"]),
        "expires_at": row["expires_at"] if isinstance(row["expires_at"], datetime) else _as_utc(row["expires_at"]),
        "created_at": row["created_at"] if isinstance(row["created_at"], datetime) else _as_utc(row["created_at"]),
    }


def _public(row: dict) -> dict:
    item = _norm(row)
    return {
        "id": item["id"],
        "org_id": item["org_id"],
        "person_id": item["person_id"],
        "provider": item["provider"],
        "key_id": item["key_id"],
        "expires_at": to_iso(item["expires_at"]),
        "created_at": to_iso(item["created_at"]),
        "ciphertext": item["ciphertext"],
    }


def put_token(
    store,
    org_id: str,
    person_id: str,
    token: str,
    *,
    provider: str = PROVIDER_GITHUB,
    clock=None,
    crypto=None,
) -> dict:
    """Store one encrypted token for this person. Replaces any previous row. Never a shared row."""
    person = str(person_id or "").strip()
    secret = str(token or "")
    if not person:
        raise TokenStoreError("person_id is required")
    if not secret:
        raise TokenStoreError("token is required")
    if provider != PROVIDER_GITHUB:
        raise TokenStoreError("only github user tokens are stored")
    now = clock() if callable(clock) else (clock or now_utc())
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    expires = token_expires_at(now)
    record_id = str(uuid.uuid4())
    ciphertext, key_id = _crypto(store, crypto).encrypt_with_key(
        org_id, PURPOSE_USER_OAUTH_TOKEN, record_id, secret.encode("utf-8"),
    )
    row = {
        "id": record_id,
        "org_id": org_id,
        "person_id": person,
        "provider": provider,
        "ciphertext": ciphertext,
        "key_id": key_id,
        "expires_at": expires,
        "created_at": now,
    }
    if store.is_memory:
        with store.db.lock:
            store.db.user_oauth_tokens[(org_id, person, provider)] = row
        return _public(row)
    with store.connection() as conn:
        saved = conn.execute(
            """
            INSERT INTO user_oauth_tokens
                (id, org_id, person_id, provider, ciphertext, key_id, expires_at, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, person_id, provider) DO UPDATE SET
                id = EXCLUDED.id,
                ciphertext = EXCLUDED.ciphertext,
                key_id = EXCLUDED.key_id,
                expires_at = EXCLUDED.expires_at,
                created_at = EXCLUDED.created_at
            RETURNING id, org_id, person_id, provider, ciphertext, key_id, expires_at, created_at
            """,
            (record_id, org_id, person, provider, ciphertext, key_id, expires, now),
        ).fetchone()
    return _public(saved)


def get_token_row(store, org_id: str, person_id: str, *, provider: str = PROVIDER_GITHUB) -> dict | None:
    person = str(person_id or "").strip()
    if not person:
        return None
    if store.is_memory:
        with store.db.lock:
            row = store.db.user_oauth_tokens.get((org_id, person, provider))
            return _norm(row) if row is not None else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, person_id, provider, ciphertext, key_id, expires_at, created_at
            FROM user_oauth_tokens
            WHERE org_id = %s AND person_id = %s AND provider = %s
            """,
            (org_id, person, provider),
        ).fetchone()
    return _norm(row) if row is not None else None


def lookup_token(
    store,
    org_id: str,
    person_id: str,
    *,
    provider: str = PROVIDER_GITHUB,
    clock=None,
    crypto=None,
) -> str | None:
    """Return the person's token if it exists and has not expired. Never a shared credential."""
    row = get_token_row(store, org_id, person_id, provider=provider)
    if row is None:
        return None
    now = clock() if callable(clock) else (clock or now_utc())
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if row["expires_at"] <= now:
        return None
    plaintext = _crypto(store, crypto).decrypt_with_key(
        org_id, PURPOSE_USER_OAUTH_TOKEN, row["id"], row["key_id"], row["ciphertext"],
    )
    return plaintext.decode("utf-8")


def lookup_approver_token(store, org_id: str, *person_ids: str | None, clock=None, crypto=None) -> str | None:
    """Look up the first live token for any of the approver ids. Never a shared row."""
    seen: set[str] = set()
    for person_id in person_ids:
        person = str(person_id or "").strip()
        if not person or person in seen:
            continue
        seen.add(person)
        try:
            token = lookup_token(store, org_id, person, clock=clock, crypto=crypto)
        except Exception:
            token = None
        if token:
            return token
    return None


def delete_expired(store, org_id: str | None = None, *, clock=None) -> int:
    """Delete tokens past expires_at. No refresh is attempted."""
    now = clock() if callable(clock) else (clock or now_utc())
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if store.is_memory:
        with store.db.lock:
            expired = [
                key for key, row in store.db.user_oauth_tokens.items()
                if (org_id is None or key[0] == org_id) and _as_utc(row["expires_at"]) <= now
            ]
            for key in expired:
                del store.db.user_oauth_tokens[key]
            return len(expired)
    with store.connection() as conn:
        if org_id is None:
            result = conn.execute("DELETE FROM user_oauth_tokens WHERE expires_at <= %s", (now,))
        else:
            result = conn.execute(
                "DELETE FROM user_oauth_tokens WHERE org_id = %s AND expires_at <= %s",
                (org_id, now),
            )
        return result.rowcount or 0


def list_token_rows(store, org_id: str) -> list[dict[str, Any]]:
    if store.is_memory:
        with store.db.lock:
            return [_public(row) for key, row in store.db.user_oauth_tokens.items() if key[0] == org_id]
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, person_id, provider, ciphertext, key_id, expires_at, created_at
            FROM user_oauth_tokens
            WHERE org_id = %s
            ORDER BY created_at ASC
            """,
            (org_id,),
        ).fetchall()
    return [_public(row) for row in rows]
