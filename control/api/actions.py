"""Admin-only Action History, Activity tab, and CSV export routes (M12-01, M12-13).

Covers REQ-WF-094 (Action History), REQ-WEB-020, REQ-WF-093 (Activity tab & CSV),
and REQ-GEN-005 (exportable audit log with approver identity and outcome).
"""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, StrictBool

from api.errors import ApiError, ErrorCode
from app.actions import ActionState, transition
from app.messages import redact_all
from app.store import action_history as store_action_history
from app.store import proposals as store_proposals
from app.store import write_access

from .. import activity as activity_mod
from ..authz import require
from ..store import User

router = APIRouter()
record_router = APIRouter()


class WriteSetting(BaseModel):
    enabled: StrictBool


def _settings_store(request: Request, user: User):
    if user.org_id != request.app.state.org_id:
        raise ApiError(ErrorCode.not_found, "Organization not found.")
    store = request.app.state.audit_store
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The write settings store is not configured.")
    return store


@router.get("/api/v1/actions/write-settings")
def get_write_settings(request: Request, action: str = "", alert_connection_id: str | None = None,
                       user: User = Depends(require("actions.policy"))):
    store = _settings_store(request, user)
    if alert_connection_id is not None and request.app.state.alert_store.get_connection(
        user.org_id, alert_connection_id,
    ) is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    return write_access.get_settings(store, user.org_id, action, alert_connection_id)


@router.put("/api/v1/actions/write-settings/org")
def set_org_write_access(body: WriteSetting, request: Request, user: User = Depends(require("actions.policy"))):
    store = _settings_store(request, user)
    write_access.set_write_access(store, user.org_id, body.enabled, actor_id=user.id)
    return {"write_access": body.enabled}


@router.put("/api/v1/actions/write-settings/alert-connections/{connection_id}")
def set_alert_write_access(connection_id: str, body: WriteSetting, request: Request,
                           user: User = Depends(require("actions.policy"))):
    store = _settings_store(request, user)
    connection = request.app.state.alert_store.get_connection(user.org_id, connection_id)
    if connection is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    try:
        write_access.set_alert_write_enabled(store, user.org_id, connection.id, body.enabled, actor_id=user.id)
    except KeyError:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.") from None
    return {"write_enabled": body.enabled}


@router.put("/api/v1/actions/write-settings/allowlist/{action}")
def set_action_allowed(action: str, body: WriteSetting, request: Request,
                       user: User = Depends(require("actions.policy"))):
    store = _settings_store(request, user)
    try:
        write_access.set_action_allowed(store, user.org_id, action, body.enabled, actor_id=user.id)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return {"allowed": body.enabled}


@router.put("/api/v1/actions/write-settings/guardrails/{action}")
def set_action_blocked(action: str, body: WriteSetting, request: Request,
                       user: User = Depends(require("actions.policy"))):
    store = _settings_store(request, user)
    try:
        write_access.set_action_blocked(store, user.org_id, action, body.enabled, actor_id=user.id)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return {"blocked": body.enabled}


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


@router.get("/api/v1/actions/activity/{proposal_id}/audit")
def get_activity_audit(proposal_id: str, request: Request, user: User = Depends(require("actions.policy"))):
    entry = _get_history(proposal_id, request, user=user)
    return {
        "id": proposal_id,
        "runs_as": entry.get("approver_id") or "Cinipal",
        "policy_snapshot": entry.get("policy_applied") or "Unavailable",
        "redacted_arguments": {},
        "redacted_fields": [],
        "audit_trail": [
            {"timestamp": event["time"], "stage": event["activity_type"],
             "actor": event.get("actor_id") or event.get("actor_type") or "",
             "detail": event.get("outcome") or ""}
            for event in entry["audit_events"]
        ],
    }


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

_RESERVED_ACTION_IDS = frozenset({
    "activity", "activity.csv", "approvals", "history", "matrix", "policies", "write-settings",
})


def _query_admin_actions(
    request: Request,
    user: User,
    *,
    status: str | None,
    requester: str | None,
    q: str | None,
    start: str | None,
    end: str | None,
    limit: int | None,
    cursor: str | None,
) -> dict:
    now = request.app.state.sessions.clock()
    try:
        activity_mod.normalize_status_filter(status)
        activity_mod.resolve_date_range(start, end, now=now)
        activity_mod.resolve_action_limit(limit)
        if cursor:
            activity_mod.decode_action_cursor(cursor)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if user.org_id != org_id or audit_store is None:
        return {"items": [], "total": 0, "next_cursor": None}
    try:
        return activity_mod.query_actions(
            audit_store, org_id, status=status, requester=requester, q=q,
            start=start, end=end, now=now, limit=limit, cursor=cursor,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc


@router.get("/api/v1/actions")
def list_actions(
    request: Request,
    status: str | None = None,
    requester: str | None = None,
    q: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    start: str | None = None,
    end: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
    format: str | None = None,
    user: User = Depends(require("actions.policy")),
):
    """Paged action history for the actions view (M03-14)."""
    range_start = from_ if from_ is not None else start
    range_end = to if to is not None else end
    if (format or "").strip().lower() == "csv":
        page = _query_admin_actions(
            request, user, status=status, requester=requester, q=q,
            start=range_start, end=range_end, limit=activity_mod.MAX_ACTION_PAGE, cursor=None,
        )
        rows = page["items"]
        while page["next_cursor"]:
            page = _query_admin_actions(
                request, user, status=status, requester=requester, q=q,
                start=range_start, end=range_end, limit=activity_mod.MAX_ACTION_PAGE,
                cursor=page["next_cursor"],
            )
            rows.extend(page["items"])
        csv_body = activity_mod.build_activity_csv(rows)
        return Response(
            content=csv_body.encode("utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="actions.csv"'},
        )
    return _query_admin_actions(
        request, user, status=status, requester=requester, q=q,
        start=range_start, end=range_end, limit=limit, cursor=cursor,
    )


@record_router.get("/api/v1/actions/{action_id}")
def get_action_record(
    action_id: str,
    request: Request,
    user: User = Depends(require("actions.policy")),
) -> dict:
    if action_id in _RESERVED_ACTION_IDS:
        raise ApiError(ErrorCode.not_found, "Action not found.")
    org_id = request.app.state.org_id
    audit_store = getattr(request.app.state, "audit_store", None)
    if user.org_id != org_id or audit_store is None:
        raise ApiError(ErrorCode.not_found, "Action not found.")
    entry = store_action_history.get_action_history_entry(audit_store, org_id, action_id)
    if entry is None:
        raise ApiError(ErrorCode.not_found, "Action not found.")
    record = activity_mod.action_record(entry)
    record["what"]["args"] = redact_all(record["what"]["args"])
    return record

