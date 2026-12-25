"""HTTP client wrapper with the Cinipal egress allow list.

The admin-owned configuration key is ``domainAllowList``. It holds exact host names
and ``*.suffix`` patterns. By decision D18 an empty or omitted list denies egress;
only the explicit boolean ``allowAllDomains`` flag opts in to the legacy behaviour.
The config object is immutable and this module exposes no mutation path for agents.
"""

from __future__ import annotations

import ipaddress
import ssl
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

MIN_TLS_VERSION = ssl.TLSVersion.TLSv1_2

Transport = Callable[..., Any]
EventWriter = Callable[[dict[str, str]], None]


class EgressDeniedError(PermissionError):
    """Raised before a socket opens when the egress policy refuses a host."""

    def __init__(self, host: str, reason: str):
        self.host = host
        self.reason = reason
        super().__init__(f"egress denied for host {host!r}: {reason}")


@dataclass(frozen=True)
class EgressConfig:
    """Admin-set egress settings. Instances are immutable once handed to a client."""

    domain_allow_list: tuple[str, ...] = ()
    allow_all_domains: bool = False

    def __post_init__(self) -> None:
        patterns = tuple(self.domain_allow_list)
        for pattern in patterns:
            _validate_pattern(pattern)
        object.__setattr__(self, "domain_allow_list", patterns)

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> "EgressConfig":
        """Build config from the admin-owned declarative/settings mapping."""
        raw_patterns = values.get("domainAllowList")
        if raw_patterns is None:
            patterns: tuple[str, ...] = ()
        elif isinstance(raw_patterns, str) or not isinstance(raw_patterns, (list, tuple)):
            raise ValueError("domainAllowList must be a list of host patterns")
        else:
            patterns = tuple(raw_patterns)
        return cls(patterns, allow_all_domains=values.get("allowAllDomains") is True)


def _normalise_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if host.startswith("[") and host.endswith("]"):
        return host[1:-1]
    return host


def _validate_pattern(pattern: str) -> None:
    if not isinstance(pattern, str) or not pattern.strip():
        raise ValueError("domainAllowList entries must be non-empty host patterns")
    if any(char.isspace() for char in pattern) or "/" in pattern or "@" in pattern:
        raise ValueError(f"invalid host pattern {pattern!r}")
    if pattern.startswith("*."):
        suffix = pattern[2:]
        if not suffix or "*" in suffix:
            raise ValueError(f"invalid wildcard host pattern {pattern!r}")
    elif "*" in pattern:
        raise ValueError("wildcards are supported only as '*.suffix' patterns")
    if pattern.count(":") == 1:
        raise ValueError("host patterns must not include a port")


def _ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def is_localhost(host: str) -> bool:
    """Return True only for loopback hosts where plain HTTP is permitted."""
    normalised = _normalise_host(host)
    if normalised == "localhost":
        return True
    ip = _ip_literal(normalised)
    return ip is not None and ip.is_loopback


def build_tls_context(*, cafile: str | None = None) -> ssl.SSLContext:
    """Create an outbound SSLContext enforcing TLS 1.2 or later (REQ-DEP-161)."""
    ctx = ssl.create_default_context(cafile=cafile)
    ctx.minimum_version = MIN_TLS_VERSION
    return ctx


def _urllib_transport(method: str, url: str, **kwargs: Any) -> Any:
    timeout = kwargs.pop("timeout", 30)
    ssl_context = kwargs.pop("ssl_context", None)
    request = urllib.request.Request(
        url,
        data=kwargs.pop("data", None),
        headers=kwargs.pop("headers", {}),
        method=method,
    )
    if urlsplit(url).scheme == "https":
        ctx = ssl_context or build_tls_context()
        if ctx.minimum_version < MIN_TLS_VERSION:
            raise ValueError("outbound TLS context must require TLS 1.2 or later")
        return urllib.request.urlopen(request, timeout=timeout, context=ctx)
    return urllib.request.urlopen(request, timeout=timeout)


class EgressHTTPClient:
    """HTTP client that checks the destination host and TLS policy before calling its transport."""

    def __init__(
        self,
        config: EgressConfig | None = None,
        *,
        transport: Transport | None = None,
        event_writer: EventWriter | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ):
        self.config = config or EgressConfig()
        self._transport = transport or _urllib_transport
        self._event_writer = event_writer
        if ssl_context is not None and ssl_context.minimum_version < MIN_TLS_VERSION:
            raise ValueError("ssl_context minimum_version must be TLS 1.2 or later")
        self._ssl_context = ssl_context or build_tls_context()
        self._events: list[dict[str, str]] = []
        self._exact_hosts: set[str] = set()
        self._suffixes: list[str] = []
        for pattern in self.config.domain_allow_list:
            normalised = _normalise_host(pattern)
            if normalised.startswith("*."):
                self._suffixes.append(normalised[2:])
            else:
                self._exact_hosts.add(normalised)

    @property
    def events(self) -> tuple[dict[str, str], ...]:
        return tuple(self._events)

    @property
    def ssl_context(self) -> ssl.SSLContext:
        return self._ssl_context

    def request(self, method: str, url: str, **kwargs: Any) -> Any:
        scheme, host = self._parse_url(url)
        self._check_host(host)
        self._check_scheme(scheme, host)
        return self._transport(method, url, **kwargs)

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Any:
        return self.request("POST", url, **kwargs)

    @staticmethod
    def _parse_url(url: str) -> tuple[str, str]:
        try:
            parts = urlsplit(url)
            host = parts.hostname
        except ValueError as exc:
            raise ValueError(f"invalid HTTP URL: {exc}") from exc
        if parts.scheme not in {"http", "https"}:
            raise ValueError("egress URLs must use http or https")
        if not host:
            raise ValueError("egress URL has no host")
        return parts.scheme, _normalise_host(host)

    @classmethod
    def _host_from_url(cls, url: str) -> str:
        return cls._parse_url(url)[1]

    def _check_scheme(self, scheme: str, host: str) -> None:
        if scheme == "http" and not is_localhost(host):
            self._refuse(host, "plain http is refused for non-localhost destinations; TLS 1.2+ is required")

    def _check_host(self, host: str) -> None:
        if host in self._exact_hosts:
            return

        ip = _ip_literal(host)
        if ip is not None:
            kind = "private IP literal" if ip.is_private else "IP literal"
            self._refuse(host, f"{kind} is not explicitly listed")
        elif self.config.allow_all_domains:
            return
        elif not self.config.domain_allow_list:
            self._refuse(host, "domainAllowList is empty and allowAllDomains is not enabled")
        elif any(host.endswith(f".{suffix}") for suffix in self._suffixes):
            return
        else:
            self._refuse(host, "host is not matched by domainAllowList")

    def _refuse(self, host: str, reason: str) -> None:
        event = {
            "type": "egress_refused",
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "host": host,
            "reason": reason,
        }
        self._events.append(event)
        if self._event_writer is not None:
            self._event_writer(dict(event))
        raise EgressDeniedError(host, reason)
