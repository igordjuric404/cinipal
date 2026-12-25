"""Admin-only usage limit and cap notification management routes under /admin/limits (M12-05, M12-08).

Move to /api/v1/limits when M11 lands.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from api.errors import ApiError, ErrorCode
from app import caps as app_caps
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

    # Single-limit fields (optional when `limits`, `timezone`, or cap settings are provided).
    scope_type: str | None = None
    scope_id: str | None = None
    trigger_class: str | None = None
    window: str | None = None
    value: int | None = None

    # Batch form and/or org timezone update.
    limits: list[LimitEntry] | None = None
    timezone: str | None = None

    # M12-08 org cap & notification settings.
    auto_monthly_cap: int | None = None
    block_manual_work: bool | None = None
    cap_notify_channel: str | None = None
    cap_thresholds: list[int] | None = None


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
    cap_settings = app_caps.get_org_cap_settings(limit_store, user.org_id)
    warnings = [item["warning"] for item in items if item.get("warning")]
    return {
        "org_id": user.org_id,
        "timezone": tz_name,
        "auto_monthly_cap": cap_settings.auto_monthly_cap,
        "block_manual_work": cap_settings.block_manual_work,
        "cap_notify_channel": cap_settings.cap_notify_channel,
        "cap_thresholds": list(cap_settings.cap_thresholds),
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
    fields = body.model_fields_set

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

    has_cap_settings = bool(
        fields.intersection({"auto_monthly_cap", "block_manual_work", "cap_notify_channel", "cap_thresholds"})
    )

    if not entries and body.timezone is None and not has_cap_settings:
        raise ApiError(
            ErrorCode.invalid_argument,
            "Provide at least one limit, timezone, or cap setting to update.",
        )

    validated = [_validate_entry(user.org_id, entry) for entry in entries]

    # Validate M12-08 cap settings before mutating any state.
    if "auto_monthly_cap" in fields:
        try:
            store_limits.validate_limit_value(body.auto_monthly_cap)
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    if "block_manual_work" in fields and not isinstance(body.block_manual_work, bool):
        raise ApiError(ErrorCode.invalid_argument, "block_manual_work must be a boolean.")
    if "cap_notify_channel" in fields:
        try:
            app_caps.validate_cap_notify_channel(body.cap_notify_channel)
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    if "cap_thresholds" in fields:
        if body.cap_thresholds is None:
            raise ApiError(ErrorCode.invalid_argument, "cap_thresholds must be a list of integers between 1 and 100.")
        try:
            app_caps.validate_cap_thresholds(body.cap_thresholds)
        except ValueError as exc:
            raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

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

    if has_cap_settings:
        cap_kwargs: dict[str, Any] = {}
        store_sync_kwargs: dict[str, Any] = {}
        if "auto_monthly_cap" in fields:
            cap_kwargs["auto_monthly_cap"] = body.auto_monthly_cap
        if "block_manual_work" in fields:
            cap_kwargs["block_manual_work"] = body.block_manual_work
            store_sync_kwargs["block_manual_work"] = body.block_manual_work
        if "cap_notify_channel" in fields:
            clean_channel = app_caps.validate_cap_notify_channel(body.cap_notify_channel)
            cap_kwargs["cap_notify_channel"] = clean_channel
            store_sync_kwargs["cap_notify_channel"] = clean_channel
        if "cap_thresholds" in fields and body.cap_thresholds is not None:
            clean_thresholds = app_caps.validate_cap_thresholds(body.cap_thresholds)
            cap_kwargs["cap_thresholds"] = clean_thresholds
            store_sync_kwargs["cap_thresholds"] = clean_thresholds

        app_caps.set_org_cap_settings(
            limit_store,
            user.org_id,
            updated_by=user.id,
            at=now,
            **cap_kwargs,
        )
        if store_sync_kwargs:
            request.app.state.store.set_org_cap_settings(user.org_id, **store_sync_kwargs)
        if "auto_monthly_cap" in fields:
            auto_item = store_limits.list_limits(
                limit_store,
                user.org_id,
                scope_type="org",
                scope_id=user.org_id,
                trigger_class="auto",
                window="month",
                at=now,
            )
            if auto_item and not any(
                i["scope_type"] == "org" and i["trigger_class"] == "auto" and i["window"] == "month"
                for i in updated
            ):
                updated.append(auto_item[0])

    cap_settings = app_caps.get_org_cap_settings(limit_store, user.org_id)
    warnings = [item["warning"] for item in updated if item.get("warning")]
    result: dict[str, Any] = {
        "org_id": user.org_id,
        "timezone": tz_name,
        "auto_monthly_cap": cap_settings.auto_monthly_cap,
        "block_manual_work": cap_settings.block_manual_work,
        "cap_notify_channel": cap_settings.cap_notify_channel,
        "cap_thresholds": list(cap_settings.cap_thresholds),
        "items": updated,
        "warnings": warnings,
    }
    if has_single and updated:
        result["limit"] = updated[0]
    return result
