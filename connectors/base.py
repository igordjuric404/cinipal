"""Connector plugin interface, JSON Schema validation, and shared result types.

A plugin declares its non-secret configuration schema, verifies credentials in
``health()``, and declares the tools it can expose. Tool invocation is intentionally
not part of this interface: calls cross the tool-server boundary implemented in M02-05.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

SecretValues = Mapping[str, str | bytes]

JSON_TYPES = {"object", "array", "string", "integer", "number", "boolean", "null"}


class PluginError(Exception):
    """Base plugin-interface failure."""


class ConfigValidationError(PluginError, ValueError):
    """Connection config does not satisfy the plugin's JSON Schema."""


class SchemaDefinitionError(PluginError, ValueError):
    """A plugin config schema is not valid JSON Schema for the supported draft subset."""


@dataclass(frozen=True)
class HealthResult:
    """Result of one plugin health probe. ``detail`` must already be safe to store."""

    ok: bool
    detail: str = ""
    latency_ms: int = 0
    # Nothing failed, but a person must still act before it can be checked: it stays unverified.
    pending: bool = False


@dataclass(frozen=True)
class ToolDef:
    """Declaration of one plugin tool. This is metadata only, not an invocation handle.

    ``headers`` holds outbound header templates. A credential appears only as ``$.load.<NAME>``;
    tools/inject.py puts the value in when the request is sent.
    """

    name: str
    kind: str = "read"
    input_schema: Mapping[str, Any] = field(default_factory=dict)
    description: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)


class ConnectorPlugin(ABC):
    """Interface implemented by every connection plugin."""

    plugin_id: str = ""
    config_schema: Mapping[str, Any] = {"type": "object", "additionalProperties": False}
    # The exact scope or role the integration needs. Required when a tool writes.
    scope_text: str = ""
    # Status a failed save leaves on the connection. None keeps it unverified.
    failed_health_status: str | None = None

    def for_connection(self, connections, org_id: str, connection_id: str | None = None) -> "ConnectorPlugin":
        """The plugin to use for one org's connection. ``connection_id`` is None while it is saved."""
        return self

    def with_secrets(self, secret_store, org_id: str, connection_id: str) -> "ConnectorPlugin":
        """The plugin for a health check that loads more than the ``read`` credential it is handed."""
        return self

    def check_config(self, config: Mapping[str, Any]) -> None:
        """Refuse a schema-valid config before it is saved, by raising ConfigValidationError."""

    @abstractmethod
    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        """Verify connectivity and credentials without changing remote state."""

    @abstractmethod
    def tools(self) -> list[ToolDef]:
        """Declare tools this plugin can expose through the tool server."""

    def test_query(self) -> tuple[str, Mapping[str, Any]] | None:
        """Return a fixed read tool and arguments, if this plugin supports setup checks."""
        return None

    def webhook_parsers(self) -> dict[str, Any]:
        """Declare webhook parsers by event type. Plugins without webhooks return an empty mapping."""
        return {}


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, Mapping):
        return "object"
    if isinstance(value, list):
        return "array"
    return type(value).__name__


def _is_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "object":
        return isinstance(value, Mapping)
    if expected == "array":
        return isinstance(value, list)
    return False


def _schema_types(schema: Mapping[str, Any]) -> tuple[str, ...]:
    raw = schema.get("type")
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (raw,)
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        return tuple(str(item) for item in raw)
    return ("<invalid>",)


def validate_schema_document(schema: Mapping[str, Any], path: str = "$") -> list[str]:
    """Validate the JSON Schema features this runtime enforces.

    This is deliberately small, but it is strict about malformed schemas: a plugin may
    not weaken validation by spelling a keyword incorrectly or using an unknown type.
    """
    errors: list[str] = []
    if not isinstance(schema, Mapping):
        return [f"{path}: schema must be an object"]
    types = _schema_types(schema)
    for item in types:
        if item not in JSON_TYPES:
            errors.append(f"{path}.type: unknown JSON type {item!r}")
    required = schema.get("required", [])
    if required is not None and (
        not isinstance(required, list) or any(not isinstance(item, str) for item in required)
    ):
        errors.append(f"{path}.required: must be an array of strings")
    properties = schema.get("properties", {})
    if properties is not None:
        if not isinstance(properties, Mapping):
            errors.append(f"{path}.properties: must be an object")
        else:
            for name, child in properties.items():
                errors.extend(validate_schema_document(child, f"{path}.properties.{name}"))
    additional = schema.get("additionalProperties", True)
    if not isinstance(additional, bool):
        if isinstance(additional, Mapping):
            errors.extend(validate_schema_document(additional, f"{path}.additionalProperties"))
        else:
            errors.append(f"{path}.additionalProperties: must be boolean or a schema")
    items = schema.get("items")
    if isinstance(items, Mapping):
        errors.extend(validate_schema_document(items, f"{path}.items"))
    for keyword in ("anyOf", "oneOf", "allOf"):
        variants = schema.get(keyword)
        if variants is None:
            continue
        if not isinstance(variants, list) or not variants:
            errors.append(f"{path}.{keyword}: must be a non-empty array of schemas")
        else:
            for index, child in enumerate(variants):
                errors.extend(validate_schema_document(child, f"{path}.{keyword}[{index}]"))
    pattern = schema.get("pattern")
    if pattern is not None:
        try:
            re.compile(str(pattern))
        except re.error as exc:
            errors.append(f"{path}.pattern: invalid regular expression: {exc}")
    return errors


