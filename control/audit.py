"""Identity, role-change, and API request audit event helpers for the control plane (M06-06)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import Request
from fastapi.routing import iter_route_contexts
from starlette.responses import Response
from starlette.routing import Match

from app import audit as audit_model
from app.store import audit as store_audit

from .security import SESSION_COOKIE


def is_v1_api_path(path: str) -> bool:
    return path == "/api/v1" or path.startswith("/api/v1/")


def resolve_path_template(request: Request) -> str:
    """Return the matched FastAPI route template (e.g. `/api/v1/keys/{key_id}/revoke`), never query params."""
    route = request.scope.get("route")
    path_tmpl = getattr(route, "path", None)
    if isinstance(path_tmpl, str) and path_tmpl:
        return path_tmpl
    for candidate in iter_route_contexts(request.app.routes):
        match, _ = candidate.matches(request.scope)
        if match in (Match.FULL, Match.PARTIAL):
            tmpl = getattr(candidate, "path", None)
            if isinstance(tmpl, str) and tmpl:
                return tmpl
    return request.url.path


def _http_outcome(status_code: int) -> str:
    if 200 <= status_code < 300:
        return "applied"
    if 400 <= status_code < 500:
        return "not_applied"
    return "unknown"


def _emit(
    app_state: Any,
    *,
    org_id: str,
    activity_type: str,
    actor_id: str | None,
    actor_surface: str,
    outcome: str | None = None,
    credential_used: str | None = None,
    payload: dict[str, Any] | None = None,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    audit_store = getattr(app_state, "audit_store", None)
    if audit_store is None:
        return None
    category, mapped_activity, actor_type = audit_model.EVENT_MAP.get(
        activity_type, ("system", activity_type, "user")
    )
    event_time = time if time is not None else app_state.sessions.clock()
    raw_payload = {"type": mapped_activity, **(payload or {})}
    row = audit_model.AuditEvent(
        org_id=org_id,
        time=event_time,
        category=category,
        activity_type=mapped_activity,
        actor_type=actor_type,
        actor_id=actor_id,
        actor_surface=actor_surface,
        credential_used=credential_used,
        outcome=outcome,
        payload=raw_payload,
    ).to_row()
    store_audit.insert_audit_events(audit_store, [row])
    return row


def record_auth_login(
    app_state: Any,
    user_id: str,
    *,
    org_id: str,
    auth_method: str,
    session_id: str | None = None,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    return _emit(
        app_state,
        org_id=org_id,
        activity_type="auth.login",
        actor_id=user_id,
        actor_surface="web",
        outcome="applied",
        payload={"auth_method": auth_method, "session_id": session_id},
        time=time,
    )


def record_auth_logout(
    app_state: Any,
    user_id: str,
    *,
    org_id: str,
    auth_method: str,
    session_id: str | None = None,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    return _emit(
        app_state,
        org_id=org_id,
        activity_type="auth.logout",
        actor_id=user_id,
        actor_surface="web",
        outcome="applied",
        payload={"auth_method": auth_method, "session_id": session_id},
        time=time,
    )


def record_auth_failed(
    app_state: Any,
    *,
    org_id: str,
    auth_method: str,
    error_code: str,
    http_status: int,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    return _emit(
        app_state,
        org_id=org_id,
        activity_type="auth.failed",
        actor_id=None,
        actor_surface="web",
        outcome="not_applied",
        payload={"auth_method": auth_method, "error_code": error_code, "http_status": http_status},
        time=time,
    )


def record_role_changed(
    app_state: Any,
    *,
    org_id: str,
    acting_admin_id: str,
    target_user_id: str,
    old_role: str,
    new_role: str,
    actor_surface: str = "web",
    credential_used: str | None = None,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    return _emit(
        app_state,
        org_id=org_id,
        activity_type="role.changed",
        actor_id=acting_admin_id,
        actor_surface=actor_surface,
        credential_used=credential_used,
        outcome="applied",
        payload={
            "target_user_id": target_user_id,
            "old_role": old_role,
            "new_role": new_role,
        },
        time=time,
    )


def record_api_request(
    app_state: Any,
    request: Request,
    response: Response,
    *,
    duration_ms: int,
    time: datetime | None = None,
) -> dict[str, Any] | None:
    principal = getattr(request.state, "principal", None)
    if principal is not None:
        if principal.key_id:
            actor_id = principal.key_id
            actor_surface = "api"
            credential_used = principal.key_id
            principal_type = "api_key"
            auth_method = principal.auth_method
        else:
            actor_id = principal.user.id
            actor_surface = "web"
            credential_used = None
            principal_type = "user"
            auth_method = principal.auth_method
    else:
        actor_id = None
        has_auth_header = request.headers.get("authorization") is not None
        has_session_cookie = bool(request.cookies.get(SESSION_COOKIE))
        actor_surface = "web" if (has_session_cookie and not has_auth_header) else "api"
        credential_used = None
        principal_type = "anonymous"
        auth_method = None

    path_template = resolve_path_template(request)
    status_code = response.status_code
    return _emit(
        app_state,
        org_id=app_state.org_id,
        activity_type="api.request",
        actor_id=actor_id,
        actor_surface=actor_surface,
        credential_used=credential_used,
        outcome=_http_outcome(status_code),
        payload={
            "method": request.method.upper(),
            "path_template": path_template,
            "http_status": status_code,
            "principal_id": actor_id,
            "principal_type": principal_type,
            "auth_method": auth_method,
            "headers": dict(request.headers),
            "duration_ms": duration_ms,
        },
        time=time,
    )
