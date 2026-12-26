"""Internal approval-authority checks for connector-originated Slack clicks (M04-07)."""

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from control.policy.approval import evaluate_approval

from .slack_actor import ResolveSlackActorRequest, require_connector_service_key, resolve_slack_actor

router = APIRouter()
INTERNAL_APPROVALS_PREFIX = "/api/v1/internal/approvals/"


class AuthorizeApprovalRequest(BaseModel):
    slack_user_id: str
    slack_team_id: str = ""
    is_bot: bool = False
    email: str | None = None
    proposal: dict[str, Any]


def _principal_from_resolution(resolution: dict) -> dict:
    principal = resolution.get("principal") or {}
    return {
        "user_id": principal.get("user_id"),
        "org_id": principal.get("org_id"),
        "email": principal.get("email"),
        "kind": principal.get("kind") or "person",
        "mapped": bool(resolution.get("mapped")),
        "is_bot": bool(resolution.get("is_bot")),
        "role": resolution.get("role"),
        "permissions": tuple(resolution.get("permissions") or ()),
    }


@router.post("/api/v1/internal/approvals/authorize", dependencies=[Depends(require_connector_service_key)])
def authorize_approval(request: Request, body: AuthorizeApprovalRequest) -> dict:
    """Resolve a Slack clicker and evaluate approval authority for one proposal.

    The control plane is the authority because it owns the user mapping, the role
    matrix, and the action catalog. The connector treats this response as the decision
    for the click and stores the returned canonical denial reason when refused.
    """
    resolution = resolve_slack_actor(request, ResolveSlackActorRequest(
        slack_user_id=body.slack_user_id,
        slack_team_id=body.slack_team_id,
        is_bot=body.is_bot,
        email=body.email,
    ))
    principal = _principal_from_resolution(resolution)
    decision = evaluate_approval(principal, body.proposal, request.app.state.tool_registry)
    reason = decision.reason or str(resolution.get("reason") or "")
    return {
        **resolution,
        "allowed": decision.allowed,
        "reason": reason,
        "required_permissions": list(decision.required_permissions),
        "missing_permissions": list(decision.missing_permissions),
        "approval": {
            "allowed": decision.allowed,
            "reason": decision.reason,
            "user_id": decision.user_id,
            "required_permissions": list(decision.required_permissions),
            "missing_permissions": list(decision.missing_permissions),
        },
    }
