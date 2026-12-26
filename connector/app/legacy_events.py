"""Access gate for the legacy connector event log (M06-09)."""

import hashlib
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import NoReturn

from fastapi import HTTPException, Request

LEGACY_EVENTS_OPEN_ENV = "CINIPAL_LEGACY_EVENTS_OPEN"
_API_KEY_PATTERN = re.compile(r"^nk_personal_[A-Za-z0-9_-]{43}$")


@dataclass(frozen=True)
class LegacyEventsPrincipal:
    """The owner of a live admin API key, read again on every request."""

    user_id: str
    role: str


def _flag_enabled(env: Mapping[str, str], name: str) -> bool:
    return (env.get(name, "0") or "").strip() == "1"


def legacy_events_open(env: Mapping[str, str] | None = None) -> bool:
    """True only in the locked-e2e mode or an explicit local-test mode."""
    source = os.environ if env is None else env
    return _flag_enabled(source, "E2E_TEST_HOOKS") or _flag_enabled(source, LEGACY_EVENTS_OPEN_ENV)


def _bearer_token(request: Request) -> str | None:
    parts = request.headers.get("authorization", "").strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return None
    return parts[1]


def resolve_api_key_principal(store, org_id: str, token: str) -> LegacyEventsPrincipal | None:
    """Resolve a personal API key to its active owner, without caching the role.

    The connector and control plane share the same Postgres schema. This is the
    connector-local equivalent of control/auth.py's Bearer check, kept personal-only
    because MCP keys are not REST credentials.
    """
    if not _API_KEY_PATTERN.fullmatch(token) or getattr(store, "is_memory", True):
        return None
    key_hash = hashlib.sha256(token.encode()).hexdigest()
    now = datetime.now(timezone.utc)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE api_keys k SET last_used_at = %(now)s
            FROM users u
            WHERE k.org_id = %(org_id)s AND k.key_hash = %(key_hash)s AND k.revoked_at IS NULL
              AND k.kind = 'personal'
              AND u.id = k.owner_user_id AND u.org_id = k.org_id AND u.status = 'active'
            RETURNING k.owner_user_id, u.role
            """,
            {"now": now, "org_id": org_id, "key_hash": key_hash},
        ).fetchone()
    if row is None:
        return None
    return LegacyEventsPrincipal(user_id=str(row["owner_user_id"]), role=(row["role"] or "").lower())


def _unauthenticated() -> NoReturn:
    raise HTTPException(
        status_code=401,
        detail="unauthenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_legacy_events_access(
    request: Request,
    store,
    org_id: str,
    *,
    env: Mapping[str, str] | None = None,
) -> None:
    """Allow locked tests through their flag; otherwise require an admin personal API key."""
    if legacy_events_open(env):
        return
    token = _bearer_token(request)
    if token is None or not _API_KEY_PATTERN.fullmatch(token):
        _unauthenticated()
    principal = resolve_api_key_principal(store, org_id, token)
    if principal is None:
        _unauthenticated()
    if principal.role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")
