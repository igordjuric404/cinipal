"""Authentication to external MCP servers (M02-14): the ``auth`` object of an ``mcp`` connection.

Each method is an ``httpx.Auth``, the hook the official MCP SDK's transports take. Secrets are loaded
when a request is sent, and Authlib does the OAuth2 token calls.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import httpx
from authlib.integrations.base_client import OAuthError
from authlib.integrations.httpx_client import OAuth2Client

from secrets_store import SECRET_NAME_RE, SecretStore

from .inject import REDACTED, resolve_mcp_auth_headers

NONE = "none"
TOKEN = "token"
CUSTOM_HEADER = "custom_header"
OIDC = "oidc_client_credentials"
OAUTH = "oauth"

# (required fields, optional fields) besides "type".
_FIELDS = {
    NONE: ((), ()),
    TOKEN: (("token",), ()),
    CUSTOM_HEADER: (("header", "value"), ()),
    OIDC: (("token_url", "client_id", "client_secret"), ("scope",)),
    OAUTH: ((), ("scope", "token_url", "client_id", "client_secret", "authorization_url")),
}
_TYPE_ALIASES = {
    "oidc": OIDC,
    "custom": CUSTOM_HEADER,
}
_SECRET_FIELDS = ("token", "value", "client_secret")
_HEADER_NAME_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
OAUTH_CLIENT_SECRET_NAME = "OAUTH_CLIENT"
OAUTH_TOKEN_SECRET_NAME = "OAUTH_TOKEN"
EXPIRY_MARGIN_S = 60.0


class McpAuthError(RuntimeError):
    """No credential could be obtained. The text never holds a secret value."""


def canonical_auth_type(kind: Any) -> str:
    """Map ticket names (oidc, custom) onto the internal auth.type values."""
    if kind in _FIELDS:
        return str(kind)
    if kind in _TYPE_ALIASES:
        return _TYPE_ALIASES[kind]
    raise ValueError(f"auth.type must be one of {', '.join((*_FIELDS, *_TYPE_ALIASES))}")


def validate_auth(auth: Mapping[str, Any]) -> None:
    """Refuse a malformed ``auth`` object, and any secret written into it in plain text."""
    kind = canonical_auth_type(auth.get("type"))
    required, optional = _FIELDS[kind]
    missing = [name for name in required if name not in auth]
    if missing:
        raise ValueError(f"auth type {kind} needs {', '.join(missing)}")
    extra = sorted(set(auth) - {"type", *required, *optional})
    if extra:
        raise ValueError(f"auth type {kind} does not take {', '.join(extra)}")
    for name, value in auth.items():
        if name == "type":
            continue
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"auth.{name} must be non-empty text")
        if name in _SECRET_FIELDS:
            if not (value.startswith("$.load.") and SECRET_NAME_RE.fullmatch(value.removeprefix("$.load."))):
                raise ValueError(f"auth.{name} must be a secret placeholder, $.load.<NAME>")
    if kind == CUSTOM_HEADER and not _HEADER_NAME_RE.fullmatch(auth["header"]):
        raise ValueError("auth.header is not a valid header name")
    if kind == OIDC or (kind == OAUTH and "token_url" in auth):
        from .mcp_config import require_https_endpoint
        require_https_endpoint(auth["token_url"], "auth.token_url")
    if kind == OAUTH and "authorization_url" in auth:
        from .mcp_config import require_https_endpoint
        require_https_endpoint(auth["authorization_url"], "auth.authorization_url")


class McpAuth(httpx.Auth):
    """Base class. ``secrets`` holds the values used so far, so that replies can be scrubbed."""

    def __init__(self) -> None:
        self.secrets: set[str] = set()

    def scrub(self, text: str) -> str:
        for value in sorted(self.secrets, key=len, reverse=True):
            for form in (value, json.dumps(value)[1:-1]):
                text = text.replace(form, REDACTED)
        return text


Loader = Callable[[Mapping[str, str]], dict[str, str]]


class HeaderAuth(McpAuth):
    """One header from a template such as ``Bearer $.load.TOKEN``."""

    def __init__(self, header: str, prefix: str, placeholder: str, load: Loader):
        super().__init__()
        self._header, self._prefix, self._placeholder, self._load = header, prefix, placeholder, load

    def auth_flow(self, request: httpx.Request) -> Iterator[httpx.Request]:
        value = self._load({self._header: self._placeholder})[self._header]
        self.secrets.add(value)
        request.headers[self._header] = self._prefix + value
        yield request


class TokenCache:
    """Client-credentials access tokens, in memory only, until they expire."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tokens: dict[tuple, tuple[str, float]] = {}

    def get(self, key: tuple, now: float) -> str | None:
        with self._lock:
            token, expires = self._tokens.get(key, (None, 0.0))
        return token if now < expires - EXPIRY_MARGIN_S else None

    def put(self, key: tuple, token: str, expires: float) -> None:
        with self._lock:
            self._tokens[key] = (token, expires)


