"""Validate mock requests and responses against pinned vendor OpenAPI/GraphQL specs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SPECS_DIR = Path(__file__).resolve().parent / "specs"

OPENAPI_VENDORS = ("github", "pagerduty", "datadog", "sentry", "opsgenie", "incidentio")
GRAPHQL_VENDORS = ("linear",)
VENDORS = OPENAPI_VENDORS + GRAPHQL_VENDORS


def spec_path(vendor: str) -> Path:
    if vendor in OPENAPI_VENDORS:
        return SPECS_DIR / vendor / "openapi.json"
    if vendor in GRAPHQL_VENDORS:
        return SPECS_DIR / vendor / "schema.graphql"
    raise ValueError(f"unknown vendor: {vendor}")


def source_doc_path(vendor: str) -> Path:
    return SPECS_DIR / vendor / "SOURCE.md"


def load_openapi_spec(vendor: str) -> dict[str, Any]:
    path = spec_path(vendor)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not str(data.get("openapi", "")).startswith("3.0"):
        raise ValueError(f"{vendor}: expected OpenAPI 3.0.x")
    return data


def load_graphql_schema(vendor: str = "linear") -> str:
    return spec_path(vendor).read_text(encoding="utf-8")


def _resolve_ref(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    if "$ref" not in schema:
        return schema
    ref = schema["$ref"]
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node: Any = spec
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def validate_against_schema(
    spec: dict[str, Any],
    schema: dict[str, Any],
    value: Any,
    path: str = "$",
) -> list[str]:
    """Validate a JSON value against an OpenAPI 3.0 schema subset; return error strings."""
    errors: list[str] = []
    resolved = _resolve_ref(spec, schema)

    if value is None:
        if resolved.get("nullable") is True:
            return []
        return [f"{path}: value is null but schema is not nullable"]

    expected_type = resolved.get("type")
    if expected_type == "object":
        if not isinstance(value, dict):
            return [f"{path}: expected object, got {type(value).__name__}"]
        for req in resolved.get("required", ()):
            if req not in value:
                errors.append(f"{path}: missing required field '{req}'")
        props = resolved.get("properties", {})
        for key, prop_schema in props.items():
            if key in value:
                errors.extend(validate_against_schema(spec, prop_schema, value[key], f"{path}.{key}"))
    elif expected_type == "array":
        if not isinstance(value, list):
            return [f"{path}: expected array, got {type(value).__name__}"]
        item_schema = resolved.get("items")
        if item_schema is not None:
            for idx, item in enumerate(value):
                errors.extend(validate_against_schema(spec, item_schema, item, f"{path}[{idx}]"))
    elif expected_type == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: expected string, got {type(value).__name__}")
    elif expected_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(f"{path}: expected integer, got {type(value).__name__}")
    elif expected_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{path}: expected number, got {type(value).__name__}")
    elif expected_type == "boolean":
        if not isinstance(value, bool):
            errors.append(f"{path}: expected boolean, got {type(value).__name__}")

    if "enum" in resolved and value not in resolved["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {resolved['enum']}")

    return errors


def _match_operation(spec: dict[str, Any], method: str, path_template: str) -> dict[str, Any]:
    paths = spec.get("paths", {})
    if path_template not in paths:
        raise KeyError(f"path {path_template!r} not in spec")
    method_lower = method.lower()
    if method_lower not in paths[path_template]:
        raise KeyError(f"method {method} not defined for {path_template!r}")
    return paths[path_template][method_lower]


def validate_request_body(
    vendor: str,
    method: str,
    path_template: str,
    body: Any,
) -> list[str]:
    spec = load_openapi_spec(vendor)
    op = _match_operation(spec, method, path_template)
    rb = op.get("requestBody")
    if not rb:
        return []
    if body is None:
        if rb.get("required"):
            return ["$: request body is required"]
        return []
    schema = rb["content"]["application/json"]["schema"]
    return validate_against_schema(spec, schema, body)


def validate_response_body(
    vendor: str,
    method: str,
    path_template: str,
    status_code: int,
    body: Any,
) -> list[str]:
    spec = load_openapi_spec(vendor)
    op = _match_operation(spec, method, path_template)
    responses = op.get("responses", {})
    key = str(status_code)
    if key not in responses:
        return [f"status {status_code} is not documented for {method.upper()} {path_template}"]
    content = responses[key].get("content", {})
    if "application/json" not in content:
        return []
    schema = content["application/json"]["schema"]
    return validate_against_schema(spec, schema, body)


def parse_graphql_types(sdl: str) -> dict[str, dict[str, str]]:
    """Parse `type Name { field: Type }` blocks from a pinned GraphQL SDL."""
    types: dict[str, dict[str, str]] = {}
    for match in re.finditer(r"\btype\s+(\w+)\s*\{([^}]*)\}", sdl, re.MULTILINE):
        type_name, block = match.group(1), match.group(2)
        fields: dict[str, str] = {}
        for line in block.splitlines():
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue
            m = re.match(r"(\w+)(?:\([^)]*\))?\s*:\s*([^\s#]+)", clean)
            if m:
                fields[m.group(1)] = m.group(2)
        types[type_name] = fields
    return types


def validate_graphql_response(
    root_type: str,
    field_name: str,
    data: Any,
    vendor: str = "linear",
) -> list[str]:
    """Validate that a GraphQL response payload matches the pinned SDL."""
    sdl = load_graphql_schema(vendor)
    types = parse_graphql_types(sdl)
    if root_type not in types:
        return [f"root type {root_type} not in schema"]
    if field_name not in types[root_type]:
        return [f"field {root_type}.{field_name} not declared in schema"]
    if not isinstance(data, dict) or field_name not in data:
        return [f"response data missing root field {field_name}"]
    declared = types[root_type][field_name]
    return _validate_gql_value(types, declared, data[field_name], f"$.data.{field_name}")


def _validate_gql_value(
    types: dict[str, dict[str, str]],
    type_expr: str,
    value: Any,
    path: str,
) -> list[str]:
    non_null = type_expr.endswith("!")
    inner = type_expr[:-1] if non_null else type_expr
    if value is None:
        return [f"{path}: null for non-null type {type_expr}"] if non_null else []
    if inner.startswith("[") and inner.endswith("]"):
        if not isinstance(value, list):
            return [f"{path}: expected list for {type_expr}"]
        elem_type = inner[1:-1]
        errs: list[str] = []
        for idx, item in enumerate(value):
            errs.extend(_validate_gql_value(types, elem_type, item, f"{path}[{idx}]"))
        return errs
    if inner in ("String", "ID"):
        return [] if isinstance(value, str) else [f"{path}: expected string for {inner}"]
    if inner == "Int":
        return [] if (not isinstance(value, bool) and isinstance(value, int)) else [f"{path}: expected int"]
    if inner == "Boolean":
        return [] if isinstance(value, bool) else [f"{path}: expected bool"]
    if inner in types:
        if not isinstance(value, dict):
            return [f"{path}: expected object for {inner}"]
        errs = []
        for field, ftype in types[inner].items():
            if field in value:
                errs.extend(_validate_gql_value(types, ftype, value[field], f"{path}.{field}"))
        return errs
    return []
