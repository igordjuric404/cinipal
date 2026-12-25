"""Admin-only Action History read routes (M12-01, REQ-WF-094).

Returns each proposal_id with its derived status and linked audit events.
Mounted under `/api/v1/actions/history` and `/admin/actions/history`.
"""

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from app.store import action_history as store_action_history

from ..authz import require
from ..store import User

router = APIRouter()


def _list_history(
    request: Request,
    proposal_id: str | None = None,
    user: User = Depends(require("actions.policy")),
) -> dict:
    org_id = request.app.state.org_id
    if user.org_id != org_id:
        return {"items": [], "total": 0}
    audit_store = getattr(request.app.state, "audit_store", None)
    if audit_store is None:
        return {"items": [], "total": 0}
    items = store_action_history.list_action_history_grouped(
        audit_store, org_id, proposal_id=proposal_id
    )
    return {"items": items, "total": len(items)}


def _get_history(
    proposal_id: str,
    request: Request,
    user: User = Depends(require("actions.policy")),
) -> dict:
    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if user.org_id != org_id or audit_store is None:
        raise ApiError(ErrorCode.not_found, f"Action history for proposal {proposal_id!r} not found.")
    entry = store_action_history.get_action_history_entry(audit_store, org_id, proposal_id)
    if entry is None:
        raise ApiError(ErrorCode.not_found, f"Action history for proposal {proposal_id!r} not found.")
    return entry


@router.get("/api/v1/actions/history")
def list_actions_history(
    request: Request,
    proposal_id: str | None = None,
    user: User = Depends(require("actions.policy")),
) -> dict:
    return _list_history(request, proposal_id=proposal_id, user=user)


@router.get("/admin/actions/history")
def list_admin_actions_history(
    request: Request,
    proposal_id: str | None = None,
    user: User = Depends(require("actions.policy")),
) -> dict:
    return _list_history(request, proposal_id=proposal_id, user=user)


@router.get("/api/v1/actions/history/{proposal_id}")
def get_action_history(
    proposal_id: str,
    request: Request,
    user: User = Depends(require("actions.policy")),
) -> dict:
    return _get_history(proposal_id, request, user=user)


@router.get("/admin/actions/history/{proposal_id}")
def get_admin_action_history(
    proposal_id: str,
    request: Request,
    user: User = Depends(require("actions.policy")),
) -> dict:
    return _get_history(proposal_id, request, user=user)
