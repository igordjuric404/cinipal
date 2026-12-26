"""Tool server core: one controlled boundary between agents and connectors (M02-05).

Every read call runs in strict order:
  1. Authenticate per-turn token (bound to org_id + investigation_id).
  2. Look up tool and permission (M02-01); refuse blocked or non-read tools with no evidence row.
  3. Validate arguments against the tool's JSON schema; refuse with no connector call and no evidence row.
  4. Apply query guards and row/timeout limits.
  5. Inject read secrets only (M02-04, caller='tool_server'), check connection destinations (M02-03)
     and outbound egress allowlist (M17-07), then invoke the connector.
  6. Redact the result (injected secret scrubbing + M06-02 redaction) and compute SHA-256 of returned bytes.
  7. Write the evidence row before returning.
  8. Return the redacted result.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
import jsonschema

from app.audit import AuditEvent
from app.audit_redact import AuditRedactionError, load_redaction_patterns, redact_text, redact_tool_args
from app.policy import org_policy_for_tool, policy_store_for_store
from app.store.audit import insert_audit_events
from app.store.investigations import get_investigation, list_investigations
from app.store.ledger import EMPTY_RESULT_HASH, add_evidence, list_evidence_by_investigation, record_tool_call
from connectors.base import ConnectorPlugin
from connectors.orders_sync import ORDERS_HEALTH_TOOL
from connectors.plugins import built_in_plugins, register_plugins, test_query_definition
from connectors.store import ConnectionStoreBase
from connectors.telemetry import LOKI_INSTANT_TOOL, PROM_ALERTS_TOOL, PROM_INSTANT_TOOL
from gateway.http import EgressConfig, EgressHTTPClient
from secrets_store import SecretStoreError
from secrets_store.store import SecretStore, secret_repo_for_store
from tools.formatters import format_loki_response, format_prom_response, parse_since_seconds
from tools.guards import (
    MAX_TIMEOUT_S,
    GuardRefusal,
    configured_indices,
    configured_range,
    redact_for_forwarding,
    require_query,
    require_read_endpoint,
)
from tools.inject import InjectionError, resolve_read_headers
from tools.overrides import overrides_for_store
from tools.policy_resolve import TaskOverride, can_set_override, effective_permission
from tools.registry import (
    ClassifiedBy,
    ToolKind,
    ToolPermission,
    ToolRecord,
    ToolRegistryBase,
    ToolSpec,
    schema_sha256,
)
from tools.tokens import TokenError, TokenRevocationList, TurnTokenClaims, verify_turn_token


class ToolServerError(RuntimeError):
    """Base error for tool server refusals."""

    code: str = "tool_error"


class ToolBlockedError(ToolServerError):
    """Raised when a tool is unknown, blocked, or not a read tool."""

    code = "tool_blocked"


class ToolValidationError(ToolServerError):
    """Raised when tool arguments fail JSON schema or range validation."""

    code = "invalid_arguments"


class ConnectorCallError(ToolServerError):
    """Raised when the upstream connector call fails."""

    code = "connector_error"


@dataclass(frozen=True)
class ReadLimits:
    max_range_s: int = field(default_factory=configured_range)
    max_limit: int = 200
    default_limit: int = 100
    max_timeout_s: float = MAX_TIMEOUT_S
    default_timeout_s: float = MAX_TIMEOUT_S
    max_indices: int = field(default_factory=configured_indices)


@dataclass(frozen=True)
class ConnectorCallContext:
    org_id: str
    investigation_id: str | None
    connection_name: str
    connection_id: str | None
    tool: str
    arguments: dict[str, Any]
    headers: dict[str, str]
    timeout_s: float
    range_start: datetime
    range_end: datetime
    target_url: str


@dataclass(frozen=True)
class ConnectorReadOutput:
    text: str
    row_count: int = 0
    query_text: str = ""
    raw_meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ReadResult:
    text: str
    evidence_id: str
    result_sha256: str
    row_count: int
    connection: str
    connection_id: str | None
    tool: str
    org_id: str
    investigation_id: str
    range_start: datetime
    range_end: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "evidence_id": self.evidence_id,
            "result_sha256": self.result_sha256,
            "row_count": self.row_count,
            "connection": self.connection,
            "connection_id": self.connection_id,
            "tool": self.tool,
            "org_id": self.org_id,
            "investigation_id": self.investigation_id,
            "range_start": self.range_start.isoformat(),
            "range_end": self.range_end.isoformat(),
        }


@dataclass(frozen=True)
class RefusedRead:
    reason: str
    evidence_id: str

    def to_dict(self) -> dict[str, Any]:
        return {"status": "refused", "reason": self.reason, "evidence_id": self.evidence_id}


ConnectorHandler = Callable[[ConnectorCallContext], ConnectorReadOutput]


LOKI_QUERY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["query"],
    "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 4096},
        "since": {"type": "string", "minLength": 2, "maxLength": 16},
        "limit": {"type": "integer", "minimum": 1, "maximum": 5000},
        "direction": {"type": "string", "enum": ["backward", "forward"]},
        "timeout_s": {"type": "number", "minimum": 1, "maximum": 120},
    },
    "additionalProperties": False,
}

PROM_QUERY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["query"],
    "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 4096},
        "since": {"type": "string", "minLength": 2, "maxLength": 16},
        "step": {"type": "string", "minLength": 2, "maxLength": 16},
        "timeout_s": {"type": "number", "minimum": 1, "maximum": 120},
    },
    "additionalProperties": False,
}

BUILTIN_LOKI_CONNECTION_ID = "00000000-0000-0000-0000-000000000201"
BUILTIN_PROM_CONNECTION_ID = "00000000-0000-0000-0000-000000000202"
_BUILTIN_ALIASES = {"loki": BUILTIN_LOKI_CONNECTION_ID, "prometheus": BUILTIN_PROM_CONNECTION_ID}
_OPERATION_PATHS = {
    ("loki", "loki_query_range"): "/loki/api/v1/query_range",
    ("prometheus", "prom_query_range"): "/api/v1/query_range",
    ("loki", LOKI_INSTANT_TOOL): "/loki/api/v1/query",
    ("prometheus", PROM_INSTANT_TOOL): "/api/v1/query",
    ("prometheus", PROM_ALERTS_TOOL): "/api/v1/alerts",
    ("orders-sync", ORDERS_HEALTH_TOOL): "/healthz",
}

BUILTIN_SCHEMAS: dict[str, dict[str, Any]] = {
    "loki_query_range": LOKI_QUERY_SCHEMA,
    "prom_query_range": PROM_QUERY_SCHEMA,
}
TELEMETRY_KINDS = {"loki": "loki", "prometheus": "prometheus", "mimir": "prometheus"}
TELEMETRY_TOOLS = {"loki_query_range": "loki", "prom_query_range": "prometheus"}
INSTANT_TOOLS = {LOKI_INSTANT_TOOL: "loki", PROM_INSTANT_TOOL: "prometheus"}
SETUP_PATHS = {
    ORDERS_HEALTH_TOOL: "/healthz",
    LOKI_INSTANT_TOOL: "/loki/api/v1/query",
    PROM_INSTANT_TOOL: "/api/v1/query",
}


def _schema_for_record(rec: ToolRecord) -> Mapping[str, Any] | None:
    meta = getattr(rec, "metadata", None) or {}
    if isinstance(meta, Mapping) and isinstance(meta.get("input_schema"), Mapping):
        return meta["input_schema"]
    return BUILTIN_SCHEMAS.get(rec.name)


def register_builtin_read_tools(
    registry: ToolRegistryBase,
    org_id: str,
    *,
    loki_connection_id: str = BUILTIN_LOKI_CONNECTION_ID,
    prom_connection_id: str = BUILTIN_PROM_CONNECTION_ID,
) -> list[ToolRecord]:
    """Register the built-in Loki and Prometheus read tools for an org."""
    specs = (
        ToolSpec(
            org_id=org_id,
            connection_id=loki_connection_id,
            name="loki_query_range",
            kind=ToolKind.READ,
            classified_by=ClassifiedBy.PLUGIN,
            input_schema=LOKI_QUERY_SCHEMA,
            metadata={"input_schema": LOKI_QUERY_SCHEMA},
        ),
        ToolSpec(
            org_id=org_id,
            connection_id=prom_connection_id,
            name="prom_query_range",
            kind=ToolKind.READ,
            classified_by=ClassifiedBy.PLUGIN,
            input_schema=PROM_QUERY_SCHEMA,
            metadata={"input_schema": PROM_QUERY_SCHEMA},
        ),
    )
    return [registry.register(spec) for spec in specs]


def _default_loki_url() -> str:
    return (os.environ.get("LOKI_URL") or "http://lgtm:3100").rstrip("/")


def _default_prom_url() -> str:
    return (os.environ.get("PROM_URL") or "http://lgtm:9090").rstrip("/")


def _http_get_json(url: str, params: Mapping[str, Any], headers: Mapping[str, str], timeout_s: float) -> dict[str, Any]:
    async def get() -> httpx.Response:
        async with asyncio.timeout(timeout_s):
            async with httpx.AsyncClient(timeout=timeout_s, follow_redirects=False) as client:
                return await client.get(url, params=params, headers=headers)

    try:
        resp = asyncio.run(get())
    except (TimeoutError, httpx.RequestError):
        raise ConnectorCallError("upstream request failed") from None
    if not 200 <= resp.status_code < 300:
        raise ConnectorCallError(f"upstream HTTP {resp.status_code}")
    try:
        data = json.loads(resp.content.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise GuardRefusal("redaction_unavailable") from None
    if not isinstance(data, dict):
        raise GuardRefusal("redaction_unavailable")
    return data


def _format_telemetry(payload, formatter):
    try:
        if payload.get("status") == "success" and (
            not isinstance(payload.get("data"), dict) or not isinstance(payload["data"].get("result"), list)
        ):
            raise ValueError("invalid telemetry data")
        if payload.get("status") not in {"success", "error"}:
            raise ValueError("invalid telemetry status")
        return formatter(payload)
    except (AttributeError, TypeError, ValueError, OverflowError, RecursionError, OSError):
        raise GuardRefusal("redaction_unavailable") from None


def _builtin_loki_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    params = {
        "query": ctx.arguments["query"],
        "start": str(int(ctx.range_start.timestamp()) * 1_000_000_000),
        "end": str(int(ctx.range_end.timestamp()) * 1_000_000_000),
        "limit": str(ctx.arguments.get("limit", 100)),
        "direction": ctx.arguments.get("direction", "backward"),
    }
    payload = _http_get_json(ctx.target_url, params, ctx.headers, ctx.timeout_s)
    text, row_count = _format_telemetry(payload, format_loki_response)
    return ConnectorReadOutput(text=text, row_count=row_count, query_text=str(ctx.arguments["query"]))


def _builtin_prom_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    params = {
        "query": ctx.arguments["query"],
        "start": str(int(ctx.range_start.timestamp())),
        "end": str(int(ctx.range_end.timestamp())),
        "step": str(ctx.arguments.get("step", "60s")),
    }
    payload = _http_get_json(ctx.target_url, params, ctx.headers, ctx.timeout_s)
    text, row_count = _format_telemetry(payload, format_prom_response)
    return ConnectorReadOutput(text=text, row_count=row_count, query_text=str(ctx.arguments["query"]))


def _orders_health_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    payload = _http_get_json(ctx.target_url, {}, ctx.headers, ctx.timeout_s)
    if payload.get("ok") is not True:
        raise ConnectorCallError("upstream is not ready")
    return ConnectorReadOutput(text=json.dumps(payload), row_count=1)


def _prometheus_alerts_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    payload = _http_get_json(ctx.target_url, {}, ctx.headers, ctx.timeout_s)
    data = payload.get("data")
    if payload.get("status") != "success" or not isinstance(data, dict) or not isinstance(data.get("alerts"), list):
        raise ConnectorCallError("Prometheus returned an invalid alerts response")
    alerts = []
    for row in data["alerts"]:
        if not isinstance(row, dict) or row.get("state") != "firing":
            continue
        labels, started = row.get("labels"), row.get("activeAt")
        if not isinstance(labels, dict) or not isinstance(started, str):
            raise ConnectorCallError("Prometheus returned an invalid firing alert")
        identity = json.dumps([labels, started], sort_keys=True).encode()
        alerts.append({"id": hashlib.sha256(identity).hexdigest(), "action": "fire", "time": started,
                       "labels": labels, "annotations": row.get("annotations") or {}})
    return ConnectorReadOutput(text=json.dumps({"alerts": alerts}), row_count=len(alerts))


def _instant_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    payload = _http_get_json(ctx.target_url, {"query": ctx.arguments["query"]}, ctx.headers, ctx.timeout_s)
    data = payload.get("data")
    if payload.get("status") != "success" or not isinstance(data, dict) or not isinstance(data.get("result"), list):
        raise ConnectorCallError("instant query failed")
    rows = data["result"]
    return ConnectorReadOutput(text=json.dumps(rows[:ctx.arguments["limit"]]), row_count=len(rows))


class ToolServer:
    """Single read boundary enforcing policy, schema, limits, secrets, egress, redaction, and evidence."""

    def __init__(
        self,
        *,
        tool_registry: ToolRegistryBase,
        evidence_store: Any,
        secret_store: SecretStore | None = None,
        connection_store: ConnectionStoreBase | None = None,
        egress_config: EgressConfig | None = None,
        token_secret: str | bytes | None = None,
        revocations: TokenRevocationList | None = None,
        limits: ReadLimits | None = None,
        connectors: Mapping[str, ConnectorHandler] | None = None,
        endpoint_urls: Mapping[str, str] | None = None,
        header_templates: Mapping[str, Mapping[str, str]] | None = None,
        allow_insecure_internal: bool = True,
        clock: Callable[[], datetime] | None = None,
        plugins: Mapping[str, ConnectorPlugin] | None = None,
    ) -> None:
        self._registry = tool_registry
        self._store = evidence_store
        self._overrides = overrides_for_store(evidence_store)
        self._policy_store = policy_store_for_store(evidence_store)
        self._secret_store = secret_store
        self._secret_repo = secret_store.repo if secret_store is not None else secret_repo_for_store(evidence_store)
        self._connection_store = connection_store
        self._egress_config = egress_config
        self._egress_client = EgressHTTPClient(egress_config) if egress_config is not None else None
        self._token_secret = token_secret
        self._revocations = revocations or TokenRevocationList()
        self._limits = limits or ReadLimits()
        self._allow_insecure_internal = allow_insecure_internal
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._plugins = built_in_plugins() if plugins is None else register_plugins(plugins)

        self._connectors: dict[str, ConnectorHandler] = {
            "loki_query_range": _builtin_loki_handler,
            "prom_query_range": _builtin_prom_handler,
            ORDERS_HEALTH_TOOL: _orders_health_handler,
            LOKI_INSTANT_TOOL: _instant_handler,
            PROM_INSTANT_TOOL: _instant_handler,
            PROM_ALERTS_TOOL: _prometheus_alerts_handler,
        }
        if connectors:
            self._connectors.update(connectors)

        self._endpoint_urls: dict[str, str] = {
            "loki": f"{_default_loki_url()}/loki/api/v1/query_range",
            "prometheus": f"{_default_prom_url()}/api/v1/query_range",
        }
        if endpoint_urls:
            self._endpoint_urls.update(endpoint_urls)

        self._header_templates: dict[str, dict[str, str]] = {}
        if header_templates:
            for key, hdrs in header_templates.items():
                self._header_templates[key] = dict(hdrs)

    @property
    def revocations(self) -> TokenRevocationList:
        return self._revocations

    def authenticate(
        self,
        token: str | None,
        *,
        expected_org_id: str | None = None,
        expected_investigation_id: str | None = None,
    ) -> TurnTokenClaims:
        revoked_invs, revoked_jtis = self._revocations.snapshot()
        claims = verify_turn_token(
            token,
            secret=self._token_secret,
            expected_org_id=expected_org_id,
            expected_investigation_id=expected_investigation_id,
            revoked_investigations=revoked_invs,
            revoked_jtis=revoked_jtis,
        )
        investigation = get_investigation(self._store, claims.org_id, claims.investigation_id)
        stopped_at = (investigation or {}).get("stop_requested_at")
        if (investigation or {}).get("status") == "stopping" or (
            (investigation or {}).get("stop_requested") and claims.turn != "ask"
        ) or (
            stopped_at and (claims.issued_at_ms or claims.iat * 1000) <= int(stopped_at.timestamp() * 1000)
        ):
            raise TokenError("investigation turn has been stopped")
        return claims

    def list_tools(
        self,
        token: str | None,
        *,
        expected_investigation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        claims = self.authenticate(token, expected_investigation_id=expected_investigation_id)
        task_id = self._task_id(claims)
        records = self._registry.list_tools(claims.org_id)
        out: list[dict[str, Any]] = []
        for rec in records:
            if rec.kind != ToolKind.READ or rec.name in SETUP_PATHS or rec.metadata.get("available") is False:
                continue
            permission, _ = effective_permission(rec, task_id, lookup=self._override_for_task)
            if permission != ToolPermission.ALWAYS_ALLOW:
                continue
            schema = _schema_for_record(rec)
            out.append({
                "name": rec.name,
                "kind": rec.kind.value,
                "permission": permission.value,
                "connection_id": rec.connection_id,
                "input_schema": dict(schema or {}),
                "input_schema_sha256": rec.input_schema_sha256,
            })
        return out

    def _task_id(self, claims: TurnTokenClaims) -> str:
        return claims.investigation_id

    def _override_for_task(self, tool: ToolRecord, task_id: str):
        override = self._overrides.get(tool, task_id)
        if override is not None:
            return override
        row = get_investigation(self._store, tool.org_id, task_id)
        channel = (row or {}).get("slack_channel_id")
        return self._overrides.get(tool, channel) if channel else None

    def set_task_override(
        self, org_id: str, tool_id: str, task_id: str, override: TaskOverride,
    ) -> str:
        tool = self._registry.get(tool_id, org_id=org_id)
        if tool is None:
            raise KeyError(tool_id)
        resource = get_investigation(self._store, org_id, task_id)
        if resource is None:
            matches = list_investigations(self._store, org_id, slack_channel_id=task_id)
            resource = matches[0] if len(matches) == 1 else None
        if resource is None:
            raise KeyError(task_id)
        if override.set_by_role != "admin" and override.set_by != (resource["owner_id"] or resource["starter_id"]):
            raise PermissionError("Only the investigation owner or an admin can change its tool policy.")
        inherited, _ = effective_permission(tool, None)
        org_policy = org_policy_for_tool(tool, self._policy_store) if tool.kind is ToolKind.WRITE else None
        for permission in (inherited, org_policy):
            if permission is not None and not can_set_override(permission, override.permission, override.set_by_role):
                raise PermissionError(f"Only an admin can loosen the inherited permission ({permission.value}).")
        self._overrides.put(tool, resource["id"], override)
        insert_audit_events(self._store, [AuditEvent(
            org_id=org_id, category="tool_permissions", activity_type="task_override_updated",
            actor_type="user", actor_id=override.set_by, task_id=resource["id"], tool=tool.name,
            permission=override.permission.value, outcome="applied",
        ).to_row()])
        return resource["id"]

    def _resolve_connection(
        self,
        org_id: str,
        connection: str,
        tool_record: ToolRecord,
    ) -> tuple[str | None, str, dict[str, str], str | None]:
        conn_id = tool_record.connection_id
        target_url = self._endpoint_urls.get(connection) or self._endpoint_urls.get(tool_record.name) or ""
        headers = dict(self._header_templates.get(connection, {}))
        headers.update(self._header_templates.get(tool_record.name, {}))
        plugin = None

        if self._connection_store is not None:
            record = self._connection_store.get_connection(conn_id, org_id=org_id) if conn_id else None
            if record is None and conn_id == _BUILTIN_ALIASES.get(connection) and connection in _BUILTIN_ALIASES:
                candidate = self._connection_store.get_by_name(org_id, connection)
                if candidate and candidate.plugin == connection:
                    record = candidate
            if record is None:
                raise ToolBlockedError("Connection is unavailable.")
            if record is not None:
                plugin = record.plugin
                conn_id = record.id
                cfg_url = str(record.config.get("base_url") or record.config.get("url") or "").strip()
                if record.status in {"unhealthy", "credentials_revoked"} or (cfg_url and record.status != "healthy"):
                    raise ToolBlockedError("Connection is unavailable.")
                if cfg_url:
                    target_url = cfg_url.rstrip("/")
                    operation_path = _OPERATION_PATHS.get((plugin, tool_record.name))
                    if operation_path and urlsplit(target_url).path != operation_path:
                        target_url += operation_path
                    headers = {}
                cfg_headers = record.config.get("headers")
                if isinstance(cfg_headers, Mapping):
                    for k, v in cfg_headers.items():
                        headers.setdefault(str(k), str(v))
                if cfg_url and plugin in {"loki", "prometheus"} and any(
                    secret.status == "active" and secret.name == "TOKEN"
                    for secret in self._secret_repo.list_for_connection(conn_id, org_id=org_id, purpose="read")
                ):
                    headers.setdefault("Authorization", "Bearer $.load.TOKEN")

        return conn_id, target_url, headers, plugin

    def check_outbound_policy(self, org_id: str, connection_id: str | None, target_url: str) -> None:
        if not target_url:
            return
        if self._connection_store is not None and connection_id is not None:
            self._connection_store.require_destination(org_id, connection_id, target_url)
        if self._egress_client is not None:
            url = urlsplit(target_url)
            self._egress_client._check_host(url.hostname or "")
            internal = set(os.environ.get("TOOLS_INTERNAL_HTTP_HOSTS", "lgtm,orders-sync").lower().split(","))
            internal_host = url.hostname and not any(part in url.hostname for part in ".:") and url.hostname in internal
            if not self._allow_insecure_internal or not internal_host or url.scheme != "http":
                self._egress_client._check_scheme(url.scheme, url.hostname or "")

    def _external_mcp_read(self, ctx: ConnectorCallContext, tool_record: ToolRecord) -> ConnectorReadOutput:
        from tools.classify import classify_mcp
        from tools.mcp_sync import McpSync

        row = self._connection_store.get_connection(ctx.connection_id, org_id=ctx.org_id)
        if (row is None or row.plugin != "mcp" or row.status != "healthy" or row.config.get("url") != ctx.target_url
                or tool_record.metadata.get("source") != f"mcp:{row.id}"):
            raise ToolBlockedError("External MCP connection or operation is unavailable.")
        sync = McpSync(self._connection_store, self._registry, check_outbound=self.check_outbound_policy,
                       timeout_s=ctx.timeout_s, secret_store=self._secret_store)
        try:
            with sync.client(row, max_call_timeout_s=ctx.timeout_s) as client:
                operation = next((item for item in client.list_tools() if item["name"] == ctx.tool), None)
                if (not operation or classify_mcp(operation)[0] != ToolKind.READ
                        or schema_sha256(operation.get("inputSchema")) != tool_record.input_schema_sha256):
                    raise ToolBlockedError("External MCP tool changed since it was approved.")
                result = client.call(ctx.tool, ctx.arguments)
        except ToolServerError:
            raise
        except Exception as exc:
            raise ConnectorCallError("External MCP read failed") from exc
        if result.get("isError"):
            raise ConnectorCallError("External MCP read failed")
        content = result.get("structuredContent") or result.get("content") or []
        return ConnectorReadOutput(text=json.dumps(content), row_count=len(content) if isinstance(content, list) else 1)

    def _lookup_tool(self, org_id: str, connection: str, tool: str) -> ToolRecord | None:
        try:
            connection_id = str(UUID(connection))
        except ValueError:
            record = self._connection_store.get_by_name(org_id, connection) if self._connection_store else None
        else:
            registered = self._registry.find_by_name(org_id, connection_id, tool)
            if registered is not None or self._connection_store is None:
                return registered
            record = self._connection_store.get_connection(connection_id, org_id=org_id)
        if record is not None:
            registered = self._registry.find_by_name(org_id, record.id, tool)
            if registered is not None:
                return registered
            schema = {("loki", "loki_query_range"): LOKI_QUERY_SCHEMA,
                      ("prometheus", "prom_query_range"): PROM_QUERY_SCHEMA}.get((record.plugin, tool))
            if schema is not None:
                return self._registry.register(ToolSpec(
                    org_id=org_id, connection_id=record.id, name=tool, kind=ToolKind.READ,
                    classified_by=ClassifiedBy.PLUGIN, input_schema=schema,
                    metadata={"input_schema": schema},
                ), if_absent=True)
            return None
        default_id = _BUILTIN_ALIASES.get(connection)
        if default_id is not None:
            registered = self._registry.find_by_name(org_id, default_id, tool)
            if registered is not None:
                return registered
        if self._connection_store is None:
            return next((rec for rec in self._registry.list_tools(org_id) if rec.name == tool and rec.kind is ToolKind.READ), None)
        return None

    def read(
        self,
        *,
        token: str | None,
        connection: str,
        tool: str,
        arguments: Mapping[str, Any] | None = None,
        expected_investigation_id: str | None = None,
        call_id: UUID | None = None,
    ) -> ReadResult | RefusedRead:
        claims = self.authenticate(token, expected_investigation_id=expected_investigation_id)
        started_at = datetime.now(timezone.utc)
        args = dict(arguments or {})
        trail_args = args
        result = None

        def set_trail_args(values, scrub):
            nonlocal trail_args
            try:
                trail_args = redact_tool_args(values, scrub=scrub)
            except AuditRedactionError:
                trail_args = {}

        try:
            result = self._read_for_turn(claims, connection, tool, args, set_trail_args)
            return result
        finally:
            record_tool_call(
                self._store, claims.org_id, claims.investigation_id, call_id=str(call_id or uuid4()),
                turn=claims.turn, tool=tool, args=trail_args,
                started_at=started_at, ended_at=datetime.now(timezone.utc),
                result_hash=result.result_sha256 if isinstance(result, ReadResult) else EMPTY_RESULT_HASH,
                row_count=result.row_count if isinstance(result, ReadResult) else 0,
            )

    def _read_for_turn(
        self,
        claims: TurnTokenClaims,
        connection: str,
        tool: str,
        args: dict[str, Any],
        set_trail_args,
    ) -> ReadResult | RefusedRead:
        replay_id = args.get("replay_evidence_id")
        original = None
        if replay_id is not None or claims.turn == "verify-findings":
            if claims.turn != "verify-findings" or not isinstance(replay_id, str) or len(args) != 1:
                raise ToolValidationError("verify-findings requires a retained evidence ID")
            original = next((
                row for row in list_evidence_by_investigation(self._store, claims.org_id, claims.investigation_id)
                if row["id"] == replay_id and row["source"] == connection and row["tool"] == tool
            ), None)
            if (not original or tool not in TELEMETRY_TOOLS or original["refused"]
                    or not original["result_redacted"] or not original["range_start"] or not original["range_end"]):
                raise ToolValidationError("retained query evidence is unavailable")
            args = {"query": original["query_text"], **original["result"].get("query_options", {})}

        # 2. Look up tool and permission (M02-01); refuse blocked/unknown/non-read with no evidence row.
        tool_record = self._lookup_tool(claims.org_id, connection, tool)
        if tool_record is None or tool_record.name in SETUP_PATHS:
            raise ToolBlockedError(f"unknown tool {tool!r}")
        result = self._read(
            claims.org_id, connection, tool_record, args,
            investigation_id=claims.investigation_id, task_id=self._task_id(claims),
            turn_id=claims.turn_id, action_id=claims.action_id,
            original=original, set_trail_args=set_trail_args,
        )
        assert isinstance(result, (ReadResult, RefusedRead))
        return result

    def job_operation(self, org_id: str, connection_id: str, tool: str):
        row = self._connection_store.get_connection(connection_id, org_id=org_id) if self._connection_store else None
        if row is None:
            raise ToolBlockedError("Alert source connection does not exist.")
        plugin = self._plugins.get(row.plugin)
        declaration = next((item for item in plugin.tools() if item.name == tool and item.kind == "read"), None) if plugin else None
        if declaration is None:
            raise ToolBlockedError(f"Operation {tool!r} is not a declared read tool for this source.")
        if tool not in self._connectors:
            raise ToolBlockedError(f"No executable read operation {tool!r} on this source.")
        return row, declaration

    def read_for_job(
        self,
        org_id: str,
        connection_id: str,
        tool: str,
        arguments: Mapping[str, Any] | None = None,
    ) -> ConnectorReadOutput:
        """Run one declared read tool for a durable background job without an agent turn token.

        This is the M05-05 pull path: it deliberately has no inbound webhook and uses the
        same M02 connector declaration, schema validation, secret injection, destination
        checks, egress policy, guards and redaction as interactive reads. It records no
        investigation evidence because the caller is not part of an investigation turn.
        """
        row, declaration = self.job_operation(org_id, connection_id, tool)
        if row.status != "healthy":
            raise PermissionError("Connection must be healthy before a background read.")
        rec = self._registry.find_by_name(org_id, row.id, declaration.name)
        if rec is None:
            rec = self._registry.register(ToolSpec(
                org_id=org_id, connection_id=row.id, name=declaration.name,
                kind=ToolKind.READ, classified_by=ClassifiedBy.PLUGIN, input_schema=declaration.input_schema,
            ), if_absent=True)
        output = self._read(org_id, row.id, rec, dict(arguments or {}), task_id=f"job:{connection_id}")
        assert isinstance(output, ConnectorReadOutput)
        insert_audit_events(self._store, [AuditEvent(
            org_id=org_id, category="integration", activity_type="background_tool_read",
            actor_type="system", actor_id="alert-poller", integration_key=connection_id, tool=declaration.name,
            outcome="applied",
        ).to_row()])
        return output

    def test_query(self, org_id: str, connection_id: str, actor_id: str) -> dict[str, Any]:
        row = self._connection_store.get_connection(connection_id, org_id=org_id) if self._connection_store else None
        if row is None:
            raise KeyError(connection_id)
        if row.status != "healthy":
            raise PermissionError("Connection must be healthy before running a test query.")
        plugin = self._plugins.get(row.plugin)
        definition = test_query_definition(plugin) if plugin is not None else None
        if definition is None:
            raise PermissionError("This connection does not support a test query.")
        declaration, args = definition
        rec = self._registry.find_by_name(org_id, connection_id, declaration.name)
        if rec is None:
            rec = self._registry.register(ToolSpec(
                org_id=org_id, connection_id=connection_id, name=declaration.name,
                kind=ToolKind.READ, classified_by=ClassifiedBy.PLUGIN, input_schema=declaration.input_schema,
            ), if_absent=True)
        rec = replace(rec, metadata={**rec.metadata, "input_schema": declaration.input_schema})
        headers = dict(declaration.headers)
        started = time.monotonic()
        result = {"status": "ok", "row_count": 0, "preview": ""}
        try:
            if (declaration.name in SETUP_PATHS and any(
                secret.status == "active" and secret.name == "TOKEN"
                for secret in self._secret_repo.list_for_connection(connection_id, org_id=org_id, purpose="read")
            )):
                headers.setdefault("Authorization", "Bearer $.load.TOKEN")
            output = self._read(org_id, row.id, rec, args, setup_url=str(
                row.config.get("base_url") or row.config.get("url") or ""
            ), setup_headers=headers)
            assert isinstance(output, ConnectorReadOutput)
            result.update(row_count=output.row_count, preview=output.text[:2048])
        except (ToolBlockedError, ToolValidationError, PermissionError, GuardRefusal):
            result["status"] = "refused"
        except (ConnectorCallError, InjectionError, SecretStoreError):
            result["status"] = "error"
        result["latency_ms"] = int((time.monotonic() - started) * 1000)
        insert_audit_events(self._store, [AuditEvent(
            org_id=org_id, category="integration", activity_type="connection_test_query",
            actor_type="user", actor_id=actor_id, integration_key=connection_id, tool=rec.name,
            outcome="applied" if result["status"] == "ok" else "failed",
        ).to_row()])
        return result

    def _read(
        self, org_id: str, connection: str, tool_record: ToolRecord,
        arguments: Mapping[str, Any] | None,
        *, investigation_id: str | None = None, task_id: str | None = None,
        turn_id: str | None = None, action_id: str | None = None,
        setup_url: str | None = None, setup_headers: Mapping[str, str] | None = None,
        original: dict | None = None,
        set_trail_args=None,
    ) -> ReadResult | RefusedRead | ConnectorReadOutput:
        tool = tool_record.name
        if tool_record.kind != ToolKind.READ:
            raise ToolBlockedError(f"tool {tool!r} is not a read tool")
        permission, _ = effective_permission(tool_record, task_id, lookup=self._override_for_task)
        if permission == ToolPermission.BLOCKED:
            raise ToolBlockedError(f"tool {tool!r} is blocked")
        if permission == ToolPermission.NEEDS_APPROVAL:
            raise ToolBlockedError(f"tool {tool!r} requires approval")

        # 3. Validate arguments against JSON schema; refuse with no connector call and no evidence row.
        args_dict = dict(arguments or {})
        schema = _schema_for_record(tool_record)
        if schema:
            try:
                jsonschema.validate(instance=args_dict, schema=dict(schema))
            except jsonschema.ValidationError as exc:
                raise ToolValidationError(exc.message) from exc

        if setup_url is None:
            connection_id, target_url, header_template, plugin = self._resolve_connection(org_id, connection, tool_record)
        else:
            connection_id, target_url, header_template, plugin = connection, setup_url, dict(setup_headers or {}), None
            if not target_url:
                raise ToolBlockedError("The connection has no target URL.")
            target_url = target_url.rstrip("/") + SETUP_PATHS.get(tool, "")
        if original and connection_id != original["connection_id"]:
            raise ToolValidationError("retained query connection has changed")
        telemetry_kind = None if tool == PROM_ALERTS_TOOL else (
            TELEMETRY_TOOLS.get(tool) or INSTANT_TOOLS.get(tool)
            or TELEMETRY_KINDS.get(plugin) or TELEMETRY_KINDS.get(connection)
        )

        def refuse(reason: str, start: datetime | None = None) -> RefusedRead:
            if investigation_id is None:
                raise GuardRefusal(reason)
            row = add_evidence(
                self._store, org_id, investigation_id, source=connection,
                connection_id=connection_id, tool=tool, range_start=start, range_end=now, refused=True,
                turn_id=turn_id, action_id=action_id,
            )
            return RefusedRead(reason, row["id"])

        # 4. Apply limits before secret injection or connector dispatch.
        now = self._clock()
        range_end = original["range_end"] if original else now
        try:
            range_s = (original["range_end"] - original["range_start"]).total_seconds() if original else (
                parse_since_seconds(str(args_dict.get("since") or "30m"))
            )
        except ValueError as exc:
            raise ToolValidationError(str(exc)) from exc
        if range_s <= 0:
            raise ToolValidationError("since must be positive")
        if telemetry_kind:
            try:
                require_read_endpoint(
                    telemetry_kind, "GET", target_url,
                    operation="query" if tool in INSTANT_TOOLS else "query_range" if tool in TELEMETRY_TOOLS else None,
                )
                query = args_dict.get("query")
                if not isinstance(query, str):
                    raise GuardRefusal("invalid_query")
                require_query(
                    telemetry_kind, query, range_s=0 if tool in INSTANT_TOOLS else range_s,
                    max_range_s=self._limits.max_range_s,
                    max_indices=self._limits.max_indices,
                )
            except GuardRefusal as exc:
                return refuse(str(exc))
        elif range_s > self._limits.max_range_s:
            range_s = self._limits.max_range_s
            args_dict["since"] = f"{range_s}s"
        range_start = original["range_start"] if original else now - timedelta(seconds=range_s)

        if "limit" in args_dict:
            args_dict["limit"] = min(int(args_dict["limit"]), self._limits.max_limit)
        elif tool == "loki_query_range":
            args_dict["limit"] = self._limits.default_limit
        elif tool in INSTANT_TOOLS:
            args_dict["limit"] = min(self._limits.default_limit, self._limits.max_limit)

        raw_timeout = float(args_dict.get("timeout_s", self._limits.default_timeout_s))
        timeout_s = min(max(1.0, raw_timeout), self._limits.max_timeout_s, MAX_TIMEOUT_S)

        # 5. Inject read secrets (M02-04), check destination (M02-03) and egress allowlist (M17-07), call connector.
        injection = resolve_read_headers(self._secret_store, org_id, connection_id, header_template)
        if set_trail_args is not None:
            set_trail_args(args_dict, injection.scrub)
        self.check_outbound_policy(org_id, connection_id, target_url)

        handler = self._connectors.get(tool) or self._connectors.get(connection)
        if plugin != "mcp" and handler is None:
            raise ToolBlockedError(f"no read connector registered for tool {tool!r} on connection {connection!r}")

        ctx = ConnectorCallContext(
            org_id=org_id,
            investigation_id=investigation_id,
            connection_name=connection,
            connection_id=connection_id,
            tool=tool,
            arguments=args_dict,
            headers=injection.apply({}),
            timeout_s=timeout_s,
            range_start=range_start,
            range_end=range_end,
            target_url=target_url,
        )
        # 6. Redact the result (scrub injected secrets + M06-02 redaction) and hash returned bytes.
        def redact(text: str) -> str:
            patterns = load_redaction_patterns(required=True)
            return redact_text(injection.scrub(text), patterns=patterns)

        try:
            output = self._external_mcp_read(ctx, tool_record) if plugin == "mcp" else handler(ctx)
            redacted = redact_for_forwarding(output.text, redact)
            query_text = output.query_text or str(args_dict.get("query") or json.dumps(args_dict, sort_keys=True))
            if investigation_id is not None:
                redacted_query = redact_for_forwarding(query_text, redact)
        except GuardRefusal as exc:
            return refuse(str(exc), range_start)
        if investigation_id is None:
            return ConnectorReadOutput(text=redacted, row_count=output.row_count)
        result_body = redacted.encode("utf-8")
        result_sha256 = hashlib.sha256(result_body).hexdigest()

        # 7. Write the evidence row BEFORE returning the result.
        evidence = add_evidence(
            self._store,
            org_id,
            investigation_id,
            source=connection,
            connection_id=connection_id,
            tool=tool,
            turn_id=turn_id,
            action_id=action_id,
            query_text=redacted_query,
            range_start=range_start,
            range_end=range_end,
            result_hash=result_sha256,
            result_sha256=result_sha256,
            result_bytes=len(result_body),
            result={
                "connection": connection,
                "tool": tool,
                "row_count": output.row_count,
                **({"query_options": {
                    key: args_dict[key] for key in ("limit", "direction", "step") if key in args_dict
                }} if tool in TELEMETRY_TOOLS else {}),
                **({"replay_of": original["id"]} if original else {}),
            },
            result_redacted=redacted,
            row_count=output.row_count,
        )

        # 8. Return the redacted result.
        return ReadResult(
            text=redacted,
            evidence_id=evidence["id"],
            result_sha256=result_sha256,
            row_count=output.row_count,
            connection=connection,
            connection_id=connection_id,
            tool=tool,
            org_id=org_id,
            investigation_id=investigation_id,
            range_start=range_start,
            range_end=range_end,
        )
