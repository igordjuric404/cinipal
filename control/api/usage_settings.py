"""Admin-only investigation budget settings API (M02-11, REQ-INT-291).

GET /settings/usage  -> read `org_settings.usage_limits` and current window counts.
PUT /settings/usage  -> update `org_settings.usage_limits` (admin only).
Also mounted under `/api/v1/settings/usage` for v1 API parity.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from app import budget, spend
from app.store import MemoryStore, PostgresStore

from ..authz import require
from ..store import User

router = APIRouter(tags=["usage-settings"])


def _budget_store(request: Request):
    explicit = getattr(request.app.state, "limit_store", None)
    if explicit is not None and (hasattr(explicit, "is_memory") or hasattr(explicit, "connection")):
        return explicit
    auth_store = request.app.state.store
    dsn = getattr(auth_store, "dsn", None)
    if dsn:
        store = PostgresStore(dsn)
        request.app.state.limit_store = store
        return store
    store = MemoryStore()
    request.app.state.limit_store = store
    return store


def _response_payload(request: Request) -> dict[str, Any]:
    store = _budget_store(request)
    org_id = request.app.state.org_id
    now = request.app.state.sessions.clock()
    return {
        "org_id": org_id,
        "usage_limits": budget.get_usage_limits(store, org_id),
        "usage": budget.get_budget_usage(store, org_id, now=now),
    }


@router.get("/settings/usage")
@router.get("/api/v1/settings/usage")
def get_usage_settings(
    request: Request,
    _admin: User = Depends(require("limits.manage")),
):
    return _response_payload(request)


@router.put("/settings/usage")
@router.put("/api/v1/settings/usage")
async def put_usage_settings(
    request: Request,
    admin: User = Depends(require("limits.manage")),
):
    try:
        body = await request.json()
    except Exception as exc:
        raise ApiError(ErrorCode.invalid_argument, "Request body must be valid JSON.") from exc

    if not isinstance(body, dict):
        raise ApiError(ErrorCode.invalid_argument, "Request body must be a JSON object.")

    raw_limits = body["usage_limits"] if "usage_limits" in body else body
    if not isinstance(raw_limits, dict) or not raw_limits:
        raise ApiError(ErrorCode.invalid_argument, "usage_limits must be a non-empty object.")

    store = _budget_store(request)
    org_id = request.app.state.org_id
    now = request.app.state.sessions.clock()
    try:
        budget.set_usage_limits(
            store,
            org_id,
            raw_limits,
            updated_by=admin.id,
            at=now,
        )
    except ValueError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc

    return _response_payload(request)


@router.get("/api/v1/settings/usage/spend")
def get_spend_caps(request: Request, admin: User = Depends(require("limits.manage"))):
    return spend.get_caps(_budget_store(request), admin.org_id)


@router.put("/api/v1/settings/usage/spend")
def put_spend_caps(request: Request, body: dict, admin: User = Depends(require("limits.manage"))):
    try:
        return spend.set_caps(_budget_store(request), admin.org_id, **body)
    except (TypeError, ValueError) as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
