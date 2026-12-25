"""Cinipal read-only connector library and default registry (24 vendors)."""

from __future__ import annotations

from control.connectors.base import (
    AllowlistError,
    BaseConnector,
    ConnectorCategory,
    ConnectorConfig,
    ConnectorError,
    ConnectorMetadata,
    HealthCheckResult,
    HttpResponse,
    HttpTransport,
    UrllibTransport,
    check_allowlist,
    redact_secrets,
    validate_base_url,
)
from control.connectors.collaboration import COLLABORATION_CONNECTORS
from control.connectors.observability import OBSERVABILITY_CONNECTORS
from control.connectors.registry import ConnectorRegistry


def build_default_registry() -> ConnectorRegistry:
    """Create a ConnectorRegistry pre-populated with all built-in Cinipal connectors."""
    registry = ConnectorRegistry()
    for cls in (*OBSERVABILITY_CONNECTORS, *COLLABORATION_CONNECTORS):
        registry.register(cls)
    return registry


DEFAULT_REGISTRY = build_default_registry()

__all__ = [
    "AllowlistError",
    "BaseConnector",
    "COLLABORATION_CONNECTORS",
    "ConnectorCategory",
    "ConnectorConfig",
    "ConnectorError",
    "ConnectorMetadata",
    "ConnectorRegistry",
    "DEFAULT_REGISTRY",
    "HealthCheckResult",
    "HttpResponse",
    "HttpTransport",
    "OBSERVABILITY_CONNECTORS",
    "UrllibTransport",
    "build_default_registry",
    "check_allowlist",
    "redact_secrets",
    "validate_base_url",
]
