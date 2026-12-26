"""Tool permission routes (M03-10). Members can read; only an admin can change."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from app import tool_permissions
from tools import mcp_exposure

from ..authz import require
from ..store import User

router = APIRouter()

_ERROR_CODES = {
    "forbidden": ErrorCode.permission_denied,
    "not_found": ErrorCode.not_found,
    "invalid": ErrorCode.invalid_argument,
}


class PermissionBody(BaseModel):
    permission: str
    confirm_name: str = ""
    reason: str = ""


def _stores(request: Request, user: User) -> tuple:
    state = request.app.state
    if state.tool_registry is None or state.audit_store is None or user.org_id != state.org_id:
        raise ApiError(ErrorCode.not_found, "Tools are not available.")
    return state.tool_registry, state.policy_store, state.tool_overrides


@router.get("/api/v1/tools")
def list_tools(request: Request, user: User = Depends(require("investigations.read_own"))) -> dict:
    views = tool_permissions.list_tool_views(*_stores(request, user), request.app.state.org_id, role=user.role)
    return {"items": views, "next_cursor": None}


@router.put("/api/v1/tools/{tool_id}/permission")
def put_permission(
    tool_id: str, body: PermissionBody, request: Request, user: User = Depends(require("actions.policy")),
) -> dict:
    try:
        return tool_permissions.set_tool_permission(
            *_stores(request, user), request.app.state.audit_store, request.app.state.org_id, tool_id,
            body.permission, actor_id=user.id, role=user.role,
            confirm_name=body.confirm_name, reason=body.reason,
        )
    except tool_permissions.ToolChangeRefused as exc:
        raise ApiError(_ERROR_CODES[exc.kind], str(exc)) from None


@router.post("/api/v1/tools/{tool_id}/review")
def post_review(tool_id: str, request: Request, user: User = Depends(require("actions.policy"))) -> dict:
    try:
        return tool_permissions.review_tool(
            *_stores(request, user), request.app.state.audit_store, request.app.state.org_id, tool_id,
            actor_id=user.id, role=user.role,
        )
    except tool_permissions.ToolChangeRefused as exc:
        raise ApiError(_ERROR_CODES[exc.kind], str(exc)) from None


class McpExposureBody(BaseModel):
    enabled: list[str]
    blocked: list[str]


@router.put("/api/v1/tools/mcp/{server_id}/exposure")
def put_mcp_exposure(
    server_id: str, body: McpExposureBody, request: Request, user: User = Depends(require("actions.policy")),
) -> dict:
    registry, _, _ = _stores(request, user)
    try:
        return mcp_exposure.configure(
            request.app.state.audit_store, registry, user.org_id, server_id,
            enabled=body.enabled, blocked=body.blocked,
        )
    except LookupError as exc:
        raise ApiError(ErrorCode.not_found, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
