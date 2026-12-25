"""Connection plugin framework."""

from .base import (
    ConfigValidationError,
    ConnectorPlugin,
    HealthResult,
    PluginError,
    SchemaDefinitionError,
    SecretValues,
    ToolDef,
    redact_with_secrets,
    validate_json_schema,
    validate_plugin_config,
    validate_schema_document,
)
from .orders_sync import OrdersSyncPlugin

__all__ = [
    "ConfigValidationError",
    "ConnectorPlugin",
    "HealthResult",
    "OrdersSyncPlugin",
    "PluginError",
    "SchemaDefinitionError",
    "SecretValues",
    "ToolDef",
    "redact_with_secrets",
    "validate_json_schema",
    "validate_plugin_config",
    "validate_schema_document",
]
