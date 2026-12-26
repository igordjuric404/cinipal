"""Per-worker agent identities, isolated connection allowlists, and read-only default (M17-03).

Covers:
- REQ-DEP-201: Every Worker turn runs with isolated credentials and role-based access
  controls; tool calls outside the identity's `connection_ids` allowlist are refused.
- REQ-DEP-217: Each turn gets its own `agent_identities` row and distinct short-lived token,
  defaulting to `role='read_only'`; write grants require both admin role and M03 policy.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from tools.tokens import (
    DEFAULT_TOKEN_TTL_S,
    TokenError,
    mint_turn_token,
    verify_turn_token,
)

VALID_IDENTITY_ROLES: frozenset[str] = frozenset({"read_only", "write"})
VALID_HUMAN_ROLES: frozenset[str] = frozenset({"admin", "member", "read_only"})


class IdentityError(PermissionError):
    """Raised when an agent identity grant, token, or allowlist check fails."""


@dataclass
class AgentIdentity:
    id: str
    org_id: str
    worker_id: str
    turn_kind: str
    role: str
    connection_ids: tuple[str, ...]
    created_at: datetime
    revoked_at: datetime | None = None


class AgentIdentityStore:
    """In-memory / DB-backed store for per-turn agent identities and token verification."""

    def __init__(self, *, secret: str | bytes | None = None) -> None:
        self._secret = secret
        self._identities: dict[str, AgentIdentity] = {}

    def create_identity(
        self,
        *,
        org_id: str,
        worker_id: str,
        turn_kind: str,
        connection_ids: Iterable[str] = (),
        role: str = "read_only",
        starter_role: str = "member",
        write_policy_granted: bool = False,
        ttl_s: int = DEFAULT_TOKEN_TTL_S,
        now: float | None = None,
    ) -> tuple[AgentIdentity, str]:
        clean_org = str(org_id or "").strip()
        clean_worker = str(worker_id or "").strip()
        clean_turn = str(turn_kind or "").strip()
        if not clean_org:
            raise IdentityError("org_id is required for every agent identity (REQ-DEP-217)")
        if not clean_worker or not clean_turn:
            raise IdentityError("worker_id and turn_kind are required")

        norm_role = str(role or "read_only").strip().lower()
        if norm_role not in VALID_IDENTITY_ROLES:
            raise IdentityError(f"invalid identity role {role!r}; expected {sorted(VALID_IDENTITY_ROLES)}")

        norm_starter = str(starter_role or "member").strip().lower()
        if norm_starter not in VALID_HUMAN_ROLES:
            raise IdentityError(f"invalid starter role {starter_role!r}")

        if norm_role == "write":
            if not write_policy_granted:
                raise IdentityError(
                    "write identity role refused: requires an explicit M03 policy grant (REQ-DEP-217)"
                )
            if norm_starter != "admin":
                raise IdentityError(
                    f"write identity role refused: starter role {norm_starter!r} is not admin (REQ-DEP-201)"
                )

        ts = time.time() if now is None else float(now)
        identity = AgentIdentity(
            id=f"aid-{uuid.uuid4().hex[:12]}",
            org_id=clean_org,
            worker_id=clean_worker,
            turn_kind=clean_turn,
            role=norm_role,
            connection_ids=tuple(sorted({str(c).strip() for c in connection_ids if str(c).strip()})),
            created_at=datetime.fromtimestamp(ts, tz=timezone.utc),
        )
        self._identities[identity.id] = identity

        token = mint_turn_token(
            clean_org,
            identity.id,
            secret=self._secret,
            ttl_s=ttl_s,
            turn=clean_turn,
            now=ts,
        )
        return identity, token

    def get(self, identity_id: str) -> AgentIdentity | None:
        return self._identities.get(identity_id)

    def revoke(self, identity_id: str, *, now: float | None = None) -> None:
        ident = self._identities.get(identity_id)
        if ident is not None and ident.revoked_at is None:
            ts = time.time() if now is None else float(now)
            ident.revoked_at = datetime.fromtimestamp(ts, tz=timezone.utc)

    def revoke_worker(self, worker_id: str, *, now: float | None = None) -> int:
        ts = time.time() if now is None else float(now)
        revoked_ts = datetime.fromtimestamp(ts, tz=timezone.utc)
        count = 0
        for ident in self._identities.values():
            if ident.worker_id == worker_id and ident.revoked_at is None:
                ident.revoked_at = revoked_ts
                count += 1
        return count

    def authorize_tool_call(
        self,
        token: str,
        *,
        connection_id: str,
        is_write: bool = False,
        now: float | None = None,
    ) -> AgentIdentity:
        """Verify token, revocation, connection allowlist, and role before M03 policy runs."""
        try:
            claims = verify_turn_token(token, secret=self._secret, now=now)
        except TokenError as exc:
            raise IdentityError(f"invalid or expired worker token: {exc}") from None

        ident = self._identities.get(claims.investigation_id)
        if ident is None or ident.org_id != claims.org_id:
            raise IdentityError("unknown agent identity for token")
        if ident.revoked_at is not None:
            raise IdentityError(f"agent identity {ident.id!r} has been revoked")

        target_conn = str(connection_id or "").strip()
        if not target_conn or target_conn not in ident.connection_ids:
            raise IdentityError(
                f"connection {target_conn!r} is not in identity {ident.id!r} allowlist (REQ-DEP-201)"
            )
        if is_write and ident.role != "write":
            raise IdentityError(
                f"identity {ident.id!r} has role 'read_only' and cannot run write calls (REQ-DEP-217)"
            )
        return ident
