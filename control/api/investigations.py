"""Web investigation follow-up and stop routes (M07-09)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from app import caps, spend
from app.alert_privacy import PUBLIC_LABELS, public_alert_labels
from app.messages import redact
from app.store import alerts, decisions, feedback, hypotheses, investigation_start, investigations, ledger
from app.store import revisions, sessions, trail

from .sessions import decode_cursor, encode_cursor

from ..auth import User
from ..authz import require

router = APIRouter(prefix="/api/v1/investigations")


class FollowUpBody(BaseModel):
    question: str = Field(default="", max_length=10_000)
    request_key: UUID | None = None


class InvestigationStart(BaseModel):
    question: str = Field(default="", max_length=10_000)
    alert_id: UUID | None = None
    depth: Literal["triage", "adaptive", "always_deep"] = "always_deep"
    source: str | None = Field(default=None, max_length=10_000)
    alertId: UUID | None = None


def _summary(row, *, status=None, alert=None, owner=None):
    labels = (alert or {}).get("labels") or row.get("labels") or {}
    source = {"web": "manual", "mcp": "api"}.get(row["origin"], row["origin"])
    if row["trigger_source"] == "alert":
        source = "alert"
    elif row["trigger_class"] == "worker":
        source = "worker"
    return {
        "id": row["id"],
        "title": row["name"] or "Investigation",
        "service": labels.get("service"),
        "status": status or {
            "open": "queued" if row.get("dispatch_pending") else "running",
            "paused_spend": "paused_spend", "closed": "completed", "stopped": "cancelled",
        }.get(row["status"], row["status"]),
        "source": source,
        "started_by": {"id": owner.id, "email": owner.email} if owner else None,
        "alert_id": row.get("manual_alert_id") or row["alert_record_id"] or (alert or {}).get("id"),
        "created_at": row["created_at"],
        "closed_at": row["closed_at"],
        "decision": row.get("decision") or "none",
    }


@router.post("", status_code=202)
def start_investigation(body: InvestigationStart, request: Request, user: User = Depends(require("investigations.run"))):
    principal = getattr(request.state, "principal", None)
    public = principal is not None and principal.key_kind == "personal"
    if public:
        if bool(body.source and body.source.strip()) == bool(body.alertId) or body.question or body.alert_id:
            raise ApiError(ErrorCode.invalid_argument, "Provide exactly one of source and alertId.")
    elif body.source is not None or body.alertId is not None:
        raise ApiError(ErrorCode.unauthenticated, "This operation requires a personal API key.")
    row, alert, _ = queue_investigation(
        request, user, question=body.source or body.question, alert_id=body.alertId or body.alert_id,
        depth=body.depth, origin="api" if public else "web",
    )
    if public:
        return {"canvasId": row["id"], "canvasUrl": investigation_url(request, row["id"])}
    return _summary(row, status="queued", owner=user, alert=alert)


def investigation_url(request: Request, investigation_id: str) -> str:
    return f"{request.app.state.settings.public_url}/investigations/{investigation_id}"


def queue_investigation(request, user, *, question="", alert_id=None, depth="always_deep",
                        origin="web", reserve_session=False, title=None):
    store = request.app.state.audit_store
    if store is None or store.is_memory:
        raise ApiError(ErrorCode.unavailable, "The investigation queue is unavailable.")
    if caps.get_org_cap_settings(store, user.org_id).block_manual_work:
        raise ApiError(ErrorCode.permission_denied, "Manual work is disabled for this organization.")
    if spend.org_limit_reached(store, user.org_id):
        raise ApiError(ErrorCode.resource_exhausted, "The organization spending limit has been reached.")
    question = redact(question.strip())
    alert = alerts.find_alert(store, user.org_id, str(alert_id)) if alert_id else None
    if alert_id and not alert:
        raise ApiError(ErrorCode.not_found, "Alert not found.")
    if not question and not alert:
        raise ApiError(ErrorCode.invalid_argument, "A question or alert is required.")
    name = redact(str(title or (alert or {}).get("labels", {}).get("alertname")
                      or question.split("\n", 1)[0] or "Alert investigation"))
    try:
        with store.transaction() as conn:
            row = investigations.create_investigation(
                store, user.org_id, owner_id=user.id, starter_id=user.id,
                trigger_class="human", trigger_source="web", origin=origin, name=name[:160],
                manual_alert_id=str(alert_id) if alert_id else None, investigation_mode=depth,
            )
            session = None
            if reserve_session:
                session = sessions.create_session(store, user.org_id, row["id"], owner_user_id=user.id,
                                                   started_by="api")
                conn.execute("UPDATE sessions SET created_by_user_id = %s WHERE org_id = %s AND id = %s",
                             (user.id, user.org_id, session["id"]))
                if question:
                    ledger.append_ledger_entry(store, user.org_id, row["id"], "message",
                                               {"role": "user", "excerpt": question})
            investigation_start.enqueue(store, user.org_id, row["id"], question=question,
                                        alert_route={"filter_mode": depth}, session_id=session["id"] if session else None)
    except sessions.SessionCapacityError as exc:
        raise ApiError(ErrorCode.resource_exhausted, str(exc), retry_after=exc.retry_after) from exc
    return row, alert, session


def _connector_post(request: Request, path: str, payload: dict) -> dict:
    key = request.app.state.settings.connector_service_key
    if not key:
        raise ApiError(ErrorCode.unavailable, "Investigation service authentication is not configured.")
    base_url = os.environ.get("CINIPAL_CONNECTOR_URL", "http://connector:8070").rstrip("/")
    try:
        response = httpx.post(
            f"{base_url}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {key}"},
            timeout=15,
            follow_redirects=False,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        response = exc.response
        if response.status_code == 404:
            raise ApiError(ErrorCode.not_found, "Investigation not found.") from exc
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "30")
            raise ApiError(ErrorCode.resource_exhausted, "Organization session limit reached.",
                           retry_after=int(retry) if retry.isdecimal() else 30) from exc
        if response.status_code == 400:
            raise ApiError(ErrorCode.invalid_argument, "Invalid investigation request.") from exc
        if response.status_code == 403:
            raise ApiError(ErrorCode.permission_denied, "Not allowed to stop or follow up this investigation.") from exc
        raise ApiError(ErrorCode.unavailable, "Could not reach the investigation service.") from exc
    except (httpx.RequestError, ValueError) as exc:
        raise ApiError(ErrorCode.unavailable, "Could not reach the investigation service.") from exc


@router.post("/{investigation_id}/followups", status_code=201)
def post_followup(
    investigation_id: str,
    body: FollowUpBody,
    request: Request,
    response: Response,
    user: User = Depends(require("investigations.run")),
):
    question = redact(body.question.strip())
    if not question:
        raise ApiError(ErrorCode.invalid_argument, "question is required")
    payload = {"question": question, "actor_id": user.id}
    store = request.app.state.audit_store
    if body.request_key is not None or (store is not None and not store.is_memory):
        payload["request_key"] = str(body.request_key or uuid4())
        response.status_code = 202
    return _connector_post(
        request,
        f"/api/v1/investigations/{quote(investigation_id, safe='')}/followups",
        payload,
    )


@router.post("/{investigation_id}/stop")
def post_stop(
    investigation_id: str,
    request: Request,
    response: Response,
    user: User = Depends(require("investigations.run")),
):
    result = _connector_post(
        request,
        f"/api/v1/investigations/{quote(investigation_id, safe='')}/stop",
        {"actor_id": user.id},
    )
    if result.get("status") == "stopping":
        response.status_code = 202
    return result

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
    principal = getattr(request.state, "principal", None)
    public = principal is not None and principal.key_kind == "personal"
    if public:
        try:
            end = request.query_params.get("endTime")
            start = request.query_params.get("startTime")
            until = datetime.fromisoformat(end) if end else datetime.now(timezone.utc)
            since = datetime.fromisoformat(start) if start else until - timedelta(hours=1)
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, "startTime and endTime must be ISO-8601 times.") from exc
        label = [f"{key.removeprefix('label.')}={value}" for key, value in request.query_params.multi_items()
                 if key.startswith("label.")]
        if user.role == "admin" and "scope" not in request.query_params:
            scope = "all"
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
        if not separator or key not in PUBLIC_LABELS or (key in labels and labels[key] != value):
            raise ApiError(ErrorCode.invalid_argument, "Each label must be a supported key=value pair.")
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
        row["labels"] = public_alert_labels(row["labels"])
        row.update(_summary(row), alert_labels=row["labels"])
    next_cursor = encode_cursor(page[-1]["created_at"], page[-1]["id"]) if len(rows) > limit else None
    if public:
        return {"items": [
            {"canvasId": row["id"], "name": row["title"], "createdAt": row["created_at"],
             "alert": {"id": row["alert_id"], "name": row["labels"].get("alertname"),
                       "labels": row["labels"]} if row["alert_id"] else None}
            for row in page
        ], "nextCursor": next_cursor}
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


def _public_report(content):
    confidence = str(content.get("confidence") or "").title()
    return {
        **content,
        "confidence": confidence if confidence in ("High", "Medium", "Low") else None,
        "citations": [
            {"id": item["citation_id"], "kind": item.get("kind")}
            for item in content.get("evidence", []) if isinstance(item, dict) and item.get("citation_id")
        ],
        "anomalies": content.get("anomalies") or [],
        "timeline": content.get("timeline") or [],
        "nextSteps": content.get("next_steps") or [],
    }


def public_investigation(store, org_id, row, *, full_history=False):
    from app.milestones import get_milestones

    inv_id = row["id"]
    session = sessions.get_latest_session(store, org_id, inv_id)
    report = revisions.latest_revision(store, org_id, inv_id)
    status = _summary(row)["status"]
    if row["status"] == "open":
        if (session or {}).get("status") == "failed":
            status = "failed"
        elif report and (session or {}).get("status") == "idle":
            status = "completed"
        elif investigation_start.is_pending(store, org_id, inv_id):
            status = "queued"
    complete = status in {"completed", "failed", "cancelled"}
    history = revisions.list_revisions(store, org_id, inv_id) if full_history else ([report] if report else [])
    mttr = None
    if full_history and complete:
        values = get_milestones(store, org_id, inv_id) or {}
        mttr = {"measured": bool(values.get("measured"))}
        for key, public_key in (("first_hypothesis", "firstHypothesis"), ("converged_root_cause", "convergedRca"),
                                ("investigation_end", "investigationEnd")):
            stage = values.get(key)
            mttr[public_key] = {"at": stage["at"], "elapsedSeconds": stage["elapsed_seconds"]} if stage else None
    return {
        "id": inv_id, "canvasId": inv_id, "session_id": session["id"] if session else None, "status": status,
        "isComplete": complete, "reportFinishedAt": report["created_at"] if report and complete else None,
        "mttrMetrics": mttr,
        "report": _public_report(report["content"]) if report else None,
        "reports": [{"filePath": "report.json", "versions": [
            {"versionId": item["id"], "createdAt": item["created_at"], "content": _public_report(item["content"])}
            for item in history
        ]}] if history else [],
    }


@router.get("/{investigation_id}")
def get_investigation(investigation_id: UUID, request: Request, user: User = Depends(require("investigations.read_own"))):
    store = request.app.state.audit_store
    inv_id = str(investigation_id)
    row = investigations.get_investigation(store, user.org_id, inv_id) if store is not None else None
    if row is None or (user.role != "admin" and row["owner_id"] != user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    principal = getattr(request.state, "principal", None)
    if principal is not None and principal.key_kind == "personal":
        return public_investigation(store, user.org_id, row, full_history=True)
    org_id = user.org_id
    owner = request.app.state.store.get_user(org_id, row["starter_id"]) if _is_user_id(row["starter_id"]) else None
    session = sessions.get_latest_session(store, org_id, inv_id)
    report = revisions.latest_revision(store, org_id, inv_id)
    status = None
    if row["status"] == "open":
        if (session or {}).get("status") == "failed":
            status = "failed"
        elif report and (session or {}).get("status") == "idle":
            status = "completed"
        elif investigation_start.is_pending(store, org_id, inv_id):
            status = "queued"
    alert_id = row.get("manual_alert_id") or row["alert_record_id"]
    alert = alerts.find_alert(store, org_id, alert_id) if alert_id else None
    content = (report or {}).get("content") or {}
    root = content.get("root_cause") or {}
    items = [{**entry, "summary": redact(str(entry["summary"] or entry["source"])),
              "query": redact(entry["query"])} for entry in ledger.list_evidence_summaries(store, org_id, inv_id)]
    evidence_ids = {entry["id"] for entry in items}
    links = hypotheses.investigation_evidence_links(store, org_id, inv_id)
    vote = feedback.get_user_feedback(store, org_id, inv_id, user.id) or {}
    followups = revisions.list_followups(store, org_id, inv_id, limit=50)
    return {
        **_summary(row, status=status, alert=alert, owner=owner),
        "theories": [
            {
                "id": h["id"], "statement": h["statement"],
                "status": h["status"] if h["status"] in ("confirmed", "ruled_out") else "testing",
                "evidence_ids": [eid for eid in links.get(h["id"], []) if eid in evidence_ids],
            }
            for h in hypotheses.list_hypotheses(store, org_id, inv_id)
        ],
        "evidence": items,
        "report": {
            "markdown": "\n\n".join(str(root[key]) for key in ("summary", "details") if root.get(key)),
            "citations": [{"id": entry["id"], "label": str(index), "title": entry["summary"],
                           "investigation_id": inv_id} for index, entry in enumerate(items, 1)],
        } if root else None,
        "followups": [{**item, "answer": item["answer"] or ""} for item in followups],
        "followups_available": bool(
            row["status"] not in ("stopping", "paused_spend") and session and session["agent_session_id"]
            and session["status"] in ("idle", "failed", "cancelled")
        ),
        "my_feedback": vote.get("direction"),
        "my_feedback_note": vote.get("description"),
    }


def _is_user_id(value):
    try:
        return value is not None and str(UUID(value)) == value
    except (TypeError, ValueError):
        return False


alerts_router = APIRouter(prefix="/api/v1/alerts")


@alerts_router.get("")
def list_alerts(request: Request, user: User = Depends(require("investigations.read_own"))):
    store = request.app.state.alert_store
    if store is None:
        return {"items": [], "next_cursor": None}
    rows = store.list_alerts(user.org_id, limit=100)
    return {"items": [
        {
            "id": row.id,
            "name": redact(str(row.labels.get("alertname") or row.source_id)),
            "service": redact(str(row.labels.get("service") or "")),
            "severity": row.labels.get("severity") if row.labels.get("severity") in ("critical", "warning", "info") else "warning",
            "state": "resolved" if row.action == "resolve" else "firing",
            "started_at": row.alert_time,
            "investigation_id": row.investigation_id,
        } for row in rows if not row.dropped
    ], "next_cursor": None}
