"""M11-11 MCP server config: auth_type, tool_call_timeout_ms, and HTTPS OAuth endpoints.

The M02 connection plugin stores the same fields under ``auth`` and ``timeout_ms``. This module
accepts both shapes, fills the ticket defaults, and writes a canonical config the shared client uses.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from .mcp_auth import CUSTOM_HEADER, NONE, OAUTH, OIDC, TOKEN
from .mcp_client import DEFAULT_CALL_TIMEOUT_MS, check_timeout_ms

AUTH_TYPES = ("token", "oauth", "oidc", "custom", "none")
_TO_INTERNAL = {
    "token": TOKEN,
    "oauth": OAUTH,
    "oidc": OIDC,
    "oidc_client_credentials": OIDC,
    "custom": CUSTOM_HEADER,
    "custom_header": CUSTOM_HEADER,
    "none": NONE,
}
_TO_AUTH_TYPE = {
    TOKEN: "token",
    OAUTH: "oauth",
    OIDC: "oidc",
    CUSTOM_HEADER: "custom",
    NONE: "none",
}
_LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1"})
_HTTPS_FIELDS = ("authorization_url", "token_url", "authorization_endpoint", "token_endpoint")


def require_https_endpoint(url: str, field: str = "endpoint") -> None:
    """Authorization and token endpoints must be https. Loopback http is allowed for local tests."""
    parts = urlsplit(str(url))
    host = (parts.hostname or "").lower()
    if parts.scheme == "https" and parts.netloc:
        return
    if parts.scheme == "http" and host in _LOOPBACK:
        return
    raise ValueError(f"{field} must use https")


def timeout_ms_of(config: Mapping[str, Any]) -> int:
    if "tool_call_timeout_ms" in config:
        return check_timeout_ms(config["tool_call_timeout_ms"])
    if "timeout_ms" in config:
        return check_timeout_ms(config["timeout_ms"])
    return DEFAULT_CALL_TIMEOUT_MS


def normalize_mcp_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Fill M11 defaults and reject unknown auth types, bad timeouts, and http OAuth endpoints."""
    out = dict(config)
    auth = dict(out["auth"]) if isinstance(out.get("auth"), Mapping) else None
    raw_type = out.get("auth_type")
    if raw_type is None and auth is not None:
        raw_type = auth.get("type")
        if raw_type is None:
            raise ValueError("auth.type must be one of token, oauth, oidc, custom, none")
    if raw_type is None:
        raw_type = "token"
    if raw_type not in _TO_INTERNAL:
        raise ValueError(f"unknown auth_type {raw_type!r}")
    internal = _TO_INTERNAL[str(raw_type)]
    auth_type = _TO_AUTH_TYPE[internal]
    if auth is None:
        auth = {"type": internal}
    else:
        auth["type"] = internal
    if internal == TOKEN:
        auth.setdefault("token", "$.load.TOKEN")
    timeout = timeout_ms_of(out)
    out["auth_type"] = auth_type
    out["auth"] = auth
    out["tool_call_timeout_ms"] = timeout
    out["timeout_ms"] = timeout
    _check_https_fields(out)
    _check_https_fields(auth)
    return out


def _check_https_fields(values: Mapping[str, Any]) -> None:
    for field in _HTTPS_FIELDS:
        if field in values and values[field]:
            require_https_endpoint(str(values[field]), field)