TOKEN_CACHE = TokenCache()


def oauth_client(check_url: Callable[[str], None], timeout_s: float, **kwargs: Any) -> OAuth2Client:
    """An Authlib client whose every request is checked before it is sent."""
    return OAuth2Client(
        timeout=timeout_s, event_hooks={"request": [lambda request: check_url(str(request.url))]}, **kwargs,
    )


def request_token(fetch: Callable[[], Mapping[str, Any]]) -> Mapping[str, Any]:
    """Run one Authlib token call. The server's reply is not quoted: it may echo a credential."""
    try:
        token = fetch()
    except (OAuthError, httpx.HTTPError, ValueError) as exc:
        raise McpAuthError(f"the token request failed: {type(exc).__name__}") from None
    if not isinstance(token.get("access_token"), str) or not token["access_token"]:
        raise McpAuthError("the token endpoint returned no access token")
    return token


class ClientCredentialsAuth(McpAuth):
    def __init__(
        self,
        auth: Mapping[str, str],
        load: Loader,
        *,
        scope_key: tuple,
        check_url: Callable[[str], None],
        timeout_s: float,
        clock: Callable[[], float] = time.monotonic,
        cache: TokenCache = TOKEN_CACHE,
    ):
        super().__init__()
        self._auth, self._load, self._scope_key = dict(auth), load, scope_key
        self._check_url, self._timeout_s, self._clock, self._cache = check_url, timeout_s, clock, cache

    def auth_flow(self, request: httpx.Request) -> Iterator[httpx.Request]:
        token = self._token()
        self.secrets.add(token)
        request.headers["Authorization"] = f"Bearer {token}"
        yield request

    def _token(self) -> str:
        auth = self._auth
        secret = self._load({"secret": auth["client_secret"]})["secret"]
        self.secrets.add(secret)
        key = (*self._scope_key, auth["token_url"], auth["client_id"], auth.get("scope"),
               hashlib.sha256(secret.encode()).hexdigest())
        now = self._clock()
        cached = self._cache.get(key, now)
        if cached is not None:
            return cached
        with oauth_client(self._check_url, self._timeout_s, client_id=auth["client_id"], client_secret=secret,
                          scope=auth.get("scope")) as client:
            token = request_token(lambda: client.fetch_token(auth["token_url"], grant_type="client_credentials"))
        lifetime = float(token.get("expires_in") or 0)
        if lifetime > 0:
            self._cache.put(key, token["access_token"], now + lifetime)
        return token["access_token"]


class OAuthSecrets:
    """The OAuth registration and tokens of one connection, kept in ``secrets`` under ``mcp_auth``."""

    def __init__(self, secret_store: SecretStore, org_id: str, connection_id: str):
        self._store, self._org_id, self._connection_id = secret_store, org_id, connection_id

    def load(self, name: str) -> dict[str, Any] | None:
        record = self._store.active_secret(self._connection_id, "mcp_auth", org=self._org_id, name=name)
        if record is None:
            return None
        return json.loads(self._store.get_for_use(record.id, "mcp_client", org_id=self._org_id))

    def save(self, name: str, value: Mapping[str, Any]) -> None:
        self._store.put(self._org_id, self._connection_id, "mcp_auth", json.dumps(dict(value)), name=name)

    def token_for(self, server_url: str) -> dict[str, Any] | None:
        """The stored token, only if it was issued for this server URL."""
        record = self.load(OAUTH_TOKEN_SECRET_NAME)
        return record if record is not None and record["server_url"] == server_url else None


