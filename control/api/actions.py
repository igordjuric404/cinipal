"""Admin-only Action History, Activity tab, and CSV export routes (M12-01, M12-13).

Covers REQ-WF-094 (Action History), REQ-WEB-020, REQ-WF-093 (Activity tab & CSV),
and REQ-GEN-005 (exportable audit log with approver identity and outcome).
"""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from api.errors import ApiError, ErrorCode
from app.actions import ActionState, transition
from app.store import action_history as store_action_history
from app.store import proposals as store_proposals

from .. import activity as activity_mod
from ..authz import require
from ..store import User

router = APIRouter()


@router.post("/api/v1/actions/approvals/{proposal_id}/dismiss")
def dismiss_approval(
    proposal_id: str,
    request: Request,
    user: User = Depends(require("actions.policy")),
) -> dict:
    org_id = request.app.state.org_id
    store = getattr(request.app.state, "audit_store", None)
    row = store_proposals.get_proposal(store, org_id, proposal_id) if store and user.org_id == org_id else None
    if row is None:
        raise ApiError(ErrorCode.not_found, "Approval request not found.")
    clock = request.app.state.sessions.clock
    updated = transition(
        store, row, ActionState.DISMISSED, user.id, "dismissed", clock=clock,
        data={"origin": "web", "actor_surface": "web"},
    )
    if updated is None:
        raise ApiError(ErrorCode.conflict, "This approval request has expired or has already been decided.")
    return {"id": proposal_id, "state": updated["state"]}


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


def _list_activity(
    request: Request,
    status: str | None = None,
    requester: str | None = None,
    requested_by: str | None = None,
    action: str | None = None,
    integration: str | None = None,
    connection: str | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    user: User = Depends(require("actions.policy")),
) -> dict:
    now = request.app.state.sessions.clock()
    effective_requester = requester if requester is not None else requested_by
    effective_integration = integration if integration is not None else connection
    try:
        activity_mod.normalize_status_filter(status)
        activity_mod.resolve_date_range(start, end, days=days, now=now)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if user.org_id != org_id or audit_store is None:
        return {"items": [], "total": 0, "next_cursor": None}

    try:
        items = activity_mod.query_activity(
            audit_store,
            org_id,
            status=status,
            requester=effective_requester,
            action=action,
            integration=effective_integration,
            start=start,
            end=end,
            days=days,
            now=now,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return {"items": items, "total": len(items), "next_cursor": None}


def _export_activity_csv(
    request: Request,
    status: str | None = None,
    requester: str | None = None,
    requested_by: str | None = None,
    action: str | None = None,
    integration: str | None = None,
    connection: str | None = None,
    start: str | None = None,
    end: str | None = None,
    days: int | None = None,
    source: str = Query(default="actions"),
    user: User = Depends(require("actions.policy")),
) -> Response:
    source_norm = (source or "actions").strip().lower()
    if source_norm not in ("actions", "audit"):
        raise ApiError(ErrorCode.invalid_argument, "source must be 'actions' or 'audit'.")

    now = request.app.state.sessions.clock()
    effective_requester = requester if requester is not None else requested_by
    effective_integration = integration if integration is not None else connection
    try:
        activity_mod.normalize_status_filter(status)
        activity_mod.resolve_date_range(start, end, days=days, now=now)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if user.org_id != org_id or audit_store is None:
        rows: list[dict] = []
    else:
        try:
            if source_norm == "audit":
                rows = activity_mod.query_audit_rows(
                    audit_store,
                    org_id,
                    status=status,
                    requester=effective_requester,
                    action=action,
                    integration=effective_integration,
                    start=start,
                    end=end,
                    days=days,
                    now=now,
                )
            else:
                rows = activity_mod.query_activity(
                    audit_store,
                    org_id,
                    status=status,
                    requester=effective_requester,
                    action=action,
                    integration=effective_integration,
                    start=start,
                    end=end,
                    days=days,
                    now=now,
                )
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    if source_norm == "audit":
        csv_body = activity_mod.build_audit_csv(rows)
        filename = "audit-log.csv"
    else:
        csv_body = activity_mod.build_activity_csv(rows)
        filename = "activity.csv"

    return Response(
        content=csv_body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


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


router.add_api_route("/api/v1/actions/activity", _list_activity, methods=["GET"])
router.add_api_route("/api/v1/activity", _list_activity, methods=["GET"])
router.add_api_route("/admin/activity", _list_activity, methods=["GET"])
router.add_api_route("/api/v1/activity.csv", _export_activity_csv, methods=["GET"])
router.add_api_route("/api/v1/actions/activity.csv", _export_activity_csv, methods=["GET"])
router.add_api_route("/admin/activity.csv", _export_activity_csv, methods=["GET"])
