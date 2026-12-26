"""Admin alert filters and Review and apply (M08-02)."""

from dataclasses import asdict
from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from api.errors import ApiError, ErrorCode
from app.policy import check

from ..authz import require
from ..ingest.store import AlertFilter, AlertStore, FilterConflict
from ..store import User

router = APIRouter(prefix="/api/v1/alert-filters", tags=["alert-filters"])
Admin = Annotated[User, Depends(require("connections.manage"))]
Level = Literal["off", "investigate", "handle_pages"]
Mode = Literal["triage", "adaptive", "always_deep"]
NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Position = Annotated[int, Field(ge=-(2**31), le=2**31 - 1)]
ConditionValue = str | list[str]
APPLY_ACTION = "alert_filter_apply"


class Conditions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_rule: NonBlank | None = None
    name: ConditionValue | None = None
    labels: dict[str, ConditionValue] | None = None
    severity: ConditionValue | None = None


class CreateFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    name: NonBlank
    conditions: Conditions
    level: Level = "investigate"
    mode: Mode | None = None
    position: Position = 1000
    slack_channel_pattern: NonBlank = "inc-*"


class EditFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: NonBlank | None = None
    conditions: Conditions | None = None
    level: Level | None = None
    mode: Mode | None = None
    position: Position | None = None
    slack_channel_pattern: NonBlank | None = None


class ApplyFilter(BaseModel):
    revision: AwareDatetime


def _store(request: Request, user: User) -> AlertStore:
    if user.org_id != request.app.state.org_id:
        raise ApiError(ErrorCode.not_found, "Organization not found.")
    return request.app.state.alert_store


def _audit_store(request: Request):
    store = request.app.state.audit_store
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The audit store is not configured.")
    return store


def _get_filter(store: AlertStore, user: User, filter_id: UUID) -> AlertFilter:
    filt = store.get_filter(user.org_id, str(filter_id))
    if filt is None:
        raise ApiError(ErrorCode.not_found, "Alert filter not found.")
    return filt


def _pending_filter(request: Request, user: User, filter_id: UUID) -> AlertFilter:
    filt = _get_filter(_store(request, user), user, filter_id)
    if filt.pending_level is None:
        raise ApiError(ErrorCode.conflict, "This filter has no pending change.")
    return filt


def _change(request: Request, user: User, filter_id: UUID, **kwargs) -> AlertFilter:
    try:
        filt = _store(request, user).change_filter(
            user.org_id, str(filter_id), actor_id=user.id, audit_store=_audit_store(request), **kwargs,
        )
    except FilterConflict as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from exc
    if filt is None:
        raise ApiError(ErrorCode.not_found, "Alert filter not found.")
    return filt


@router.get("")
def list_filters(connection_id: UUID, request: Request, user: Admin) -> dict:
    store = _store(request, user)
    cid = str(connection_id)
    if store.get_connection(user.org_id, cid) is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    rows = store.list_filters(user.org_id, cid)
    now = request.app.state.sessions.clock()
    counts = store.count_filter_matches(user.org_id, cid, since=now - timedelta(hours=24), until=now)
    return {"filters": [{**asdict(row), "match_count_24h": counts.get(row.id, 0)} for row in rows]}


@router.post("", status_code=201)
def create_filter(body: CreateFilter, request: Request, user: Admin) -> dict:
    store = _store(request, user)
    cid = str(body.connection_id)
    if store.get_connection(user.org_id, cid) is None:
        raise ApiError(ErrorCode.not_found, "Alert connection not found.")
    try:
        created = store.create_filter(
            user.org_id, connection_id=cid, name=body.name, conditions=body.conditions.model_dump(exclude_none=True),
            level=body.level, position=body.position, slack_channel_pattern=body.slack_channel_pattern,
            created_by=user.id, audit_store=_audit_store(request), mode=body.mode,
        )
    except FilterConflict as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return asdict(created)


@router.patch("/{filter_id}")
def edit_filter(filter_id: UUID, body: EditFilter, request: Request, user: Admin) -> dict:
    updates = body.model_dump(exclude_none=True)
    if not updates or body.model_fields_set - updates.keys():
        raise ApiError(ErrorCode.invalid_argument, "Provide at least one non-null filter field to update.")
    return asdict(_change(request, user, filter_id, updates=updates))


@router.delete("/{filter_id}", status_code=204)
def delete_filter(filter_id: UUID, request: Request, user: Admin) -> Response:
    _change(request, user, filter_id, delete=True)
    return Response(status_code=204)


@router.get("/{filter_id}/review")
def review_filter(filter_id: UUID, request: Request, user: Admin) -> dict:
    filt = _pending_filter(request, user, filter_id)
    if filt.pending_level == "handle_pages":
        change = "Route pages matching this filter to Cinipal."
        verify = "Confirm that matching pages reach Cinipal and nonmatching pages still reach their existing responders."
    else:
        change = "Restore the previous paging destination for pages matching this filter."
        verify = "Confirm that matching pages reach the restored destination."
    return {
        "filter_id": filt.id,
        "level": filt.level,
        "pending_level": filt.pending_level,
        "revision": filt.updated_at,
        "paging_tool_changes": [],
        "manual_steps": [
            "Find the rule in your paging tool for the conditions shown below.",
            change,
            verify,
        ],
        "conditions": filt.conditions,
        "match": filt.match if filt.conditions is None else None,
    }


@router.post("/{filter_id}/apply")
def apply_filter(filter_id: UUID, body: ApplyFilter, request: Request, user: Admin) -> dict:
    filt = _pending_filter(request, user, filter_id)
    decision = check(
        "run", {"name": APPLY_ACTION, "kind": "write"}, user.org_id,
        actor={"id": user.id, "org_id": user.org_id, "role": user.role}, approved=True,
        policies=request.app.state.policy_store, write_settings_store=_audit_store(request),
        alert_connection_id=filt.connection_id,
    )
    if not decision.allowed:
        raise ApiError(ErrorCode.permission_denied, f"Review and apply was blocked: {decision.reason}.")
    return asdict(_change(request, user, filter_id, apply_revision=body.revision))


class PagingMode(BaseModel):
    mode: Literal["shadow", "live"]


@router.get("/paging-mode")
def get_paging_mode(request: Request, user: Admin):
    from app.store import paging

    connection = paging.get_connection(_audit_store(request), user.org_id)
    if connection is None:
        raise ApiError(ErrorCode.not_found, "Paging connection not found.")
    return {"mode": "live" if connection["live_enabled"] else "shadow"}


@router.put("/paging-mode")
def put_paging_mode(body: PagingMode, request: Request, user: Admin):
    from app.store import paging, write_access

    store = _audit_store(request)
    connection = paging.get_connection(store, user.org_id)
    if connection is None:
        raise ApiError(ErrorCode.not_found, "Paging connection not found.")
    if body.mode == "live":
        gate = write_access.get_settings(store, user.org_id, "pagerduty_resolve")
        if not (connection["last_test_at"] and connection["status"] == "healthy"
                and connection["write_enabled"] and gate.write_access and gate.allowed and not gate.blocked):
            raise ApiError(ErrorCode.permission_denied, "Live paging requires a verified connection and an allowed write policy.")
    paging.set_live_enabled(store, user.org_id, body.mode == "live", actor_id=user.id)
    return {"mode": body.mode}