class OAuthAuth(McpAuth):
    """The stored authorization-code token, refreshed when it has expired."""

    def __init__(
        self,
        server_url: str,
        secrets: OAuthSecrets,
        *,
        check_url: Callable[[str], None],
        timeout_s: float,
        clock: Callable[[], float] = time.time,
    ):
        super().__init__()
        self._server_url, self._stored = server_url, secrets
        self._check_url, self._timeout_s, self._clock = check_url, timeout_s, clock

    def auth_flow(self, request: httpx.Request) -> Iterator[httpx.Request]:
        record = self._stored.token_for(self._server_url)
        if record is None:
            raise McpAuthError("OAuth authorization is required; start it from the web app")
        if record["expires_at"] is not None and self._clock() >= record["expires_at"] - EXPIRY_MARGIN_S:
            record = self._refresh(record)
        self.secrets.update(value for value in (record["access_token"], record["refresh_token"]) if value)
        request.headers["Authorization"] = f"Bearer {record['access_token']}"
        yield request

    def _refresh(self, record: dict[str, Any]) -> dict[str, Any]:
        if not record["refresh_token"]:
            raise McpAuthError("the OAuth token expired; authorize again from the web app")
        from .mcp_config import require_https_endpoint
        require_https_endpoint(record["token_endpoint"], "token_endpoint")
        with oauth_client(self._check_url, self._timeout_s, client_id=record["client_id"],
                          client_secret=record["client_secret"],
                          token_endpoint_auth_method=record["auth_method"]) as client:
            token = request_token(lambda: client.refresh_token(
                record["token_endpoint"], refresh_token=record["refresh_token"], resource=self._server_url,
            ))
        record = {**record, **token_fields(token, self._clock(), record["refresh_token"])}
        self._stored.save(OAUTH_TOKEN_SECRET_NAME, record)
        return record


def token_fields(token: Mapping[str, Any], now: float, refresh_token: str | None = None) -> dict[str, Any]:
    lifetime = token.get("expires_in")
    return {
        "access_token": token["access_token"],
        "refresh_token": token.get("refresh_token") or refresh_token,
        "expires_at": None if lifetime is None else now + float(lifetime),
    }


def build_auth(
    config: Mapping[str, Any],
    *,
    org_id: str,
    connection_id: str | None,
    secret_store: SecretStore | None,
    check_url: Callable[[str], None],
    timeout_s: float = 30.0,
) -> McpAuth | None:
    """The auth hook for one connection config, or None for ``none``."""
    if config.get("auth"):
        auth = dict(config["auth"])
    elif config.get("auth_type"):
        auth = {"type": config["auth_type"]}
        if canonical_auth_type(auth["type"]) == TOKEN:
            auth["token"] = "$.load.TOKEN"
    else:
        auth = {"type": NONE}
    validate_auth(auth)
    kind = canonical_auth_type(auth["type"])
    auth["type"] = kind
    if kind == NONE:
        return None

    def load(templates: Mapping[str, str]) -> dict[str, str]:
        return resolve_mcp_auth_headers(secret_store, org_id, connection_id, templates).apply({})

    if kind == TOKEN:
        return HeaderAuth("Authorization", "Bearer ", auth["token"], load)
    if kind == CUSTOM_HEADER:
        return HeaderAuth(auth["header"], "", auth["value"], load)
    if kind == OIDC or (kind == OAUTH and auth.get("token_url") and auth.get("client_id") and auth.get("client_secret")):
        return ClientCredentialsAuth(auth, load, scope_key=(org_id, connection_id), check_url=check_url,
                                     timeout_s=timeout_s)
    if secret_store is None or not connection_id:
        raise McpAuthError("OAuth needs a saved connection and the secret store")
    return OAuthAuth(config["url"], OAuthSecrets(secret_store, org_id, connection_id), check_url=check_url,
                     timeout_s=timeout_s)
