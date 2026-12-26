"""Server side of the MCP OAuth flow (M02-14): discovery, dynamic registration, PKCE and code exchange.

Only the web app calls this (control/api/connections.py). Metadata models and discovery URLs come from
the official MCP SDK, and the PKCE and token mechanics from Authlib.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx
from authlib.common.security import generate_token
from mcp.client.auth import OAuthFlowError
from mcp.client.auth.utils import (
    build_oauth_authorization_server_metadata_discovery_urls,
    build_protected_resource_metadata_discovery_urls,
    create_client_registration_request,
    extract_resource_metadata_from_www_auth,
    extract_scope_from_www_auth,
    get_client_metadata_scopes,
    validate_metadata_issuer,
)
from mcp.shared.auth import OAuthClientMetadata, OAuthMetadata, ProtectedResourceMetadata
from mcp.shared.auth_utils import check_resource_allowed
from pydantic import BaseModel, ValidationError

from .mcp_auth import (
    OAUTH_CLIENT_SECRET_NAME,
    OAUTH_TOKEN_SECRET_NAME,
    McpAuthError,
    OAuthSecrets,
    oauth_client,
    request_token,
    token_fields,
)
from .mcp_config import require_https_endpoint

FLOW_TTL_S = 600
TIMEOUT_S = 30.0


@dataclass(frozen=True)
class PendingFlow:
    """One started authorization, waiting for the browser to come back."""

    org_id: str
    connection_id: str
    browser_token: str
    server_url: str
    redirect_uri: str
    token_endpoint: str
    client: dict[str, Any]
    code_verifier: str


class PendingFlows:
    """Started flows by ``state``. Each is used once. A restart drops them, and the user starts again."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._flows: dict[str, tuple[PendingFlow, float]] = {}

    def put(self, state: str, flow: PendingFlow) -> None:
        with self._lock:
            now = self._clock()
            self._flows = {key: item for key, item in self._flows.items() if item[1] > now}
            self._flows[state] = (flow, now + FLOW_TTL_S)

    def take(self, state: str, browser_token: str) -> PendingFlow | None:
        with self._lock:
            flow, expires = self._flows.get(state, (None, 0.0))
            if flow is None or flow.browser_token != browser_token:
                return None
            del self._flows[state]
        return flow if expires > self._clock() else None


def _first_metadata(http: httpx.Client, urls: list[str], model: type[BaseModel]):
    for url in urls:
        response = http.get(url)
        if response.status_code == 200:
            try:
                return model.model_validate_json(response.content)
            except ValidationError:
                continue
    return None


def _discover(http: httpx.Client, server_url: str) -> tuple[OAuthMetadata, str | None]:
    """The authorization server's metadata, and the scope to ask for."""
    challenge = http.post(server_url, json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                          headers={"Accept": "application/json, text/event-stream"})
    hinted = extract_resource_metadata_from_www_auth(challenge)
    resource = _first_metadata(
        http, build_protected_resource_metadata_discovery_urls(hinted, server_url), ProtectedResourceMetadata,
    )
    if resource is not None and not check_resource_allowed(server_url, str(resource.resource)):
        raise McpAuthError("the protected resource metadata is for a different server")
    issuer = str(resource.authorization_servers[0]) if resource is not None else None
    metadata = _first_metadata(
        http, build_oauth_authorization_server_metadata_discovery_urls(issuer, server_url), OAuthMetadata,
    )
    if metadata is None:
        raise McpAuthError("no OAuth authorization server metadata was found")
    if issuer is not None:
        try:
            validate_metadata_issuer(metadata, issuer)
        except OAuthFlowError:
            raise McpAuthError("the authorization server metadata names another issuer") from None
    methods = metadata.code_challenge_methods_supported
    if methods is not None and "S256" not in methods:
        raise McpAuthError("the authorization server does not support PKCE with S256")
    scope = get_client_metadata_scopes(extract_scope_from_www_auth(challenge), resource, metadata)
    return metadata, scope


