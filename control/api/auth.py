"""Browser sign-in routes under /auth (OIDC PKCE and local email/password)."""

import html
import logging
import math
from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode, error_response

from ..audit import record_auth_failed, record_auth_login, record_auth_logout
from ..authz import permissions_for_role
from ..oidc import OidcRejected, OidcUnavailable
from ..passwords import DUMMY_PASSWORD_HASH, verify_password
from ..security import (CSRF_COOKIE, LOGIN_COOKIE, LOGIN_COOKIE_PATH, SESSION_COOKIE, clear_auth_cookies, hash_token,
                        new_token, safe_return_to, set_csrf_cookie, set_login_cookie, set_session_cookie)
from ..store import LoginState, User, WebSession

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/auth")
LOGIN_TTL = timedelta(minutes=10)
LOCAL_LOCKOUT_WINDOW = timedelta(minutes=15)
LOCAL_LOCKOUT_MAX_FAILURES = 10


class LocalLoginRequest(BaseModel):
    email: str
    password: str


def current_session(request: Request) -> tuple[WebSession, User]:
    """FastAPI dependency: the signed-in session, or 401."""
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    if not found:
        raise ApiError(ErrorCode.unauthenticated, "Sign in to continue.")
    return found


def _me_payload(user: User, expires_at_iso: str) -> dict:
    return {
        "user": {"id": user.id, "email": user.email},
        "org_id": user.org_id,
        "role": user.role,
        "permissions": permissions_for_role(user.role),
        "expires_at": expires_at_iso,
    }


def _oidc_problem(app_state) -> str | None:
    org = app_state.store.get_org(app_state.org_id)
    if org is not None and not org.oidc_enabled:
        return "OIDC sign-in is not enabled for this organization."
    return app_state.settings.sign_in_problem


def _local_problem(app_state) -> str | None:
    org = app_state.store.get_org(app_state.org_id)
    if org is None or not org.local_sign_in_enabled:
        return "Local sign-in is not enabled for this organization."
    if not app_state.settings.is_https and not app_state.settings.dev_insecure_cookies:
        return "Sign-in needs HTTPS. Set CINIPAL_PUBLIC_URL to an https address."
    return None


def _sign_in_failed(request: Request, status: int, code: ErrorCode, message: str) -> Response:
    """The browser navigates to these routes, so a person gets a page and a program gets the envelope."""
    if "text/html" not in request.headers.get("accept", ""):
        return error_response(status, code, message)
    return HTMLResponse(
        "<!doctype html><html lang=\"en\"><title>Sign-in failed</title><h1>Sign-in failed</h1>"
        f"<p>{html.escape(message)}</p><p><a href=\"/sign-in\">Try again</a></p></html>",
        status_code=status,
    )


@router.get("/providers")
def providers(request: Request):
    """What the sign-in page may offer. Also hands out the CSRF cookie before any session exists."""
    oidc_problem = _oidc_problem(request.app.state)
    local_problem = _local_problem(request.app.state)
    response = JSONResponse({
        "oidc": {"enabled": oidc_problem is None, "login_url": "/auth/oidc/login", "problem": oidc_problem},
        "local": {"enabled": local_problem is None},
    })
    if not request.cookies.get(CSRF_COOKIE):
        set_csrf_cookie(response, request.app.state.settings)
    return response


@router.get("/oidc/login")
def oidc_login(request: Request, return_to: str | None = None):
    state = request.app.state
    if problem := _oidc_problem(state):
        return _sign_in_failed(request, 403, ErrorCode.permission_denied, problem)
    now = state.sessions.clock()
    browser = new_token()
    row = LoginState(
        state=new_token(), org_id=state.org_id, nonce=new_token(), code_verifier=new_token(),
        browser_hash=hash_token(browser), return_to=safe_return_to(return_to), expires_at=now + LOGIN_TTL,
    )
    try:
        url = state.oidc.authorization_url(row.state, row.nonce, row.code_verifier)
    except OidcUnavailable as exc:
        log.warning("sign-in: %s", exc)
        return _sign_in_failed(request, 503, ErrorCode.unavailable, "The sign-in provider is not available.")
    state.store.add_login_state(row, now)
    response = RedirectResponse(url, status_code=302)
    set_login_cookie(response, state.settings, browser, int(LOGIN_TTL.total_seconds()))
    return response


