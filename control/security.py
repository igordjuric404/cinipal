"""Tokens, cookies, the CSRF check and response headers. Nothing here does I/O."""

import base64
import hashlib
import hmac
import os
import re
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from starlette.responses import Response

from .settings import Settings

SESSION_COOKIE = "cinipal_session"
CSRF_COOKIE = "cinipal_csrf"
LOGIN_COOKIE = "cinipal_login"
LOGIN_COOKIE_PATH = "/auth/oidc/callback"
CSRF_HEADER = "X-CSRF-Token"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def csrf_ok(method: str, cookie: str | None, header: str | None) -> bool:
    if method.upper() not in UNSAFE_METHODS:
        return True
    if not cookie or not header:
        return False
    return hmac.compare_digest(cookie.encode(), header.encode())


def safe_return_to(value: str | None) -> str:
    """A path on this site. Anything a browser could read as another origin becomes "/"."""
    if not value or not re.match(r"^/(?![/\\])[^\\\x00-\x20\x7f]*$", value):
        return "/"
    return value


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, path="/", secure=settings.secure_cookies,
                        httponly=True, samesite="strict")


def set_csrf_cookie(response: Response, settings: Settings) -> None:
    response.set_cookie(CSRF_COOKIE, new_token(), path="/", secure=settings.secure_cookies,
                        httponly=False, samesite="strict")


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    for name, httponly in ((SESSION_COOKIE, True), (CSRF_COOKIE, False)):
        response.delete_cookie(name, path="/", secure=settings.secure_cookies, httponly=httponly, samesite="strict")


def set_login_cookie(response: Response, settings: Settings, token: str, max_age: int) -> None:
    """Ties a login to the browser that began it. Lax, because the provider redirects back cross-site."""
    response.set_cookie(LOGIN_COOKIE, token, path=LOGIN_COOKIE_PATH, max_age=max_age,
                        secure=settings.secure_cookies, httponly=True, samesite="lax")


def add_security_headers(response: Response, settings: Settings) -> None:
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if settings.is_https:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"


def seal(kek: bytes, plaintext: str, context: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(kek).encrypt(nonce, plaintext.encode(), context.encode())


def unseal(kek: bytes, sealed: bytes, context: str) -> str:
    return AESGCM(kek).decrypt(sealed[:12], sealed[12:], context.encode()).decode()
