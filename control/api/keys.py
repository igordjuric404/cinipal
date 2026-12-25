"""API key management endpoints under /api/v1/keys (M04-03).

Plain keys are returned once on creation and never stored or logged.
"""

import logging
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode

from ..auth import generate_api_key, hash_api_key, key_prefix
from ..authz import require
from ..store import VALID_KEY_KINDS, ApiKey, User

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/api/v1/keys")


class CreateKeyRequest(BaseModel):
    kind: str = "personal"


def _serialize_key(row: ApiKey) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "prefix": row.prefix,
        "created_at": row.created_at.isoformat(),
        "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "revoked_by": row.revoked_by,
    }


@router.get("")
def list_keys(request: Request, user: User = Depends(require("keys.manage_own"))):
    rows = request.app.state.store.list_api_keys(user.org_id, user.id)
    return {"items": [_serialize_key(row) for row in rows], "next_cursor": None}


@router.post("", status_code=201)
def create_key(request: Request, body: CreateKeyRequest, user: User = Depends(require("keys.manage_own"))):
    if body.kind not in VALID_KEY_KINDS:
        raise ApiError(ErrorCode.invalid_argument, "Unknown key kind.")
    plain = generate_api_key(body.kind)
    now = request.app.state.sessions.clock()
    row = ApiKey(
        id=str(uuid.uuid4()),
        org_id=user.org_id,
        kind=body.kind,
        owner_user_id=user.id,
        prefix=key_prefix(plain),
        key_hash=hash_api_key(plain),
        created_by=user.id,
        created_at=now,
    )
    stored = request.app.state.store.add_api_key(row)
    log.info("api key created: id=%s kind=%s prefix=%s user=%s", stored.id, stored.kind, stored.prefix, user.id)
    return {**_serialize_key(stored), "plain_key": plain}


@router.post("/{key_id}/revoke")
def revoke_key(key_id: str, request: Request, user: User = Depends(require("keys.manage_own"))):
    store = request.app.state.store
    existing = store.get_api_key(user.org_id, key_id)
    if existing is None or existing.owner_user_id != user.id:
        raise ApiError(ErrorCode.not_found, "This key does not exist.")
    now = request.app.state.sessions.clock()
    revoked = store.revoke_api_key(user.org_id, key_id, user.id, now)
    if revoked is None:
        raise ApiError(ErrorCode.not_found, "This key does not exist.")
    log.info("api key revoked: id=%s kind=%s prefix=%s by=%s", revoked.id, revoked.kind, revoked.prefix, user.id)
    return _serialize_key(revoked)
