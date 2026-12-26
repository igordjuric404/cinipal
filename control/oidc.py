"""OIDC authorization-code client with PKCE (S256) for one provider per organization."""

import json
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlencode, urlsplit

import jwt

from gateway.http import EgressConfig, EgressDeniedError, EgressHTTPClient

from .security import pkce_challenge
from .settings import Settings

ALGORITHMS = ["RS256", "PS256", "ES256"]
LEEWAY_S = 30
TIMEOUT_S = 10


class OidcRejected(Exception):
    """The provider or the ID token says no. The sign-in must not go on."""


class OidcUnavailable(Exception):
    """The provider did not answer in a usable way. A retry may work."""


@dataclass(frozen=True)
class Tokens:
    id_token: str | None
    refresh_token: str | None
    expires_in: int


@dataclass(frozen=True)
class Identity:
    issuer: str
    subject: str
    email: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could leave the egress allow list, so it is an error."""

    def redirect_request(self, *_args, **_kwargs):
        return None


def _transport(method: str, url: str, *, data: bytes | None = None, headers: dict | None = None) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT_S) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class OidcClient:
    def __init__(self, settings: Settings, transport=_transport):
        self.settings = settings
        issuer_host = urlsplit(settings.oidc_issuer).hostname
        hosts = (*([issuer_host] if issuer_host else []), *settings.oidc_extra_hosts)
        self._http = EgressHTTPClient(EgressConfig(hosts), transport=transport)
        self._lock = threading.Lock()
        self._metadata: dict | None = None
        self._keys: jwt.PyJWKSet | None = None

    def _call(self, method: str, url: str, form: dict | None = None) -> tuple[int, dict]:
        headers = {"Accept": "application/json"}
        data = None
        if form is not None:
            data = urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            status, body = self._http.request(method, url, data=data, headers=headers)
            parsed = json.loads(body)
        except EgressDeniedError as exc:
            raise OidcUnavailable(f"{exc}; add the host to CINIPAL_OIDC_EXTRA_HOSTS") from exc
        except (OSError, ValueError) as exc:
            raise OidcUnavailable("the sign-in provider did not answer with JSON") from exc
        if status >= 500 or not isinstance(parsed, dict):
            raise OidcUnavailable(f"the sign-in provider answered {status}")
        return status, parsed

    def metadata(self) -> dict:
        with self._lock:
            if self._metadata is None:
                issuer = self.settings.oidc_issuer
                status, body = self._call("GET", issuer.rstrip("/") + "/.well-known/openid-configuration")
                if status != 200 or body.get("issuer") != issuer:
                    raise OidcUnavailable("the provider's discovery document does not match CINIPAL_OIDC_ISSUER")
                if not all(body.get(k) for k in ("authorization_endpoint", "token_endpoint", "jwks_uri")):
                    raise OidcUnavailable("the provider's discovery document is incomplete")
                self._metadata = body
            return self._metadata

    def authorization_url(self, state: str, nonce: str, code_verifier: str) -> str:
        endpoint = self.metadata()["authorization_endpoint"]
        query = urlencode({
            "response_type": "code",
            "client_id": self.settings.oidc_client_id,
            "redirect_uri": self.settings.redirect_uri,
            "scope": self.settings.oidc_scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": pkce_challenge(code_verifier),
            "code_challenge_method": "S256",
        })
        return f"{endpoint}{'&' if urlsplit(endpoint).query else '?'}{query}"

    def exchange_code(self, code: str, code_verifier: str) -> Tokens:
        tokens = self._token_request({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.settings.redirect_uri,
            "code_verifier": code_verifier,
        })
        if not tokens.id_token:
            raise OidcRejected("the provider sent no ID token")
        return tokens

    def refresh(self, refresh_token: str) -> Tokens:
        return self._token_request({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def _token_request(self, form: dict) -> Tokens:
        form = {**form, "client_id": self.settings.oidc_client_id}
        if self.settings.oidc_client_secret:
            form["client_secret"] = self.settings.oidc_client_secret
        status, body = self._call("POST", self.metadata()["token_endpoint"], form)
        if status == 429 or body.get("error") == "temporarily_unavailable":
            raise OidcUnavailable("the sign-in provider is busy")
        if status != 200:
            raise OidcRejected("the provider refused the token request")
        try:
            expires_in = max(60, int(body.get("expires_in", 300)))
        except (TypeError, ValueError):
            expires_in = 300
        return Tokens(body.get("id_token"), body.get("refresh_token"), expires_in)

    def _signing_key(self, kid: str | None):
        def find():
            keys = self._keys.keys if self._keys else []
            if kid is None:
                return keys[0].key if len(keys) == 1 else None
            return next((k.key for k in keys if k.key_id == kid), None)

        with self._lock:
            key = find()
        if key is not None:
            return key
        # An unknown key id means the provider rotated its keys: read them again once.
        _status, body = self._call("GET", self.metadata()["jwks_uri"])
        try:
            keys = jwt.PyJWKSet.from_dict(body)
        except jwt.PyJWTError as exc:
            raise OidcUnavailable("the provider's signing keys are unusable") from exc
        with self._lock:
            self._keys = keys
            return find()

    def verify_id_token(self, id_token: str, nonce: str, now: datetime) -> Identity:
        try:
            key = self._signing_key(jwt.get_unverified_header(id_token).get("kid"))
            if key is None:
                raise OidcRejected("the ID token is signed with an unknown key")
            claims = jwt.decode(
                id_token, key, algorithms=ALGORITHMS,
                audience=self.settings.oidc_client_id, issuer=self.settings.oidc_issuer,
                # exp is checked below against the caller's clock.
                options={"require": ["iss", "aud", "exp", "iat", "sub"], "verify_exp": False, "verify_iat": False},
            )
            expired = float(claims["exp"]) + LEEWAY_S <= now.timestamp()
        except (jwt.PyJWTError, TypeError, ValueError) as exc:
            raise OidcRejected("the ID token is not valid") from exc
        if expired:
            raise OidcRejected("the ID token is expired")
        if claims.get("nonce") != nonce:
            raise OidcRejected("the ID token nonce does not match")
        if isinstance(claims["aud"], list) and len(claims["aud"]) > 1 \
                and claims.get("azp") != self.settings.oidc_client_id:
            raise OidcRejected("the ID token was issued to another client")
        email = claims.get("email")
        if not isinstance(email, str) or not email:
            raise OidcRejected("the provider sent no email address; add the email scope")
        return Identity(claims["iss"], claims["sub"], email)

    def verify_mcp_access_token(self, token: str, resource: str) -> str:
        """Accept signed access tokens issued specifically to the MCP resource."""
        try:
            header = jwt.get_unverified_header(token)
            if str(header.get("typ", "")).lower() not in ("at+jwt", "application/at+jwt"):
                raise OidcRejected("Expected an OAuth access token.")
            if header.get("alg") not in ALGORITHMS:
                raise OidcRejected("Unsupported token algorithm.")
            key = self._signing_key(header.get("kid"))
            if key is None:
                raise OidcRejected("Unknown token signing key.")
            claims = jwt.decode(
                token, key, algorithms=ALGORITHMS, audience=resource, issuer=self.settings.oidc_issuer,
                options={"require": ["iss", "aud", "exp", "iat", "sub", "jti", "client_id"]},
            )
        except (jwt.PyJWTError, ValueError, TypeError) as exc:
            raise OidcRejected("Invalid OAuth access token.") from exc
        scope = claims.get("scope")
        if not isinstance(scope, str) or self.settings.mcp_oauth_scope not in scope.split():
            raise OidcRejected("The token lacks the MCP scope.")
        return claims["sub"]
