"""Interim Settings API for org usage limits.

Roles arrive with M04. Until then decision D10's config-list rule applies: a caller is
an org admin when its user id is in CINIPAL_ADMIN_SLACK_IDS.
"""

import os
import re
from collections.abc import Mapping

from fastapi import Body, HTTPException, Request

from .store import usage as store_usage

ADMIN_ENV = "CINIPAL_ADMIN_SLACK_IDS"
USER_ID_HEADERS = ("x-cinipal-user-id", "x-slack-user-id", "x-user-id")


def admin_ids_from_env(env: Mapping[str, str] | None = None) -> frozenset[str]:
    source = os.environ if env is None else env
    raw = source.get(ADMIN_ENV, "")
    return frozenset(part for part in re.split(r"[\s,]+", raw.strip()) if part)


def request_user_id(request: Request) -> str:
    for header in USER_ID_HEADERS:
        value = request.headers.get(header, "").strip()
        if value:
            return value
    return ""


def is_admin_user(user_id: str, admin_ids) -> bool:
    return bool(user_id) and user_id in set(admin_ids)


def require_admin(request: Request, admin_ids) -> str:
    user_id = request_user_id(request)
    if not is_admin_user(user_id, admin_ids):
        raise HTTPException(status_code=403, detail="org admin required")
    return user_id


def usage_response(store, org_id: str) -> dict:
    limits = store_usage.get_usage_limits(store, org_id)
    return {
        "org_id": org_id,
        "triage": dict(limits["triage"]),
        "deep": dict(limits["deep"]),
    }


def register_usage_settings_routes(api, store, org_id: str, admin_ids=None) -> None:
    admins = admin_ids_from_env() if admin_ids is None else frozenset(admin_ids)

    @api.get("/settings/usage")
    def get_usage_settings(request: Request):
        require_admin(request, admins)
        return usage_response(store, org_id)

    @api.put("/settings/usage")
    def put_usage_settings(request: Request, payload: dict = Body(...)):
        require_admin(request, admins)
        try:
            limits = store_usage.put_usage_limits(store, org_id, payload)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        return {
            "org_id": org_id,
            "triage": dict(limits["triage"]),
            "deep": dict(limits["deep"]),
        }