@router.get("/oidc/callback")
def oidc_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    app = request.app.state
    now = app.sessions.clock()
    if problem := _oidc_problem(app):
        record_auth_failed(
            app, org_id=app.org_id, auth_method="oidc",
            error_code=ErrorCode.permission_denied.value, http_status=403, time=now,
        )
        return _sign_in_failed(request, 403, ErrorCode.permission_denied, problem)
    browser = request.cookies.get(LOGIN_COOKIE, "")
    login = app.store.take_login_state(state, hash_token(browser), now) if state and browser else None
    if login is None:
        record_auth_failed(
            app, org_id=app.org_id, auth_method="oidc",
            error_code=ErrorCode.invalid_argument.value, http_status=400, time=now,
        )
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "This sign-in link is not valid any more.")
    if error or not code:
        record_auth_failed(
            app, org_id=login.org_id, auth_method="oidc",
            error_code=ErrorCode.invalid_argument.value, http_status=400, time=now,
        )
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "The provider did not complete the sign-in.")
    try:
        tokens = app.oidc.exchange_code(code, login.code_verifier)
        identity = app.oidc.verify_id_token(tokens.id_token, login.nonce, now)
    except OidcRejected as exc:
        log.warning("sign-in rejected: %s", exc)
        record_auth_failed(
            app, org_id=login.org_id, auth_method="oidc",
            error_code=ErrorCode.invalid_argument.value, http_status=400, time=now,
        )
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "The provider's answer was not accepted.")
    except OidcUnavailable as exc:
        log.warning("sign-in: %s", exc)
        record_auth_failed(
            app, org_id=login.org_id, auth_method="oidc",
            error_code=ErrorCode.unavailable.value, http_status=503, time=now,
        )
        return _sign_in_failed(request, 503, ErrorCode.unavailable, "The sign-in provider is not available.")
    user = app.store.upsert_oidc_user(login.org_id, identity.issuer, identity.subject, identity.email)
    if user.status != "active":
        record_auth_failed(
            app, org_id=user.org_id, auth_method="oidc",
            error_code=ErrorCode.permission_denied.value, http_status=403, time=now,
        )
        return _sign_in_failed(request, 403, ErrorCode.permission_denied, "This account is disabled.")
    app.store.set_last_sign_in(user.org_id, user.id, now)
    token, session = app.sessions.start_session(user, tokens, auth_method="oidc")
    record_auth_login(app, user.id, org_id=user.org_id, auth_method="oidc", session_id=session.id, time=now)
    response = RedirectResponse(login.return_to, status_code=302)
    set_session_cookie(response, app.settings, token)
    set_csrf_cookie(response, app.settings)
    response.delete_cookie(LOGIN_COOKIE, path=LOGIN_COOKIE_PATH, secure=app.settings.secure_cookies,
                           httponly=True, samesite="lax")
    return response


@router.post("/local/login")
def local_login(request: Request, body: LocalLoginRequest):
    app = request.app.state
    now = app.sessions.clock()
    if problem := _local_problem(app):
        record_auth_failed(
            app, org_id=app.org_id, auth_method="local",
            error_code=ErrorCode.permission_denied.value, http_status=403, time=now,
        )
        raise ApiError(ErrorCode.permission_denied, problem)
    email_norm = body.email.strip().lower()
    if email_norm:
        remaining = app.store.local_login_lockout_remaining(
            app.org_id, email_norm, now, LOCAL_LOCKOUT_WINDOW, LOCAL_LOCKOUT_MAX_FAILURES
        )
        if remaining > 0:
            record_auth_failed(
                app, org_id=app.org_id, auth_method="local",
                error_code=ErrorCode.resource_exhausted.value, http_status=429, time=now,
            )
            raise ApiError(
                ErrorCode.resource_exhausted,
                "Too many failed sign-in attempts. Try again later.",
                retry_after=max(1, math.ceil(remaining)),
            )
    user = app.store.get_user_by_email(app.org_id, email_norm) if email_norm else None
    candidate_hash = user.password_hash if (user and user.password_hash) else DUMMY_PASSWORD_HASH
    password_ok = verify_password(candidate_hash, body.password)
    if user is None or not user.password_hash or not password_ok:
        if email_norm:
            app.store.record_local_login_attempt(app.org_id, email_norm, now, succeeded=False)
        record_auth_failed(
            app, org_id=app.org_id, auth_method="local",
            error_code=ErrorCode.unauthenticated.value, http_status=401, time=now,
        )
        raise ApiError(ErrorCode.unauthenticated, "Invalid email or password.")
    if user.status != "active":
        record_auth_failed(
            app, org_id=user.org_id, auth_method="local",
            error_code=ErrorCode.permission_denied.value, http_status=403, time=now,
        )
        raise ApiError(ErrorCode.permission_denied, "This account is disabled.")
    app.store.record_local_login_attempt(app.org_id, email_norm, now, succeeded=True)
    app.store.set_last_sign_in(user.org_id, user.id, now)
    token, session = app.sessions.start_session(user, auth_method="local")
    record_auth_login(app, user.id, org_id=user.org_id, auth_method="local", session_id=session.id, time=now)
    expires_at = (now + min(app.settings.session_ttl, app.settings.session_max)).isoformat()
    response = JSONResponse(_me_payload(user, expires_at))
    set_session_cookie(response, app.settings, token)
    set_csrf_cookie(response, app.settings)
    return response


@router.get("/me")
def me(request: Request):
    session, user = current_session(request)
    return _me_payload(user, session.expires_at.isoformat())


@router.post("/logout", status_code=204)
def logout(request: Request):
    app = request.app.state
    found = app.sessions.current(request.cookies.get(SESSION_COOKIE))
    if found:
        session, user = found
        app.sessions.end(session)
        record_auth_logout(
            app, user.id, org_id=user.org_id, auth_method=session.auth_method, session_id=session.id,
        )
    response = Response(status_code=204)
    clear_auth_cookies(response, app.settings)
    return response
