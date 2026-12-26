"""Browser GitHub sign-in that stores the approver's user token (M03-15, SLK-014)."""

from __future__ import annotations

import os
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from common.github_identity import LiveGitHubOAuthClient

from ..security import SESSION_COOKIE, new_token, safe_return_to
router = APIRouter(prefix="/auth/github")
STATE_TTL = timedelta(minutes=10)
GITHUB_COOKIE = "cinipal_github_oauth"


def github_client_from_env():
    client_id = os.environ.get("CINIPAL_GITHUB_CLIENT_ID", "").strip()
    client_secret = os.environ.get("CINIPAL_GITHUB_CLIENT_SECRET", "").strip()
    if client_id and client_secret:
        return LiveGitHubOAuthClient(client_id=client_id, client_secret=client_secret)
    return None


def _client(request: Request):
    client = getattr(request.app.state, "github_oauth", None)
    if client is None:
        client = github_client_from_env()
        request.app.state.github_oauth = client
    return client


def _token_store(request: Request):
    store = getattr(request.app.state, "audit_store", None)
    secret_store = getattr(request.app.state, "secret_store", None)
    if store is not None and getattr(store, "crypto", None) is None and secret_store is not None:
        store.crypto = getattr(secret_store, "crypto", None)
    return store


@router.get("/login")
def github_login(request: Request, return_to: str | None = None):
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    dest = safe_return_to(return_to)
    if not found:
        return RedirectResponse(f"/sign-in?return_to={quote('/auth/github/login?return_to=' + dest, safe='')}", 302)
    client = _client(request)
    if client is None:
        return RedirectResponse("/sign-in?github=unconfigured", 302)
    state = new_token()
    request.app.state.github_oauth_states[state] = {
        "user_id": found[1].id,
        "org_id": found[1].org_id,
        "return_to": dest,
        "expires_at": request.app.state.sessions.clock() + STATE_TTL,
    }
    redirect_uri = f"{request.app.state.settings.public_url}/auth/github/callback"
    response = RedirectResponse(client.authorize_url(state=state, redirect_uri=redirect_uri), 302)
    response.set_cookie(GITHUB_COOKIE, state, httponly=True, samesite="lax", path="/auth/github/callback")
    return response


@router.get("/callback")
def github_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    pending = request.app.state.github_oauth_states.pop(state, None)
    cookie_state = request.cookies.get(GITHUB_COOKIE, "")
    if error or not pending or not code or cookie_state != state:
        return RedirectResponse("/sign-in?github=failed", 302)
    if pending["expires_at"] <= request.app.state.sessions.clock():
        return RedirectResponse("/sign-in?github=expired", 302)
    session_user = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    if not session_user or session_user[1].id != pending["user_id"]:
        return RedirectResponse("/sign-in?github=session", 302)
    client = _client(request)
    store = _token_store(request)
    if client is None or store is None:
        return RedirectResponse("/sign-in?github=unconfigured", 302)
    redirect_uri = f"{request.app.state.settings.public_url}/auth/github/callback"
    exchanged = client.exchange_code(code, redirect_uri=redirect_uri)
    from app.store import oauth_tokens
    oauth_tokens.put_token(
        store, pending["org_id"], pending["user_id"], exchanged["access_token"],
        clock=request.app.state.sessions.clock,
    )
    response = RedirectResponse(pending["return_to"], 302)
    response.delete_cookie(GITHUB_COOKIE, path="/auth/github/callback")
    return response
