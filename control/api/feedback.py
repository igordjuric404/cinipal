"""POST /api/v1/investigations/{id}/feedback for the web and MCP surfaces (M07-10)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from app.store import feedback as store_feedback
from app.store import investigations

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/investigations")

_VALID_VOTES = frozenset({"up", "down"})


def _visible_investigation(request: Request, user: User, investigation_id: str) -> dict:
    store = request.app.state.store.db
    row = investigations.get_investigation(store, user.org_id, investigation_id)
    if row is None or (user.role != "admin" and row["owner_id"] != user.id):
        raise ApiError(ErrorCode.not_found, "Investigation not found.")
    return row


@router.post("/{investigation_id}/feedback")
async def post_investigation_feedback(
    request: Request,
    investigation_id: UUID,
    user: User = Depends(require("investigations.run")),
) -> dict:
    """Record a thumbs-up or thumbs-down vote. Does not run a fix or change investigation status."""
    try:
        payload = await request.json()
    except Exception as exc:
        raise ApiError(ErrorCode.invalid_argument, "vote must be up or down.", status=422) from exc
    if not isinstance(payload, dict):
        raise ApiError(ErrorCode.invalid_argument, "vote must be up or down.", status=422)

    vote = payload.get("vote", payload.get("value"))
    if not isinstance(vote, str) or vote not in _VALID_VOTES:
        raise ApiError(ErrorCode.invalid_argument, "vote must be up or down.", status=422)

    comment = payload.get("comment")
    if comment is not None and not isinstance(comment, str):
        raise ApiError(ErrorCode.invalid_argument, "comment must be a string.", status=422)

    _visible_investigation(request, user, str(investigation_id))
    store = request.app.state.store.db
    try:
        saved = store_feedback.record_feedback(
            store,
            user.org_id,
            str(investigation_id),
            user_id=user.id,
            direction=vote,
            source="web",
            description=comment,
        )
    except store_feedback.FeedbackValidationError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc), status=422) from exc

    return {
        "vote": saved["direction"],
        "value": saved["direction"],
        "comment": saved["description"],
        "investigation_id": saved["investigation_id"],
        "user_id": saved["user_id"],
    }
