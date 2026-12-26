"""Web investigation follow-up and stop routes (M07-09)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from urllib.parse import quote

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode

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
