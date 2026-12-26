from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from api.errors import ApiError, ErrorCode
from app.store import investigations, ledger

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/investigations")


def _investigation_store(request: Request, user: User, investigation_id: str):
    store = request.app.state.store.db
    row = investigations.get_investigation(store, user.org_id, investigation_id)
    if row is None or (user.role != "admin" and row["owner_id"] != user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    return store


@router.get("/{investigation_id}/evidence")
def list_evidence(
    request: Request,
    investigation_id: UUID,
    turn: str | None = None,
    tool: str | None = None,
    cursor: int = Query(default=0, ge=0, le=2**63 - 1),
    page_size: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require("investigations.read_own")),
) -> dict:
    store = _investigation_store(request, user, str(investigation_id))
    rows = ledger.list_tool_calls(
        store, user.org_id, str(investigation_id), turn=turn, tool=tool, after=cursor, limit=page_size + 1,
    )
    next_cursor = str(rows[page_size - 1]["id"]) if len(rows) > page_size else None
    return {"tool_calls": rows[:page_size], "nextCursor": next_cursor}


@router.get("/{investigation_id}/evidence/{citation_id}")
def read_citation(
    request: Request,
    investigation_id: UUID,
    citation_id: UUID,
    user: User = Depends(require("investigations.read_own")),
) -> dict:
    store = _investigation_store(request, user, str(investigation_id))
    citation = ledger.read_citation(store, user.org_id, str(investigation_id), str(citation_id))
    if citation is None:
        raise ApiError(ErrorCode.not_found, "Citation not found.")
    return citation
