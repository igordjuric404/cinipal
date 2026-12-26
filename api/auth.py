"""Surface-scoped Bearer API key auth and key management for /api/v1 (M11-02)."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import Request

from control.auth import (
    Principal,
    authenticate_bearer,
    generate_api_key,
    hash_api_key,
    key_prefix,
)
from control.store import VALID_KEY_KINDS, ApiKey, AuthStore

from .errors import ApiError, ErrorCode

logger = logging.getLogger("cinipal.api.auth")

SURFACES: tuple[str, ...] = ("rest", "knowledge", "mcp")
DEFAULT_SCOPES_BY_KIND: dict[str, tuple[str, ...]] = {
    "personal": ("rest", "knowledge"),
    "mcp": ("mcp",),
}
DEFAULT_AGENT_IDENTITY = "cinipal-agent"
_SECRET_RE = re.compile(r"nk_(?:personal|mcp|service_account)_[A-Za-z0-9_-]+")


def redact_api_key_text(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED_API_KEY]", text)


def _surface_allowed_for_key(key_kind: str, scopes: tuple[str, ...] | list[str] | None, surface: str) -> bool:
    if surface not in SURFACES:
        return False
    # Hard product rule (REQ-INT-175): mcp keys work ONLY on mcp, never on rest or knowledge.
    if key_kind == "mcp":
        return surface == "mcp"
    if key_kind == "personal":
        if surface == "mcp":
            return False
        effective = tuple(scopes) if scopes else DEFAULT_SCOPES_BY_KIND["personal"]
        return surface in effective
    return False


class KeyMetadataOverlay:
    """In-memory companion metadata for key name & scopes alongside AuthStore rows."""

    def __init__(self) -> None:
        self._meta: dict[str, dict[str, Any]] = {}

    def set(self, key_id: str, *, name: str, scopes: tuple[str, ...]) -> None:
        self._meta[key_id] = {"name": name, "scopes": list(scopes)}

    def get(self, key_id: str, *, kind: str) -> dict[str, Any]:
        return self._meta.get(
            key_id,
            {"name": "", "scopes": list(DEFAULT_SCOPES_BY_KIND.get(kind, ()))},
        )


def require_key(
    surface: str,
    *,
    auth_store: AuthStore,
    org_id: str,
    overlay: KeyMetadataOverlay | None = None,
    clock: Callable[[], datetime] | None = None,
):
    """FastAPI dependency checking Bearer key validity, revocation, and surface scope on every request."""
    if surface not in SURFACES:
        raise ValueError(f"unknown surface: {surface!r}")

    def _dep(request: Request) -> Principal:
        now = (clock() if clock is not None else datetime.now(timezone.utc)).astimezone(timezone.utc)
        principal = authenticate_bearer(auth_store, org_id, request.headers.get("authorization"), now)
        if principal is None or principal.key_kind is None or principal.key_id is None:
            raise ApiError(ErrorCode.unauthenticated, "Valid Bearer API key is required.")
        meta = overlay.get(principal.key_id, kind=principal.key_kind) if overlay is not None else None
        scopes = meta["scopes"] if meta is not None else None
        if not _surface_allowed_for_key(principal.key_kind, scopes, surface):
            raise ApiError(
                ErrorCode.unauthenticated,
                f"API key of kind '{principal.key_kind}' is not authorized for surface '{surface}'.",
            )
        return principal

    return _dep


def issue_api_key(
    auth_store: AuthStore,
    org_id: str,
    *,
    actor: Principal,
    kind: str,
    name: str = "",
    scopes: list[str] | None = None,
    overlay: KeyMetadataOverlay | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if kind not in VALID_KEY_KINDS:
        raise ApiError(ErrorCode.invalid_argument, f"kind must be one of {VALID_KEY_KINDS}")
    effective_scopes = tuple(scopes) if scopes else DEFAULT_SCOPES_BY_KIND[kind]
    for s in effective_scopes:
        if s not in SURFACES:
            raise ApiError(ErrorCode.invalid_argument, f"unsupported scope: {s!r}")
    if kind == "mcp" and any(s != "mcp" for s in effective_scopes):
        raise ApiError(ErrorCode.invalid_argument, "mcp keys may only have the 'mcp' scope")
    if kind == "personal" and "mcp" in effective_scopes:
        raise ApiError(ErrorCode.invalid_argument, "personal keys may not have the 'mcp' scope")

    plain = generate_api_key(kind)
    prefix = key_prefix(plain)
    digest = hash_api_key(plain)
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    record = auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=org_id,
            kind=kind,
            owner_user_id=actor.user.id,
            prefix=prefix,
            key_hash=digest,
            created_by=actor.user.id,
            created_at=ts,
        )
    )
    if overlay is not None:
        overlay.set(record.id, name=name.strip(), scopes=effective_scopes)

    # Log metadata only — never log the plaintext secret.
    logger.info(
        "api_key_created org_id=%s key_id=%s kind=%s prefix=%s actor=%s",
        org_id,
        record.id,
        kind,
        prefix,
        actor.user.id,
    )
    return {
        "id": record.id,
        "org_id": record.org_id,
        "kind": record.kind,
        "name": name.strip(),
        "scopes": list(effective_scopes),
        "prefix": record.prefix,
        "owner_user_id": record.owner_user_id,
        "created_at": record.created_at.isoformat(),
        "key": plain,  # Shown once on creation only.
    }


def list_api_key_metadata(
    auth_store: AuthStore,
    org_id: str,
    *,
    owner_user_id: str,
    overlay: KeyMetadataOverlay | None = None,
) -> list[dict[str, Any]]:
    rows = auth_store.list_api_keys(org_id, owner_user_id)
    out: list[dict[str, Any]] = []
    for rec in rows:
        meta = overlay.get(rec.id, kind=rec.kind) if overlay is not None else {
            "name": "",
            "scopes": list(DEFAULT_SCOPES_BY_KIND.get(rec.kind, ())),
        }
        out.append(
            {
                "id": rec.id,
                "org_id": rec.org_id,
                "kind": rec.kind,
                "name": meta["name"],
                "scopes": list(meta["scopes"]),
                "prefix": rec.prefix,
                "owner_user_id": rec.owner_user_id,
                "created_at": rec.created_at.isoformat(),
                "last_used_at": rec.last_used_at.isoformat() if rec.last_used_at else None,
                "revoked_at": rec.revoked_at.isoformat() if rec.revoked_at else None,
            }
        )
    return out


def revoke_api_key(
    auth_store: AuthStore,
    org_id: str,
    key_id: str,
    *,
    actor: Principal,
    now: datetime | None = None,
) -> dict[str, Any]:
    if actor.role != "admin":
        raise ApiError(ErrorCode.permission_denied, "Only admins may revoke API keys.")
    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    rec = auth_store.revoke_api_key(org_id, key_id, revoked_by=actor.user.id, now=ts)
    if rec is None:
        raise ApiError(ErrorCode.not_found, f"API key not found: {key_id}")
    logger.info(
        "api_key_revoked org_id=%s key_id=%s actor=%s",
        org_id,
        rec.id,
        actor.user.id,
    )
    return {
        "id": rec.id,
        "org_id": rec.org_id,
        "prefix": rec.prefix,
        "revoked_at": rec.revoked_at.isoformat() if rec.revoked_at else None,
    }
