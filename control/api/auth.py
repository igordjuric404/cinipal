"""Browser sign-in routes under /auth."""

import html
import logging
from datetime import timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from api.errors import ApiError, ErrorCode, error_response

from ..oidc import OidcRejected, OidcUnavailable
from ..security import (CSRF_COOKIE, LOGIN_COOKIE, LOGIN_COOKIE_PATH, SESSION_COOKIE, clear_auth_cookies, hash_token,
                        new_token, safe_return_to, set_csrf_cookie, set_login_cookie, set_session_cookie)
from ..store import LoginState, User, WebSession

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/auth")
LOGIN_TTL = timedelta(minutes=10)


def current_session(request: Request) -> tuple[WebSession, User]:
    """FastAPI dependency: the signed-in session, or 401."""
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    if not found:
        raise ApiError(ErrorCode.unauthenticated, "Sign in to continue.")
    return found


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
    problem = request.app.state.settings.sign_in_problem
    response = JSONResponse({
        "oidc": {"enabled": problem is None, "login_url": "/auth/oidc/login", "problem": problem},
        "local": {"enabled": False},
    })
    if not request.cookies.get(CSRF_COOKIE):
        set_csrf_cookie(response, request.app.state.settings)
    return response


@router.get("/oidc/login")
def oidc_login(request: Request, return_to: str | None = None):
    state = request.app.state
    if problem := state.settings.sign_in_problem:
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
    if problem := app.settings.sign_in_problem:
        return _sign_in_failed(request, 403, ErrorCode.permission_denied, problem)
    now = app.sessions.clock()
    browser = request.cookies.get(LOGIN_COOKIE, "")
    login = app.store.take_login_state(state, hash_token(browser), now) if state and browser else None
    if login is None:
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "This sign-in link is not valid any more.")
    if error or not code:
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "The provider did not complete the sign-in.")
    try:
        tokens = app.oidc.exchange_code(code, login.code_verifier)
        identity = app.oidc.verify_id_token(tokens.id_token, login.nonce, now)
    except OidcRejected as exc:
        log.warning("sign-in rejected: %s", exc)
        return _sign_in_failed(request, 400, ErrorCode.invalid_argument, "The provider's answer was not accepted.")
    except OidcUnavailable as exc:
        log.warning("sign-in: %s", exc)
        return _sign_in_failed(request, 503, ErrorCode.unavailable, "The sign-in provider is not available.")
    user = app.store.upsert_oidc_user(login.org_id, identity.issuer, identity.subject, identity.email)
    if user.status != "active":
        return _sign_in_failed(request, 403, ErrorCode.permission_denied, "This account is disabled.")
    response = RedirectResponse(login.return_to, status_code=302)
    set_session_cookie(response, app.settings, app.sessions.start(user, tokens))
    set_csrf_cookie(response, app.settings)
    response.delete_cookie(LOGIN_COOKIE, path=LOGIN_COOKIE_PATH, secure=app.settings.secure_cookies,
                           httponly=True, samesite="lax")
    return response


@router.get("/me")
def me(request: Request):
    session, user = current_session(request)
    # role and permissions are filled in by M04-02.
    return {
        "user": {"id": user.id, "email": user.email},
        "org_id": user.org_id,
        "role": None,
        "permissions": [],
        "expires_at": session.expires_at.isoformat(),
    }


@router.post("/logout", status_code=204)
def logout(request: Request):
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    if found:
        request.app.state.sessions.end(found[0])
    response = Response(status_code=204)
    clear_auth_cookies(response, request.app.state.settings)
    return response