def _register(
    http: httpx.Client, metadata: OAuthMetadata, secrets: OAuthSecrets, redirect_uri: str, scope: str | None,
) -> dict[str, Any]:
    """The client registration for this server: the stored one, or a new dynamic registration."""
    issuer = str(metadata.issuer)
    stored = secrets.load(OAUTH_CLIENT_SECRET_NAME)
    if stored is not None and (stored["issuer"], stored["redirect_uri"]) == (issuer, redirect_uri):
        return stored
    if metadata.registration_endpoint is None:
        raise McpAuthError("the authorization server does not offer dynamic client registration")
    wanted = OAuthClientMetadata(
        redirect_uris=[redirect_uri], client_name="Cinipal", token_endpoint_auth_method="none",
        grant_types=["authorization_code", "refresh_token"], response_types=["code"], scope=scope,
    )
    response = http.send(create_client_registration_request(metadata, wanted, issuer))
    if response.status_code not in (200, 201):
        raise McpAuthError(f"client registration answered HTTP {response.status_code}")
    try:
        reply = response.json()
        client_id = reply["client_id"]
    except (ValueError, KeyError, TypeError):
        raise McpAuthError("client registration returned no client id") from None
    client_secret = reply.get("client_secret")
    client = {
        "issuer": issuer,
        "redirect_uri": redirect_uri,
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_method": reply.get("token_endpoint_auth_method") or ("client_secret_basic" if client_secret else "none"),
    }
    secrets.save(OAUTH_CLIENT_SECRET_NAME, client)
    return client


def start_flow(
    *,
    org_id: str,
    connection_id: str,
    server_url: str,
    scope: str | None,
    redirect_uri: str,
    browser_token: str,
    secrets: OAuthSecrets,
    flows: PendingFlows,
    check_url: Callable[[str], None],
) -> str:
    """Discover and register, then return the URL the browser must open."""
    hooks = {"request": [lambda request: check_url(str(request.url))]}
    try:
        with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False, event_hooks=hooks) as http:
            metadata, offered = _discover(http, server_url)
            require_https_endpoint(str(metadata.authorization_endpoint), "authorization_endpoint")
            require_https_endpoint(str(metadata.token_endpoint), "token_endpoint")
            scope = scope or offered
            client = _register(http, metadata, secrets, redirect_uri, scope)
    except httpx.HTTPError as exc:
        raise McpAuthError(f"the authorization server could not be reached: {type(exc).__name__}") from None
    verifier = generate_token(48)
    with oauth_client(check_url, TIMEOUT_S, client_id=client["client_id"], redirect_uri=redirect_uri,
                      scope=scope, code_challenge_method="S256") as authlib:
        url, state = authlib.create_authorization_url(
            str(metadata.authorization_endpoint), code_verifier=verifier, resource=server_url,
        )
    flows.put(state, PendingFlow(org_id, connection_id, browser_token, server_url, redirect_uri,
                                 str(metadata.token_endpoint), client, verifier))
    return url


def finish_flow(flow: PendingFlow, code: str, secrets: OAuthSecrets, *, check_url: Callable[[str], None]) -> None:
    """Exchange the code with the PKCE verifier and store the tokens."""
    client = flow.client
    with oauth_client(check_url, TIMEOUT_S, client_id=client["client_id"], client_secret=client["client_secret"],
                      redirect_uri=flow.redirect_uri, token_endpoint_auth_method=client["auth_method"]) as authlib:
        require_https_endpoint(flow.token_endpoint, "token_endpoint")
        token = request_token(lambda: authlib.fetch_token(
            flow.token_endpoint, grant_type="authorization_code", code=code, code_verifier=flow.code_verifier,
            resource=flow.server_url,
        ))
    secrets.save(OAUTH_TOKEN_SECRET_NAME, {
        "server_url": flow.server_url,
        "token_endpoint": flow.token_endpoint,
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
        "auth_method": client["auth_method"],
        **token_fields(token, time.time()),
    })
