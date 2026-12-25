"""Base connector framework, HTTP transport, credential redaction, and allowlist guards."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

ConnectorCategory = Literal[
    "monitoring",
    "observability",
    "tracing_errors",
    "chat",
    "incident",
    "cloud_infra",
    "code_ticketing",
]


class ConnectorError(RuntimeError):
    """Raised when a connector request or validation fails. Never contains raw secrets."""

    def __init__(self, message: str, *, status_code: int | None = None, code: str = "connector_error") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class AllowlistError(ConnectorError):
    """Raised when a target resource (index, repo, project, namespace) is not in the configured allowlist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=403, code="allowlist_denied")


@dataclass(frozen=True)
class HttpResponse:
    """Minimal HTTP response returned by an HttpTransport."""

    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        if not self.body:
            return {}
        try:
            return json.loads(self.body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Invalid JSON response (HTTP {self.status})", status_code=self.status) from exc


class HttpTransport(Protocol):
    """Injectable HTTP transport so connectors work with stdlib urllib in production and fakes in tests."""

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout_s: float = 10.0,
    ) -> HttpResponse: ...


class UrllibTransport:
    """Default stdlib urllib HTTP transport with zero third-party runtime dependencies."""

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        timeout_s: float = 10.0,
    ) -> HttpResponse:
        req = urllib.request.Request(url, data=body, headers=headers or {}, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read()
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return HttpResponse(status=resp.status, body=raw, headers=resp_headers)
        except urllib.error.HTTPError as exc:
            raw = exc.read() if exc.fp is not None else b""
            resp_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            return HttpResponse(status=exc.code, body=raw, headers=resp_headers)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ConnectorError(f"Network error contacting endpoint: {exc}", code="network_error") from exc


@dataclass(frozen=True)
class ConnectorConfig:
    """Per-connection configuration passed to a connector instance."""

    base_url: str
    token: str
    secondary_token: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    allowlist: tuple[str, ...] = ()
    allow_all: bool = False
    timeout_s: float = 10.0


@dataclass(frozen=True)
class HealthCheckResult:
    """Outcome of a read-only connector health probe."""

    vendor: str
    ok: bool
    latency_ms: int
    message: str
    status_code: int | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ConnectorMetadata:
    """Catalog metadata describing a connector for API/UI discovery."""

    vendor: str
    display_name: str
    category: ConnectorCategory
    description: str
    default_url: str
    token_label: str
    scopes: tuple[str, ...]
    health_checks: tuple[str, ...]
    supports_allowlist: bool = False


def validate_base_url(raw_url: str) -> str:
    """Validate that a base URL is a clean http:// or https:// URL without trailing slash."""
    clean = (raw_url or "").strip()
    if not clean:
        raise ConnectorError("Base URL is required.", code="invalid_url")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ConnectorError("Base URL must be a valid http:// or https:// URL.", code="invalid_url")
    if parsed.username or parsed.password:
        raise ConnectorError("Base URL must not embed credentials.", code="invalid_url")
    return clean.rstrip("/")


def redact_secrets(text: str, config: ConnectorConfig) -> str:
    """Ensure raw credentials from config never appear in error messages or logs."""
    result = text
    for secret in (config.token, config.secondary_token):
        if secret and len(secret) >= 3:
            result = result.replace(secret, "[REDACTED]")
    return result


def check_allowlist(target: str, config: ConnectorConfig, *, resource_kind: str) -> str:
    """Enforce fail-safe allowlist: empty allowlist denies unless allow_all=True."""
    clean = (target or "").strip()
    if not clean:
        raise AllowlistError(f"Empty {resource_kind} is not permitted.")
    if config.allow_all:
        return clean
    if not config.allowlist:
        raise AllowlistError(
            f"Access to {resource_kind} '{clean}' denied: allowlist is empty (set allowlist or allow_all=True)."
        )
    if clean not in config.allowlist:
        raise AllowlistError(f"Access to {resource_kind} '{clean}' denied: not in configured allowlist.")
    return clean


class BaseConnector(ABC):
    """Abstract base class for every Cinipal read-only connector."""

    metadata: ConnectorMetadata

    def __init__(self, config: ConnectorConfig, *, transport: HttpTransport | None = None) -> None:
        self.base_url = validate_base_url(config.base_url)
        if not (config.token or "").strip():
            raise ConnectorError(f"{self.metadata.display_name} requires a non-empty credential.", code="missing_token")
        self.config = config
        self.transport: HttpTransport = transport or UrllibTransport()

    def _default_headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "User-Agent": "Cinipal-Connector/1.0",
        }

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        url = f"{self.base_url}/{path.lstrip('/')}" if path else self.base_url
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                url = f"{url}?{urllib.parse.urlencode(filtered, doseq=True)}"
        merged_headers = {**self._default_headers(), **(headers or {})}
        body: bytes | None = None
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            merged_headers.setdefault("Content-Type", "application/json")
        try:
            return self.transport.request(
                method,
                url,
                headers=merged_headers,
                body=body,
                timeout_s=self.config.timeout_s,
            )
        except ConnectorError as exc:
            raise ConnectorError(
                redact_secrets(str(exc), self.config),
                status_code=exc.status_code,
                code=exc.code,
            ) from exc

    def _expect_json(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        resp = self._request(method, path, params=params, json_body=json_body, headers=headers)
        if resp.status >= 400:
            snippet = redact_secrets(resp.text()[:240].strip(), self.config)
            if resp.status in (401, 403):
                raise ConnectorError(
                    f"{self.metadata.display_name} refused the credential (HTTP {resp.status}).",
                    status_code=resp.status,
                    code="auth_failed",
                )
            raise ConnectorError(
                f"{self.metadata.display_name} request failed (HTTP {resp.status}): {snippet or 'error'}",
                status_code=resp.status,
                code="upstream_error",
            )
        return resp.json()

    def _timed_health(self, probe: Any) -> HealthCheckResult:
        start = time.monotonic()
        try:
            details = probe()
            elapsed = max(1, int((time.monotonic() - start) * 1000))
            return HealthCheckResult(
                vendor=self.metadata.vendor,
                ok=True,
                latency_ms=elapsed,
                message=f"{self.metadata.display_name} read-only health check passed.",
                status_code=200,
                details=details if isinstance(details, dict) else {},
            )
        except ConnectorError as exc:
            elapsed = max(1, int((time.monotonic() - start) * 1000))
            return HealthCheckResult(
                vendor=self.metadata.vendor,
                ok=False,
                latency_ms=elapsed,
                message=redact_secrets(str(exc), self.config),
                status_code=exc.status_code,
            )

    @abstractmethod
    def health_check(self) -> HealthCheckResult:
        """Run a read-only probe verifying endpoint reachability and auth."""
