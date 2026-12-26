"""Web investigation follow-up and stop routes (M07-09)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from app import spend
from app.store import decisions, investigations, trail

from .sessions import decode_cursor, encode_cursor

from ..auth import User
from ..authz import require

router = APIRouter(prefix="/api/v1/investigations")


class FollowUpBody(BaseModel):
    question: str = ""
    asked_by: str = ""


class StopBody(BaseModel):
    actor_id: str | None = None


def _connector_post(path: str, payload: dict) -> dict:
    base_url = os.environ.get("CINIPAL_CONNECTOR_URL", "http://connector:8070").rstrip("/")
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if exc.code == 404:
            raise ApiError(ErrorCode.not_found, "Investigation not found.") from exc
        if exc.code == 429:
            raise ApiError(ErrorCode.resource_exhausted, "Organization session limit reached.",
                           retry_after=int(exc.headers.get("Retry-After", "30"))) from exc
        if exc.code == 400:
            raise ApiError(ErrorCode.invalid_argument, detail or "invalid follow-up") from exc
        if exc.code == 403:
            raise ApiError(ErrorCode.permission_denied, "Not allowed to stop or follow up this investigation.") from exc
        raise ApiError(ErrorCode.unavailable, "Could not reach the investigation service.") from exc
    except (OSError, ValueError) as exc:
        raise ApiError(ErrorCode.unavailable, "Could not reach the investigation service.") from exc


@router.post("/{investigation_id}/followups", status_code=201)
def post_followup(
    investigation_id: str,
    body: FollowUpBody,
    user: User = Depends(require("investigations.run")),
):
    asked_by = (body.asked_by or user.email or user.id).strip()
    question = (body.question or "").strip()
    if not question:
        raise ApiError(ErrorCode.invalid_argument, "question is required")
    return _connector_post(
        f"/api/v1/investigations/{quote(investigation_id, safe='')}/followups",
        {"question": question, "asked_by": asked_by, "actor_role": user.role},
    )


@router.post("/{investigation_id}/stop")
def post_stop(
    investigation_id: str,
    body: StopBody = StopBody(),
    user: User = Depends(require("investigations.run")),
):
    actor_id = (body.actor_id or user.id).strip()
    return _connector_post(
        f"/api/v1/investigations/{quote(investigation_id, safe='')}/stop",
        {"actor_id": actor_id, "actor_role": user.role},
    )

def _utc_date(value):
    return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


@router.get("")
def list_investigations(
    request: Request,
    since: datetime | None = Query(None, alias="from"),
    until: datetime | None = Query(None, alias="to"),
    label: list[str] = Query(default=[]),
    cursor: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    decision: str | None = None,
    scope: str = "mine",
    user: User = Depends(require("investigations.read_own")),
):
    since, until = _utc_date(since), _utc_date(until)
    if since and until and since > until:
        raise ApiError(ErrorCode.invalid_argument, "from must precede to.")
    if scope not in ("mine", "all") or (decision is not None and decision not in decisions.DECISIONS):
        raise ApiError(ErrorCode.invalid_argument, "Invalid scope or decision.")
    if scope == "all" and user.role != "admin":
        raise ApiError(ErrorCode.permission_denied, "Only admins may list all investigations.")
    labels = {}
    for item in label:
        key, separator, value = item.partition("=")
        if not separator or not key or (key in labels and labels[key] != value):
            raise ApiError(ErrorCode.invalid_argument, "Each label must be a key=value pair.")
        labels[key] = value
    after = None
    if cursor:
        stamp, row_id = decode_cursor(cursor)
        try:
            after = (_utc_date(stamp), str(UUID(row_id)))
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, "Invalid pagination cursor.") from exc
    rows = investigations.page_investigations(
        request.app.state.store.db, user.org_id, owner_id=user.id if scope == "mine" else None,
        since=since, until=until, labels=labels, cursor=after, limit=limit, decision=decision,
    )
    page = rows[:limit]
    for row in page:
        status = {"open": "running", "closed": "completed", "stopped": "cancelled"}.get(row["status"], row["status"])
        row.update(title=row["name"], source="alert" if row["trigger_source"] == "alert" else row["origin"],
                   status=status, service=row["labels"].get("service"), alert_labels=row["labels"],
                   alert_id=row["alert_record_id"], started_by=None)
    next_cursor = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if len(rows) > limit else None
    return {"items": page, "next_cursor": next_cursor}


@router.get("/{investigation_id}/trail")
def investigation_trail(
    investigation_id: UUID, request: Request, user: User = Depends(require("investigations.read_own")),
):
    store = request.app.state.store.db
    inv_id = str(investigation_id)
    row = investigations.get_investigation(store, user.org_id, inv_id)
    if row is None or (user.role != "admin" and row["owner_id"] != user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    return {
        **trail.get_investigation_trail(store, user.org_id, row["slack_channel_id"], investigation_id=inv_id),
        "conclusion": decisions.get_conclusion(store, user.org_id, inv_id),
        "decisions": decisions.list_page_decisions(store, user.org_id, inv_id),
    }


class CriteriaBody(BaseModel):
    text: str


@router.get("/escalation-criteria")
def list_escalation_criteria(request: Request, user: User = Depends(require("actions.policy"))):
    return {"items": decisions.list_criteria(request.app.state.store.db, user.org_id)}


@router.post("/escalation-criteria", status_code=201)
def create_escalation_criteria(
    request: Request, body: CriteriaBody, user: User = Depends(require("actions.policy")),
):
    try:
        return decisions.save_criteria(request.app.state.store.db, user.org_id, user.id, text=body.text)
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc


@router.post("/escalation-criteria/{revision_id}/restore", status_code=201)
def restore_escalation_criteria(
    request: Request, revision_id: UUID, user: User = Depends(require("actions.policy")),
):
    try:
        return decisions.save_criteria(request.app.state.store.db, user.org_id, user.id, restore_id=str(revision_id))
    except KeyError as exc:
        raise ApiError(ErrorCode.not_found, "Criteria revision not found.") from exc


class SpendDecision(BaseModel):
    approve: bool


@router.post("/{investigation_id}/spend-review")
def review_spend(
    request: Request, investigation_id: UUID, body: SpendDecision, user: User = Depends(require("limits.manage")),
):
    if not spend.decide_review(
        request.app.state.store.db, user.org_id, str(investigation_id), approve=body.approve, actor_id=user.id,
    ):
        raise ApiError(ErrorCode.not_found, "Pending spend review not found.")
    return {"state": "approved" if body.approve else "rejected"}
