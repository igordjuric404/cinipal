"""Settings of the control-plane service, read once from the environment."""

import base64
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
DEFAULT_WEB_DIST = Path(__file__).resolve().parent / "web" / "dist"


@dataclass(frozen=True)
class Settings:
    public_url: str = "http://localhost:3100"
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_scopes: str = "openid email profile"
    mcp_oauth_scope: str = "cinipal:mcp"
    oidc_extra_hosts: tuple[str, ...] = ()
    session_ttl: timedelta = timedelta(minutes=30)
    session_max: timedelta = timedelta(hours=12)
    dev_insecure_cookies: bool = False
    kek: bytes | None = None
    web_dist: Path = DEFAULT_WEB_DIST
    connector_service_key: str = ""
    service_account_key_pepper: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        parts = urlsplit(self.public_url)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise ValueError("CINIPAL_PUBLIC_URL must be an http or https URL")
        if self.dev_insecure_cookies and parts.hostname not in LOCAL_HOSTS:
            raise ValueError("CINIPAL_DEV_INSECURE_COOKIES=1 is only allowed when CINIPAL_PUBLIC_URL is on localhost")
        if self.session_ttl <= timedelta(0):
            raise ValueError("CINIPAL_SESSION_TTL_MIN must be positive")
        if self.oidc_issuer and not self.dev_insecure_cookies and urlsplit(self.oidc_issuer).scheme != "https":
            raise ValueError("CINIPAL_OIDC_ISSUER must use https")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if env is None else env

        def get(key: str, default: str = "") -> str:
            return env.get(key, "").strip() or default

        return cls(
            public_url=get("CINIPAL_PUBLIC_URL", cls.public_url).rstrip("/"),
            oidc_issuer=get("CINIPAL_OIDC_ISSUER"),
            oidc_client_id=get("CINIPAL_OIDC_CLIENT_ID"),
            oidc_client_secret=get("CINIPAL_OIDC_CLIENT_SECRET"),
            oidc_scopes=get("CINIPAL_OIDC_SCOPES", cls.oidc_scopes),
            mcp_oauth_scope=get("CINIPAL_MCP_OAUTH_SCOPE", cls.mcp_oauth_scope),
            oidc_extra_hosts=tuple(h.strip() for h in get("CINIPAL_OIDC_EXTRA_HOSTS").split(",") if h.strip()),
            session_ttl=timedelta(minutes=int(get("CINIPAL_SESSION_TTL_MIN", "30"))),
            dev_insecure_cookies=get("CINIPAL_DEV_INSECURE_COOKIES") == "1",
            kek=read_kek(get("CINIPAL_KEK_PATH")),
            web_dist=Path(get("CINIPAL_WEB_DIST", str(DEFAULT_WEB_DIST))),
            connector_service_key=get("CINIPAL_CONNECTOR_SERVICE_KEY"),
            service_account_key_pepper=get("CINIPAL_SERVICE_ACCOUNT_KEY_PEPPER"),
        )

    @property
    def is_https(self) -> bool:
        return self.public_url.startswith("https://")

    @property
    def secure_cookies(self) -> bool:
        return not self.dev_insecure_cookies

    @property
    def redirect_uri(self) -> str:
        return f"{self.public_url}/auth/oidc/callback"

    @property
    def sign_in_problem(self) -> str | None:
        """Why nobody can sign in with this configuration, or None."""
        if not (self.oidc_issuer and self.oidc_client_id):
            return "No sign-in provider is enabled for this organization."
        if not self.is_https and not self.dev_insecure_cookies:
            return "Sign-in needs HTTPS. Set CINIPAL_PUBLIC_URL to an https address."
        return None


def read_kek(path: str) -> bytes | None:
    """The 32-byte key-encryption key (base64 in a mounted secret), or None when it is not set."""
    if not path or not Path(path).is_file():
        return None
    raw = Path(path).read_bytes().strip()
    if not raw:
        return None
    key = base64.b64decode(raw, validate=True)
    if len(key) != 32:
        raise ValueError("the key-encryption key must be 32 bytes, base64 encoded")
    return key
