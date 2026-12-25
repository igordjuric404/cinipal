"""Admin-only user role management routes under /api/v1/users (M06-06)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError, ErrorCode

from ..audit import record_role_changed
from ..auth import Principal
from ..authz import require
from ..store import VALID_ROLES, User

router = APIRouter(prefix="/api/v1/users")


class UpdateUserRoleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str


@router.patch("/{user_id}/role")
def update_user_role(
    user_id: str,
    body: UpdateUserRoleRequest,
    request: Request,
    admin: User = Depends(require("users.manage")),
):
    new_role = body.role.strip().lower()
    if new_role not in VALID_ROLES:
        raise ApiError(ErrorCode.invalid_argument, f"Unknown role: {body.role!r}.")

    store = request.app.state.store
    existing = store.get_user(admin.org_id, user_id)
    if existing is None:
        raise ApiError(ErrorCode.not_found, "User not found.")

    updated = store.set_user_role(admin.org_id, user_id, new_role)
    if updated is None:
        raise ApiError(ErrorCode.not_found, "User not found.")

    if existing.role != updated.role:
        principal: Principal | None = getattr(request.state, "principal", None)
        actor_surface = "api" if (principal is not None and principal.key_id) else "web"
        credential_used = principal.key_id if (principal is not None and principal.key_id) else None
        record_role_changed(
            request.app.state,
            org_id=admin.org_id,
            acting_admin_id=admin.id,
            target_user_id=updated.id,
            old_role=existing.role,
            new_role=updated.role,
            actor_surface=actor_surface,
            credential_used=credential_used,
        )

    return {
        "id": updated.id,
        "email": updated.email,
        "role": updated.role,
        "status": updated.status,
    }
