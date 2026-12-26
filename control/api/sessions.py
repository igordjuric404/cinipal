"""V1 Sessions list endpoint under /api/v1/sessions (M04-04, REQ-API-011).

Returns only V1 API sessions (`api_version = 'v1'`), scoped by caller role and key kind:
- Admin users / admin keys: all V1 sessions in the org.
- Member users / member personal keys: V1 sessions created or first viewed by the user.
- Service-account keys: V1 sessions created by that account.
- Any unknown or disallowed key kind or role: 403 (never falls back to all sessions).
"""

import base64
import hashlib
import json
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from app.messages import redact
from app.store import ledger, revisions, sessions

from ..auth import Principal
from ..authz import require
from ..store import ApiSession, User

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 100
ALLOWED_SESSION_KEY_KINDS = frozenset({None, "personal", "admin", "service_account"})

router = APIRouter(prefix="/api/v1/sessions")


class StartSession(BaseModel):
    input: str = Field(min_length=1, max_length=10_000)
    idempotency_key: str = Field(min_length=1, max_length=128)
    title: str | None = Field(default=None, max_length=256)
    time: dict | None = None
    thinking_mode: Literal["default", "lightning", "auto", "deep", "fast"] = "default"
    follow_up_session_id: UUID | None = None


def queue_session_followup(store, user, session_id, question, *, request_key, time_window=None, key_id=None):
    from app import caps, spend

    if caps.get_org_cap_settings(store, user.org_id).block_manual_work:
        raise ApiError(ErrorCode.permission_denied, "Manual work is disabled for this organization.")
    if spend.org_limit_reached(store, user.org_id):
        raise ApiError(ErrorCode.resource_exhausted, "The organization spending limit has been reached.")
    if not question.strip() or len(question) > 10_000:
        raise ApiError(ErrorCode.invalid_argument, "A follow-up question of at most 10,000 characters is required.")
    with store.transaction() as conn:
        row = conn.execute(
            "SELECT investigation_id, api_time_window, api_creator_key_id FROM sessions WHERE org_id = %s AND id = %s",
            (user.org_id, session_id),
        ).fetchone()
        if row is None:
            raise ApiError(ErrorCode.not_found, "Session not found.")
        inv_id = str(row["investigation_id"])
        inv = conn.execute(
            "SELECT owner_id, status FROM investigations WHERE org_id = %s AND id = %s FOR UPDATE",
            (user.org_id, inv_id),
        ).fetchone()
        if inv is None or str(inv["owner_id"]) != user.id:
            raise ApiError(ErrorCode.permission_denied, "Only the investigation owner may continue this session.")
        if row["api_creator_key_id"] and str(row["api_creator_key_id"]) != key_id:
            raise ApiError(ErrorCode.permission_denied, "Continue this session with the personal key that started it.")
        if time_window is not None and time_window != row["api_time_window"]:
            raise ApiError(ErrorCode.conflict, "start a new investigation to change the analysis window")
        session = sessions.get_latest_session(store, user.org_id, inv_id)
        if inv["status"] in ("stopping", "paused_spend") or not session or session["status"] in sessions.ACTIVE_STATUSES:
            raise ApiError(ErrorCode.conflict, "The session is busy.")
        if not session["agent_session_id"]:
            raise ApiError(ErrorCode.conflict, "The session is no longer resumable.")
        followup = revisions.enqueue_followup(store, user.org_id, inv_id, question=redact(question.strip()),
                                              asked_by=user.id, request_key=request_key)
        try:
            reserved = revisions.reserve_followup_session(store, user.org_id, followup["id"])
        except sessions.SessionCapacityError as exc:
            raise ApiError(ErrorCode.resource_exhausted, str(exc), retry_after=exc.retry_after) from exc
        if reserved is None:
            raise ApiError(ErrorCode.conflict, "The session could not be reserved.")
    return inv_id, followup["id"]


