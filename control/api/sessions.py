"""V1 Sessions list endpoint under /api/v1/sessions (M04-04, REQ-API-011).

Returns only V1 API sessions (`api_version = 'v1'`), scoped by caller role and key kind:
- Admin users / admin keys: all V1 sessions in the org.
- Member users / member personal keys: V1 sessions created or first viewed by the user.
- Service-account keys: V1 sessions created by that account.
- Any unknown or disallowed key kind or role: 403 (never falls back to all sessions).
"""

import base64
import json
from datetime import datetime

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode

from ..auth import Principal
from ..authz import require
from ..store import ApiSession, User

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 100
ALLOWED_SESSION_KEY_KINDS = frozenset({None, "personal", "admin", "service_account"})

router = APIRouter(prefix="/api/v1/sessions")


def encode_cursor(ts: datetime, item_id: str) -> str:
    raw = json.dumps({"t": ts.isoformat(), "id": item_id}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("t"), str) or not isinstance(payload.get("id"), str):
            raise ValueError("malformed cursor")
        return datetime.fromisoformat(payload["t"]), payload["id"]
    except Exception as exc:
        raise ApiError(ErrorCode.invalid_argument, "Invalid pagination cursor.") from exc


def resolve_session_scope(role: str | None, key_kind: str | None) -> str:
    """Return the session visibility scope ('all', 'created_or_viewed', 'created_only') or raise 403."""
    if key_kind not in ALLOWED_SESSION_KEY_KINDS:
        raise ApiError(ErrorCode.permission_denied, "This key type cannot access sessions.")
    if role == "admin":
        if key_kind in (None, "personal", "admin"):
            return "all"
        if key_kind == "service_account":
            return "created_only"
    if role == "member":
        if key_kind in (None, "personal"):
            return "created_or_viewed"
        if key_kind == "service_account":
            return "created_only"
    raise ApiError(ErrorCode.permission_denied, "You do not have permission to list sessions.")


def _serialize_session(row: ApiSession) -> dict:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "investigation_id": row.investigation_id,
        "api_version": row.api_version,
        "status": row.status,
        "created_by_user_id": row.created_by_user_id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("")
def list_sessions(
    request: Request,
    cursor: str | None = None,
    limit: int = DEFAULT_PAGE_LIMIT,
    user: User = Depends(require("sessions.read")),
):
    if limit < 1 or limit > MAX_PAGE_LIMIT:
        raise ApiError(ErrorCode.invalid_argument, f"limit must be between 1 and {MAX_PAGE_LIMIT}.")
    decoded_cursor = decode_cursor(cursor) if cursor is not None else None

    principal: Principal | None = getattr(request.state, "principal", None)
    role = principal.role if principal is not None else user.role
    key_kind = principal.key_kind if principal is not None else None
    scope = resolve_session_scope(role, key_kind)

    org_id = request.app.state.org_id
    if user.org_id != org_id:
        return {"items": [], "next_cursor": None}

    rows, next_pair = request.app.state.store.list_api_sessions(
        org_id,
        api_version="v1",
        scope=scope,
        user_id=user.id,
        limit=limit,
        cursor=decoded_cursor,
    )
    next_cursor = encode_cursor(*next_pair) if next_pair is not None else None
    return {
        "items": [_serialize_session(row) for row in rows],
        "next_cursor": next_cursor,
    }