def _fail(errors: list[str], path: str, message: str) -> None:
    errors.append(f"{path}: {message}")


def _validate_against(schema: Mapping[str, Any], value: Any, path: str, errors: list[str]) -> None:
    if "enum" in schema and value not in schema["enum"]:
        _fail(errors, path, f"must be one of {schema['enum']!r}")
        return
    if "const" in schema and value != schema["const"]:
        _fail(errors, path, f"must equal {schema['const']!r}")
        return

    types = _schema_types(schema)
    if types and not any(_is_type(value, item) for item in types):
        wanted = " or ".join(types)
        _fail(errors, path, f"expected {wanted}, got {_type_name(value)}")
        return

    for keyword in ("allOf", "anyOf", "oneOf"):
        variants = schema.get(keyword)
        if not variants:
            continue
        matches = 0
        collected: list[str] = []
        for variant in variants:
            child_errors: list[str] = []
            _validate_against(variant, value, path, child_errors)
            if child_errors:
                collected.extend(child_errors)
            else:
                matches += 1
        if keyword == "allOf" and matches != len(variants):
            errors.extend(collected)
        elif keyword == "anyOf" and matches == 0:
            _fail(errors, path, "does not match any allowed schema")
        elif keyword == "oneOf" and matches != 1:
            _fail(errors, path, f"matches {matches} schemas, expected exactly one")

    if isinstance(value, Mapping):
        properties = schema.get("properties") or {}
        required = schema.get("required") or []
        for name in required:
            if name not in value:
                _fail(errors, path, f"missing required property {name!r}")
        for name, child_schema in properties.items():
            if name in value:
                _validate_against(child_schema, value[name], f"{path}.{name}", errors)
        additional = schema.get("additionalProperties", True)
        extras = sorted(str(name) for name in value if name not in properties)
        if additional is False:
            for name in extras:
                _fail(errors, path, f"additional property {name!r} is not allowed")
        elif isinstance(additional, Mapping):
            for name in extras:
                _validate_against(additional, value[name], f"{path}.{name}", errors)

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            _fail(errors, path, f"must be at least {schema['minLength']} characters")
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            _fail(errors, path, f"must be at most {schema['maxLength']} characters")
        if schema.get("pattern") and not re.search(str(schema["pattern"]), value):
            _fail(errors, path, f"does not match pattern {schema['pattern']!r}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            _fail(errors, path, f"must be >= {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            _fail(errors, path, f"must be <= {schema['maximum']}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            _fail(errors, path, f"must contain at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            _fail(errors, path, f"must contain at most {schema['maxItems']} items")
        if schema.get("uniqueItems") and len({repr(item) for item in value}) != len(value):
            _fail(errors, path, "items must be unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, Mapping):
            for index, item in enumerate(value):
                _validate_against(item_schema, item, f"{path}[{index}]", errors)


def validate_json_schema(schema: Mapping[str, Any], value: Any) -> list[str]:
    """Return validation errors for ``value`` against the supported JSON Schema subset."""
    definition_errors = validate_schema_document(schema)
    if definition_errors:
        raise SchemaDefinitionError("; ".join(definition_errors))
    errors: list[str] = []
    _validate_against(schema, value, "$", errors)
    return errors


def validate_plugin_config(plugin: ConnectorPlugin, config: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate a config mapping, raising before any connection row may be written."""
    if not isinstance(config, Mapping):
        raise ConfigValidationError("connection config must be a JSON object")
    errors = validate_json_schema(plugin.config_schema, dict(config))
    if errors:
        raise ConfigValidationError("invalid connection config: " + "; ".join(errors))
    return config


def validate_plugin_scope(plugin: ConnectorPlugin) -> None:
    """A write-capable plugin must say which scope or role it needs (REQ-DEP-221)."""
    if not plugin.scope_text.strip() and any(tool.kind == "write" for tool in plugin.tools()):
        raise ConfigValidationError(f"plugin {plugin.plugin_id} can write but has no scope_text")


def secret_texts(secrets: SecretValues) -> list[str]:
    out: list[str] = []
    for value in secrets.values():
        text = value.decode("utf-8", errors="ignore") if isinstance(value, bytes) else str(value)
        if text:
            out.append(text)
    return out


def redact_with_secrets(text: object, secrets: SecretValues) -> str:
    """Remove exact plaintext credential values from health errors and details."""
    result = str(text)
    for secret in sorted(secret_texts(secrets), key=len, reverse=True):
        if secret:
            result = result.replace(secret, "[redacted]")
    return result