@router.post("", status_code=201)
def create_session(body: StartSession, request: Request, response: Response,
                   user: User = Depends(require("investigations.run"))):
    from .investigations import queue_investigation

    principal: Principal = request.state.principal
    resolve_session_scope(principal.role, principal.key_kind)
    store = request.app.state.audit_store
    if store is None or store.is_memory:
        raise ApiError(ErrorCode.unavailable, "The session queue is unavailable.")
    caller = principal.key_id or "web"
    data = body.model_dump(mode="json")
    data["input"] = redact(body.input.strip())
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    with store.transaction() as conn:
        request_id = (user.org_id, user.id, caller, body.idempotency_key)
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                     (json.dumps(request_id),))
        prior = conn.execute(
            "SELECT session_id, fingerprint FROM api_session_requests"
            " WHERE org_id = %s AND user_id = %s AND caller = %s AND request_key = %s", request_id,
        ).fetchone()
        if prior is not None:
            if prior["fingerprint"] != fingerprint:
                raise ApiError(ErrorCode.conflict, "The idempotency key belongs to a different request.")
            session_id = prior["session_id"]
            response.status_code = 200
        elif body.follow_up_session_id is not None:
            session_id = body.follow_up_session_id
            queue_session_followup(store, user, session_id, body.input, request_key=str(uuid4()),
                                   time_window=body.time, key_id=principal.key_id)
        else:
            depth = {"lightning": "triage", "fast": "triage", "auto": "adaptive"}.get(body.thinking_mode, "always_deep")
            _, _, session = queue_investigation(request, user, question=body.input, depth=depth,
                                                origin="api", title=body.title, reserve_session=True)
            session_id = session["id"]
            conn.execute(
                "UPDATE sessions SET api_time_window = %s, api_thinking_mode = %s, api_creator_key_id = %s"
                " WHERE org_id = %s AND id = %s",
                (Jsonb(body.time), body.thinking_mode, principal.key_id, user.org_id, session_id),
            )
        if prior is None:
            conn.execute(
                "INSERT INTO api_session_requests (org_id, user_id, caller, request_key, fingerprint, session_id)"
                " VALUES (%s, %s, %s, %s, %s, %s)", (*request_id, fingerprint, session_id),
            )
    return _session_detail(store, user, session_id, include_messages=False)


def _session_detail(store, user, session_id, *, include_messages=True):
    if store is None or store.is_memory:
        raise ApiError(ErrorCode.not_found, "Session not found.")
    with store.connection() as conn:
        row = conn.execute(
            """SELECT s.id, s.org_id, s.investigation_id, s.api_version, s.status, s.created_by_user_id,
                      s.created_at, s.updated_at, s.api_time_window, s.api_thinking_mode
                 FROM sessions s JOIN investigations i ON i.org_id = s.org_id AND i.id = s.investigation_id
                WHERE s.org_id = %s AND s.id = %s AND s.api_version = 'v1'
                  AND (%s OR s.created_by_user_id = %s OR i.owner_id = %s OR EXISTS (
                       SELECT 1 FROM session_views v WHERE v.org_id = s.org_id AND v.session_id = s.id AND v.user_id = %s))""",
            (user.org_id, session_id, user.role == "admin", user.id, user.id, user.id),
        ).fetchone()
    if row is None:
        raise ApiError(ErrorCode.not_found, "Session not found.")
    row["time"] = row.pop("api_time_window")
    row["thinking_mode"] = row.pop("api_thinking_mode")
    if include_messages:
        inv_id = str(row["investigation_id"])
        messages = [
            {"role": "user", "text": entry["payload"]["excerpt"]}
            for entry in ledger.list_ledger_entries(store, user.org_id, inv_id, kind="message", limit=5)
            if entry["payload"].get("role") == "user" and entry["payload"].get("excerpt")
        ]
        report = revisions.latest_revision(store, user.org_id, inv_id)
        summary = ((report or {}).get("content", {}).get("root_cause") or {}).get("summary")
        if summary:
            messages.append({"role": "assistant", "text": summary})
        row["messages"] = messages + [
            message for item in revisions.list_followups(store, user.org_id, str(row["investigation_id"]), limit=50)
            for message in ({"role": "user", "text": item["question"]},
                            {"role": "assistant", "text": item["answer"]}) if message["text"]
        ]
    return row


@router.get("/{session_id:uuid}")
def get_session(session_id: UUID, request: Request, user: User = Depends(require("sessions.read"))):
    principal = getattr(request.state, "principal", None)
    resolve_session_scope(user.role, principal.key_kind if principal else None)
    return _session_detail(request.app.state.audit_store, user, session_id)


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
