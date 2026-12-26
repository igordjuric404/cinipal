"""Signed-in user's personal instructions."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from app.store import instructions

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/me/instructions", tags=["instructions"])


class PersonalInstructions(BaseModel):
    body: str


@router.get("")
def get_personal_instructions(request: Request, user: User = Depends(require("investigations.run"))):
    body = instructions.get(request.app.state.store.db, user.org_id, "personal", user.id)
    return PersonalInstructions(body=body or "")


@router.put("")
def save_personal_instructions(
    request: Request, payload: PersonalInstructions, user: User = Depends(require("investigations.run")),
):
    try:
        instructions.save(
            request.app.state.store.db, user.org_id, "personal", payload.body,
            subject=user.id, created_by=user.id,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return payload
