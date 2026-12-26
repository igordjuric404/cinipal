"""Signed-in user's personal instructions and display preferences."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StrictBool

from api.errors import ApiError, ErrorCode
from app.store import instructions

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/me", tags=["personalization"])


class PersonalInstructions(BaseModel):
    body: str


@router.get("/instructions")
def get_personal_instructions(request: Request, user: User = Depends(require("investigations.run"))):
    body = instructions.get(request.app.state.store.db, user.org_id, "personal", user.id)
    return PersonalInstructions(body=body or "")


@router.put("/instructions")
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


class DisplayPreferences(BaseModel):
    timezone: str = Field(min_length=1, max_length=100)
    hour24: StrictBool


@router.get("/preferences")
def get_display_preferences(user: User = Depends(require("investigations.read_own"))):
    return DisplayPreferences(timezone=user.display_timezone, hour24=user.display_hour24)


@router.put("/preferences")
def set_display_preferences(request: Request, preferences: DisplayPreferences,
                            user: User = Depends(require("investigations.read_own"))):
    try:
        ZoneInfo(preferences.timezone)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ApiError(ErrorCode.invalid_argument, "Choose a valid IANA time zone.") from exc
    request.app.state.store.set_display_preferences(user.org_id, user.id, preferences.timezone, preferences.hour24)
    return preferences
