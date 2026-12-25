"""Admin-only usage limit management routes under /admin/limits (M12-05).

Move to /api/v1/limits when M11 lands.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError, ErrorCode
from app.store import limits as store_limits

from ..authz import require
from ..store import User

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/admin/limits")


class LimitEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_type: str
    scope_id: str | None = None
    trigger_class: str
    window: str
    value: int | None = None


class PutLimitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Single-limit fields (optional when `limits` list or `timezone` is provided).
    scope_type: str | None = None
    scope_id: str | None = None
    trigger_class: str | None = None
    window: str | None = None
    value: int | None = None

    # Batch form and/or org timezone update.
    limits: list[LimitEntry] | None = None
    timezone: str | None = None


def _resolve_scope_id(org_id: str, scope_type: str, scope_id: str | None) -> str:
    if scope_type == "org":
        if scope_id is not None and scope_id.strip() and scope_id.strip() != org_id:
            raise ApiError(ErrorCode.invalid_argument, "org scope_id must match your organization.")
        return org_id
    if not scope_id or not scope_id.strip():
        raise ApiError(ErrorCode.invalid_argument, f"scope_id is required for scope_type {scope_type!r}.")
    return scope_id.strip()


def _validate_entry(org_id: str, entry: LimitEntry) -> tuple[str, str, str, str, int | None]:
    try:
        scope_type = entry.scope_type
        if scope_type not in store_limits.SCOPE_TYPES:
            raise ValueError(f"invalid scope_type: {scope_type!r}")
        scope_id = _resolve_scope_id(org_id, scope_type, entry.scope_id)
        scope_type, scope_id = store_limits.validate_scope(scope_type, scope_id)
        trigger_class = store_limits.validate_trigger_class(entry.trigger_class)
        window = store_limits.validate_window(entry.window)
        value = store_limits.validate_limit_value(entry.value)
        return scope_type, scope_id, trigger_class, window, value
    except ApiError:
        raise
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc


@router.get("")
def list_admin_limits(
    request: Request,
    scope_type: str | None = Query(default=None),
    scope_id: str | None = Query(default=None),
    trigger_class: str | None = Query(default=None),
    window: str | None = Query(default=None),
    user: User = Depends(require("limits.manage")),
) -> dict[str, Any]:
    limit_store = request.app.state.limit_store
    now = request.app.state.sessions.clock()
    try:
        items = store_limits.list_limits(
            limit_store,
            user.org_id,
            scope_type=scope_type,
            scope_id=scope_id,
            trigger_class=trigger_class,
            window=window,
            at=now,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    tz_name = store_limits.get_org_timezone(limit_store, user.org_id)
    warnings = [item["warning"] for item in items if item.get("warning")]
    return {
        "org_id": user.org_id,
        "timezone": tz_name,
        "items": items,
        "warnings": warnings,
    }


@router.put("")
def put_admin_limits(
    request: Request,
    body: PutLimitsRequest,
    user: User = Depends(require("limits.manage")),
) -> dict[str, Any]:
    limit_store = request.app.state.limit_store
    now = request.app.state.sessions.clock()

    has_single = any(
        field is not None for field in (body.scope_type, body.scope_id, body.trigger_class, body.window)
    )
    if has_single and body.limits is not None:
        raise ApiError(ErrorCode.invalid_argument, "Provide either single-limit fields or a limits list, not both.")

    entries: list[LimitEntry] = []
    if body.limits is not None:
        entries = list(body.limits)
    elif has_single:
        if body.scope_type is None or body.trigger_class is None or body.window is None:
            raise ApiError(
                ErrorCode.invalid_argument,
                "scope_type, trigger_class, and window are required when setting a limit.",
            )
        entries = [
            LimitEntry(
                scope_type=body.scope_type,
                scope_id=body.scope_id,
                trigger_class=body.trigger_class,
                window=body.window,
                value=body.value,
            )
        ]

    if not entries and body.timezone is None:
        raise ApiError(ErrorCode.invalid_argument, "Provide at least one limit or a timezone to update.")

    validated = [_validate_entry(user.org_id, entry) for entry in entries]

    tz_name = store_limits.get_org_timezone(limit_store, user.org_id)
    if body.timezone is not None:
        try:
            tz_name = store_limits.set_org_timezone(
                limit_store,
                user.org_id,
                body.timezone,
                updated_by=user.id,
            )
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
        request.app.state.store.set_org_timezone(user.org_id, tz_name)

    updated: list[dict[str, Any]] = []
    for scope_type, scope_id, trigger_class, window, value in validated:
        item = store_limits.set_limit(
            limit_store,
            user.org_id,
            scope_type,
            scope_id,
            trigger_class,
            window,
            value,
            updated_by=user.id,
            at=now,
        )
        updated.append(item)
        log.info(
            "limit updated: org=%s scope=%s:%s class=%s window=%s value=%s by=%s",
            user.org_id,
            scope_type,
            scope_id,
            trigger_class,
            window,
            value,
            user.id,
        )

    warnings = [item["warning"] for item in updated if item.get("warning")]
    result: dict[str, Any] = {
        "org_id": user.org_id,
        "timezone": tz_name,
        "items": updated,
        "warnings": warnings,
    }
    if has_single and updated:
        result["limit"] = updated[0]
    return result
