"""Web postmortem requests behind the M04 session (M10-11, REQ-WF-071, REQ-WF-075)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from api.postmortems import validate_web_request

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/postmortems")


class CreatePostmortem(BaseModel):
    description: str | None = None
    channel_url: str | None = None


class EditPostmortem(BaseModel):
    instruction: str = ""


def _connector(path: str, payload: dict | None = None, method: str = "POST") -> dict:
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if not key:
        raise ApiError(ErrorCode.unavailable, "Postmortem requests require a configured connector service key.")
    base_url = os.environ.get("CINIPAL_CONNECTOR_URL", "http://connector:8070").rstrip("/")
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        f"{base_url}{path}",
        data=data,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        if exc.code == 400:
            raise ApiError(ErrorCode.invalid_argument, detail or "invalid postmortem request") from exc
        if exc.code == 404:
            raise ApiError(ErrorCode.not_found, "Postmortem draft not found.") from exc
        raise ApiError(ErrorCode.unavailable, "Could not reach the postmortem service.") from exc
    except (OSError, ValueError) as exc:
        raise ApiError(ErrorCode.unavailable, "Could not reach the postmortem service.") from exc


@router.post("")
def create_postmortem(body: CreatePostmortem, request: Request, user: User = Depends(require("knowledge.write"))) -> dict:
    parsed = validate_web_request(body.description, body.channel_url)
    runner = getattr(request.app.state, "postmortem_runner", None)
    if runner is not None:
        return runner("create", parsed, user)
    return _connector("/internal/postmortems", {
        "description": parsed["description"],
        "channel_url": parsed["channel_url"],
        "org_id": user.org_id,
    })


@router.get("/{proposal_id}")
def get_postmortem(proposal_id: str, request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    runner = getattr(request.app.state, "postmortem_runner", None)
    if runner is not None:
        return runner("get", {"id": proposal_id}, user)
    return _connector(f"/internal/postmortems/{proposal_id}", method="GET")


@router.post("/{proposal_id}/edit")
def edit_postmortem(
    proposal_id: str, body: EditPostmortem, request: Request, user: User = Depends(require("knowledge.write")),
) -> dict:
    runner = getattr(request.app.state, "postmortem_runner", None)
    if runner is not None:
        return runner("edit", {"id": proposal_id, "instruction": body.instruction}, user)
    return _connector(f"/internal/postmortems/{proposal_id}/edit", {
        "instruction": body.instruction,
        "org_id": user.org_id,
    })
