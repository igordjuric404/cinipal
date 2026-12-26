"""API key format, hashing, Bearer authentication middleware, and HTTPS enforcement (M04-03).

Keys use the format ``nk_<kind>_<32 random bytes base64url>`` where ``kind`` is
``personal`` or ``mcp``. Only the SHA-256 hash is stored; plain keys are never
logged or cached.
"""

import hmac
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from starlette.responses import Response
from starlette.routing import Match

from common.requester import api_key_requester

from api.errors import ApiError, ErrorCode, error_response
from fastapi.routing import iter_route_contexts

from .oidc import OidcRejected, OidcUnavailable
from .security import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, csrf_ok, hash_token
from .service_account_store import ServiceAccountKey, ServiceAccountStore
from .sessions import SessionService
from .settings import Settings
from .store import VALID_KEY_KINDS, AuthStore, User

KEY_PREFIX_LENGTH = 8
KEY_PATTERN = re.compile(r"^nk_(personal|mcp)_([A-Za-z0-9_-]{43})$")
SERVICE_ACCOUNT_PATH = "/service-accounts"
SERVICE_ACCOUNT_KEY_PATTERN = re.compile(r"nk_service_account_[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class Principal:
    user: User
    role: str
    key_kind: str | None = None
    key_id: str | None = None
    auth_method: str = "oidc"
    session_id: str | None = None
    kind: str = "person"

    @property
    def token_id(self) -> str | None:
        if self.key_id:
            return f"key:{self.key_id}"
        if self.session_id:
            return f"session:{self.session_id}"
        return None


@dataclass(frozen=True)
class ServiceAccountPrincipal:
    id: str
    org_id: str
    key_id: str
    kind: str = "service_account"


class ServiceAccountAuth:
    def __init__(self, store: ServiceAccountStore, org_id: str, pepper: str) -> None:
        self.store = store
        self.org_id = org_id
        self._pepper = pepper.encode()

    def _hash(self, raw: str) -> str:
        return hmac.digest(self._pepper, raw.encode(), "sha256").hex()

    def issue_key(self, account_id: str, now: datetime) -> tuple[ServiceAccountKey, str] | None:
        if not self._pepper:
            raise ApiError(ErrorCode.unavailable, "Service-account key issuance is not configured.")
        if self.store.get_account(self.org_id, account_id) is None:
            return None
        raw = f"nk_service_account_{secrets.token_urlsafe(32)}"
        row = ServiceAccountKey(
            id=str(uuid.uuid4()),
            org_id=self.org_id,
            service_account_id=account_id,
            prefix=key_prefix(raw),
            key_hash=self._hash(raw),
            created_at=now,
        )
        return self.store.add_key(row), raw

    def check_key(self, raw: str) -> ServiceAccountPrincipal | None:
        if not self._pepper or not SERVICE_ACCOUNT_KEY_PATTERN.fullmatch(raw):
            return None
        digest = self._hash(raw)
        row = self.store.find_active_key(self.org_id, digest)
        if row is None or not hmac.compare_digest(digest, row.key_hash):
            return None
        return ServiceAccountPrincipal(id=row.service_account_id, org_id=row.org_id, key_id=row.id)


def is_service_account_path(path: str) -> bool:
    return path == SERVICE_ACCOUNT_PATH or path.startswith(SERVICE_ACCOUNT_PATH + "/")


def generate_api_key(kind: str) -> str:
    """Return a fresh plain API key: ``nk_<kind>_<32 random bytes base64url>``."""
    if kind not in VALID_KEY_KINDS:
        raise ValueError(f"invalid key kind: {kind!r}")
    return f"nk_{kind}_{secrets.token_urlsafe(32)}"


def parse_api_key(token: str) -> tuple[str, str] | None:
    """Parse ``nk_<kind>_<secret>`` and return ``(kind, secret)`` or None if malformed."""
    match = KEY_PATTERN.fullmatch(token)
    if not match:
        return None
    return match.group(1), match.group(2)


def key_prefix(plain_key: str) -> str:
    """First 8 characters of a plain key, safe to display in lists."""
    return plain_key[:KEY_PREFIX_LENGTH]


def hash_api_key(plain_key: str) -> str:
    """SHA-256 hex digest of a plain key — the only form persisted."""
    return hash_token(plain_key)


def extract_bearer_token(header: str | None) -> str | None:
    """Return the token from an ``Authorization: Bearer <token>`` header, or None."""
    if not header:
        return None
    parts = header.strip().split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
        return None
    return parts[1]


def authenticate_bearer(store: AuthStore, org_id: str, auth_header: str | None, now: datetime) -> Principal | None:
    """Authenticate an ``Authorization: Bearer`` header against ``store`` with no caching."""
    token = extract_bearer_token(auth_header)
    if token is None:
        return None
    parsed = parse_api_key(token)
    if parsed is None:
        return None
    kind, _ = parsed
    found = store.touch_api_key(org_id, hash_api_key(token), now)
    if found is None:
        return None
    api_key, user = found
    if api_key.kind != kind:
        return None
    return Principal(
        user=user,
        role=user.role,
        key_kind=api_key.kind,
        key_id=api_key.id,
        auth_method="api_key",
    )


def requester_for_api_key(
    store: AuthStore,
    org_id: str,
    plain_key: str,
    now: datetime | None = None,
) -> dict | None:
    """Resolve a plaintext personal/MCP key to the turn requester of its owner.

    The plaintext key is used only for authentication here and is never put into the
    returned object. Revoked, malformed, disabled-owner and unknown keys return None;
    API/MCP routes already refuse the turn because Bearer authentication failed.
    """
    checked_at = now or datetime.now(timezone.utc)
    principal = authenticate_bearer(store, org_id, f"Bearer {plain_key}", checked_at)
    if principal is None or principal.key_kind is None:
        return None
    return api_key_requester(
        principal.user.id,
        source="mcp" if principal.key_kind == "mcp" else "api",
    )


def is_https_request(request: Request) -> bool:
    """True when the reverse proxy forwarded the request over HTTPS."""
    forwarded = request.headers.get("x-forwarded-proto", "")
    first = forwarded.split(",", 1)[0].strip().lower()
    return first == "https"


def is_public_api_path(path: str) -> bool:
    return (
        path == "/api"
        or path.startswith("/api/")
        or path == "/admin"
        or path.startswith("/admin/")
        or path == "/connections"
        or path.startswith("/connections/")
        or is_service_account_path(path)
        or path == "/settings/usage"
        or path == "/mcp"
        or path.startswith("/mcp/")
    )


def is_rest_api_path(path: str) -> bool:
    return (
        path == "/api"
        or path.startswith("/api/")
        or path == "/admin"
        or path.startswith("/admin/")
        or path == "/connections"
        or path.startswith("/connections/")
        or is_service_account_path(path)
        or path == "/settings/usage"
    )


def is_mcp_path(path: str) -> bool:
    return path == "/mcp" or path.startswith("/mcp/")


def mcp_oauth_metadata_url(settings: Settings) -> str:
    """RFC 9728 OAuth Protected Resource Metadata URL for MCP browser sign-in."""
    return f"{settings.public_url}/.well-known/oauth-protected-resource"


def mcp_www_authenticate_header(settings: Settings) -> str:
    return f'Bearer resource_metadata="{mcp_oauth_metadata_url(settings)}"'


def mcp_oauth_challenge_response(settings: Settings, *, streamable: bool = False) -> Response:
    challenge = mcp_www_authenticate_header(settings)
    if streamable:
        challenge = f'Bearer resource_metadata="{mcp_oauth_metadata_url(settings)}/mcp/v2"'
    return error_response(
        401,
        ErrorCode.unauthenticated,
        "Authentication required. Sign in with OAuth.",
        headers={"WWW-Authenticate": challenge if settings.oidc_issuer else "Bearer"},
    )


def _has_full_route_match(app: FastAPI, scope: dict) -> bool:
    for route in iter_route_contexts(app.routes):
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return True
    return False


def allowed_methods_for_request(app: FastAPI, scope: dict) -> list[str]:
    """Return every HTTP method allowed for ``scope`` across all matching routes."""
    methods: set[str] = set()
    for route in iter_route_contexts(app.routes):
        match, _ = route.matches(scope)
        if match in (Match.FULL, Match.PARTIAL):
            route_methods = getattr(route, "methods", None) or ()
            methods.update(route_methods)
    return sorted(methods)


def enforce_request_auth(
    request: Request,
    settings: Settings,
    store: AuthStore,
    org_id: str,
    sessions: SessionService,
) -> Response | None:
    """Enforce HTTPS, Bearer authentication, and browser CSRF before routing.

    Sets ``request.state.principal`` on authenticated requests and returns an error
    ``Response`` when the request must be rejected, or ``None`` to continue.
    """
    path = request.url.path
    streamable_mcp = path.rstrip("/") == "/mcp/v2"
    request.state.principal = None

    if settings.is_https and is_public_api_path(path) and not is_https_request(request):
        return error_response(421, ErrorCode.invalid_argument, "HTTPS is required for the public API.")

    auth_header = request.headers.get("authorization")
    if auth_header is not None:
        principal = authenticate_bearer(store, org_id, auth_header, sessions.clock())
        if principal is None and is_mcp_path(path):
            bearer = extract_bearer_token(auth_header)
            if bearer is not None:
                found = sessions.current(bearer)
                if found and found[1].org_id == org_id:
                    web_session, user = found
                    principal = Principal(
                        user=user,
                        role=user.role,
                        key_kind=None,
                        auth_method=web_session.auth_method,
                        session_id=web_session.id,
                    )
                elif streamable_mcp and settings.oidc_issuer and bearer.count(".") == 2 and len(bearer) <= 8192:
                    try:
                        subject = sessions.oidc.verify_mcp_access_token(bearer, f"{settings.public_url}/mcp/v2")
                    except (OidcRejected, OidcUnavailable):
                        return mcp_oauth_challenge_response(settings, streamable=True)
                    user = store.get_oidc_user(org_id, settings.oidc_issuer, subject)
                    if user is not None and user.status == "active":
                        principal = Principal(user=user, role=user.role, auth_method="oidc")
        if principal is None:
            if streamable_mcp:
                return mcp_oauth_challenge_response(settings, streamable=True)
            return error_response(401, ErrorCode.unauthenticated, "Invalid or revoked API key.")
        if is_rest_api_path(path) and principal.key_kind == "mcp":
            return error_response(401, ErrorCode.unauthenticated, "MCP keys cannot be used on REST endpoints.")
        request.state.principal = principal
        return None

    if is_public_api_path(path):
        session_cookie = request.cookies.get(SESSION_COOKIE)
        if session_cookie:
            if not csrf_ok(request.method, request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
                return error_response(403, ErrorCode.permission_denied, "The CSRF token is missing or wrong.")
            found = sessions.current(session_cookie)
            if found:
                web_session, user = found
                request.state.principal = Principal(
                    user=user,
                    role=user.role,
                    key_kind=None,
                    auth_method=web_session.auth_method,
                    session_id=web_session.id,
                )
                return None
        if _has_full_route_match(request.app, request.scope):
            if path.rstrip("/") == "/mcp/v2":
                return mcp_oauth_challenge_response(settings, streamable=True)
            if is_mcp_path(path):
                return mcp_oauth_challenge_response(settings)
            return error_response(401, ErrorCode.unauthenticated, "Authentication required.")
        return None

    if not csrf_ok(request.method, request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
        return error_response(403, ErrorCode.permission_denied, "The CSRF token is missing or wrong.")
    return None
