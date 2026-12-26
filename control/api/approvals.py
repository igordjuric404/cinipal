"""List pending requests and forward authenticated decisions to the connector."""

import json
import os
import urllib.error
import urllib.request
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from app.actions import ActionState
from app.messages import redact_all
from app.store import proposals

from control.policy.approval import evaluate_approval

from .. import activity as activity_mod
from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/approvals")


@router.get("")
def list_pending(request: Request, user: User = Depends(require("actions.approve"))) -> dict:
    org_id = request.app.state.org_id
    store = request.app.state.audit_store
    rows = proposals.list_proposals(
        store, org_id, state=ActionState.NEEDS_APPROVAL, expires_after=request.app.state.sessions.clock(),
    ) if store and user.org_id == org_id else []
    items = [redact_all({key: row[key] for key in ("id", "tool_id", "action", "params", "target", "reason")})
             for row in rows]
    return {"items": items}


@router.get("/activity")
def list_own_activity(
    request: Request,
    status: str | None = None,
    q: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
    user: User = Depends(require("actions.approve")),
) -> dict:
    """Requester and approver Activity view: own requests and requests they could approve (INT-302)."""
    now = request.app.state.sessions.clock()
    try:
        activity_mod.normalize_status_filter(status)
        activity_mod.resolve_action_limit(limit)
        if cursor:
            activity_mod.decode_action_cursor(cursor)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    org_id = request.app.state.org_id
    store = request.app.state.audit_store
    if store is None or user.org_id != org_id:
        return {"items": [], "total": 0, "next_cursor": None}
    try:
        return activity_mod.query_actions(
            store, org_id, status=status, q=q, now=now, limit=limit, cursor=cursor,
            viewer_id=user.id, viewer_email=user.email, viewer_can_approve=True,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc


def _notify_connector(key: str, request_id: str, action: str, payload: dict) -> dict:
    base_url = os.environ.get("CINIPAL_CONNECTOR_URL", "http://connector:8070").rstrip("/")
    request = urllib.request.Request(
        f"{base_url}/internal/approvals/{quote(request_id, safe='')}/{action}",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)
    except (OSError, ValueError) as exc:
        raise ApiError(ErrorCode.unavailable, "Could not reach the approval decision service.") from exc


def _decide(request_id: str, request: Request, user: User, action: str) -> dict:
    app = request.app.state
    if user.org_id != app.org_id:
        raise ApiError(ErrorCode.not_found, "Approval request not found.")
    if action == "approve" and app.audit_store is not None:
        proposal = proposals.get_proposal(app.audit_store, app.org_id, request_id)
        if proposal is not None:
            authority = evaluate_approval(user, proposal, app.tool_registry)
            if not authority.allowed:
                proposals.record_approval_denial(app.audit_store, app.org_id, request_id, authority.reason)
                messages = {
                    "bot": "Only a person can approve an action.",
                    "not_linked": "Your account is not linked to this organization.",
                    "no_run_right": "You need permission to run investigations before you can approve actions.",
                    "missing_action_rights": "You do not hold the permissions this action requires.",
                }
                base = messages.get(authority.reason or "", "You cannot approve this action.")
                detail = f"{base} (reason: {authority.reason})" if authority.reason else base
                raise ApiError(ErrorCode.permission_denied, detail)
    key = app.settings.connector_service_key.strip()
    if not key:
        raise ApiError(ErrorCode.unavailable, "Web approvals require a configured connector service key.")
    result = _notify_connector(key, request_id, action, {
        "user_id": user.id,
        "org_id": user.org_id,
        "source": "api" if request.state.principal.key_kind else "web",
    })
    state = result.get("state")
    if state == {"approve": "approved", "reject": ActionState.REJECTED, "dismiss": ActionState.DISMISSED}[action]:
        return {"state": state}
    error = {
        "not_found": ErrorCode.not_found,
        "decided": ErrorCode.conflict,
        ActionState.EXPIRED: ErrorCode.conflict,
        "refused": ErrorCode.permission_denied,
    }.get(state, ErrorCode.unavailable)
    raise ApiError(error, result.get("message") or "Could not decide the approval request.")


@router.post("/{request_id}/approve")
def approve(request_id: str, request: Request, user: User = Depends(require("actions.approve"))) -> dict:
    return _decide(request_id, request, user, "approve")


@router.post("/{request_id}/reject")
def reject(request_id: str, request: Request, user: User = Depends(require("actions.approve"))) -> dict:
    return _decide(request_id, request, user, "reject")


@router.post("/{request_id}/dismiss")
def dismiss(request_id: str, request: Request, user: User = Depends(require("actions.approve"))) -> dict:
    return _decide(request_id, request, user, "dismiss")
