"""Outbound gateway primitives."""

from .audit import (
    build_http_audit_record,
    is_sensitive_header,
    make_store_audit_writer,
    redact_body,
    redact_text,
    redact_url,
    strip_sensitive_headers,
    write_http_audit_event,
)
from .health import check_readiness, create_health_app, resolve_http_port, sanitize_detail
from .http import EgressConfig, EgressDeniedError, EgressHTTPClient

__all__ = [
    "EgressConfig",
    "EgressDeniedError",
    "EgressHTTPClient",
    "build_http_audit_record",
    "check_readiness",
    "create_health_app",
    "is_sensitive_header",
    "make_store_audit_writer",
    "redact_body",
    "redact_text",
    "redact_url",
    "resolve_http_port",
    "sanitize_detail",
    "strip_sensitive_headers",
    "write_http_audit_event",
]
