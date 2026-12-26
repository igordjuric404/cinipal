"""Internal control-plane bridge to the connector's approval and execution runtime."""

import hmac
import os
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from . import approvals
from .actor import org_approval_actor


class ApprovalClick(BaseModel):
    user_id: UUID
    org_id: UUID
    source: Literal["web", "api"]


def router(flow) -> APIRouter:
    api = APIRouter()

    @api.post("/internal/approvals/{request_id}/{action}")
    def decide(request_id: str, action: Literal["approve", "reject", "dismiss"], body: ApprovalClick,
               authorization: str = Header(default="")):
        key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
        if not key or not hmac.compare_digest(authorization.encode(), f"Bearer {key}".encode()):
            raise HTTPException(401, "Valid connector service key is required.")
        if str(body.org_id) != flow.org_id:
            raise HTTPException(404, "Approval request not found.")
        user_id = str(body.user_id)
        actor = approvals.Actor(user_id, org_approval_actor(flow.store, flow.org_id, user_id))
        if action == "approve":
            return approvals.approve(request_id, actor, body.source, flow=flow, background=True)
        if action == "dismiss":
            return approvals.dismiss(request_id, actor, body.source, flow=flow)
        return approvals.reject(request_id, actor, body.source, flow=flow)

    return api
