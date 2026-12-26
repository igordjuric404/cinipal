"""Browser GitHub sign-in that stores the approver's user token (M03-15, SLK-014)."""

from __future__ import annotations

import hmac
import os
from datetime import timedelta
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

from common.crypto import CryptoConfigError
from common.github_identity import GitHubIdentityError, LiveGitHubOAuthClient

from app.store import oauth_tokens

from ..security import SESSION_COOKIE, hash_token, new_token, safe_return_to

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
    now = request.app.state.sessions.clock()
    states = request.app.state.github_oauth_states
    for key, pending in list(states.items()):
        if pending["expires_at"] <= now:
            states.pop(key, None)
    state, browser = new_token(), new_token()
    session, user = found
    states[state] = {
        "session_hash": session.token_hash,
        "browser_hash": hash_token(browser),
        "user_id": user.id,
        "org_id": user.org_id,
        "return_to": dest,
        "expires_at": now + STATE_TTL,
    }
    redirect_uri = f"{request.app.state.settings.public_url}/auth/github/callback"
    response = RedirectResponse(client.authorize_url(state=state, redirect_uri=redirect_uri), 302)
    response.set_cookie(
        GITHUB_COOKIE, browser, httponly=True, samesite="lax", path="/auth/github/callback",
        max_age=int(STATE_TTL.total_seconds()), secure=request.app.state.settings.secure_cookies,
    )
    return response


@router.get("/callback")
def github_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    app = request.app.state
    browser = request.cookies.get(GITHUB_COOKIE, "")
    pending = app.github_oauth_states.get(state)
    if not pending or not browser or not hmac.compare_digest(hash_token(browser), pending["browser_hash"]):
        return RedirectResponse("/sign-in?github=failed", 302)
    if app.github_oauth_states.pop(state, None) is None or error or not code:
        return RedirectResponse("/sign-in?github=failed", 302)
    now = app.sessions.clock()
    if pending["expires_at"] <= now:
        return RedirectResponse("/sign-in?github=expired", 302)
    # The regular Strict cookie is absent on GitHub's cross-site redirect.
    found = app.store.touch_session(pending["session_hash"], now, app.settings.session_ttl, app.settings.session_max)
    if not found or (found[1].org_id, found[1].id) != (pending["org_id"], pending["user_id"]):
        return RedirectResponse("/sign-in?github=session", 302)
    client = _client(request)
    store = _token_store(request)
    if client is None or store is None:
        return RedirectResponse("/sign-in?github=unconfigured", 302)
    redirect_uri = f"{request.app.state.settings.public_url}/auth/github/callback"
    try:
        exchanged = client.exchange_code(code, redirect_uri=redirect_uri)
        oauth_tokens.put_token(
            store, pending["org_id"], pending["user_id"], exchanged["access_token"], clock=now,
        )
    except (GitHubIdentityError, CryptoConfigError, oauth_tokens.TokenStoreError, httpx.HTTPError, ValueError, KeyError):
        return RedirectResponse("/sign-in?github=failed", 302)
    response = RedirectResponse(pending["return_to"], 302)
    response.delete_cookie(
        GITHUB_COOKIE, path="/auth/github/callback", secure=app.settings.secure_cookies,
        httponly=True, samesite="lax",
    )
    return response
