"""Internal investigation milestones route (M07-07). Public placement is M11."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from app.milestones import get_milestones
from app.store import decisions, investigations

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/investigations")


def _investigation_store(request: Request, user: User, investigation_id: str):
    store = request.app.state.store.db
    row = investigations.get_investigation(store, user.org_id, investigation_id)
    if row is None or (user.role != "admin" and row["owner_id"] != user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    return store, row


@router.get("/{investigation_id}/milestones")
def read_milestones(
    request: Request,
    investigation_id: UUID,
    user: User = Depends(require("investigations.read_own")),
) -> dict:
    store, investigation = _investigation_store(request, user, str(investigation_id))
    payload = get_milestones(store, user.org_id, str(investigation_id))
    if payload is None:
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    return {
        **payload,
        "conclusion": decisions.get_conclusion(store, user.org_id, str(investigation_id)),
        "parent_id": investigation.get("parent_id"),
        "reinvestigation_of": investigation.get("reinvestigation_of"),
    }
