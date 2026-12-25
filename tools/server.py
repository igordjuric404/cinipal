"""Tool server core: one controlled boundary between agents and connectors (M02-05).

Every read call runs in strict order:
  1. Authenticate per-turn token (bound to org_id + investigation_id).
  2. Look up tool and permission (M02-01); refuse blocked or non-read tools with no evidence row.
  3. Validate arguments against the tool's JSON schema; refuse with no connector call and no evidence row.
  4. Apply limits (time range cap, row limit cap, timeout cap).
  5. Inject read secrets only (M02-04, caller='tool_server'), check connection destinations (M02-03)
     and outbound egress allowlist (M17-07), then invoke the connector.
  6. Redact the result (injected secret scrubbing + M06-02 redaction) and compute SHA-256 of returned bytes.
  7. Write the evidence row before returning.
  8. Return the redacted result.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

import jsonschema

from connector.app.audit_redact import redact_text
from connector.app.store.ledger import add_evidence
from connectors.store import ConnectionStoreBase
from gateway.http import EgressConfig, EgressHTTPClient
from secrets_store.store import SecretStore
from tools.formatters import format_loki_response, format_prom_response, parse_since_seconds
from tools.inject import resolve_read_headers
from tools.registry import (
    ClassifiedBy,
    ToolKind,
    ToolPermission,
    ToolRecord,
    ToolRegistryBase,
    ToolSpec,
)
from tools.tokens import TokenRevocationList, TurnTokenClaims, verify_turn_token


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
    max_range_s: int = 86400
    max_limit: int = 200
    default_limit: int = 100
    max_timeout_s: float = 20.0
    default_timeout_s: float = 20.0


@dataclass(frozen=True)
class ConnectorCallContext:
    org_id: str
    investigation_id: str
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

BUILTIN_SCHEMAS: dict[str, dict[str, Any]] = {
    "loki_query_range": LOKI_QUERY_SCHEMA,
    "prom_query_range": PROM_QUERY_SCHEMA,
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


def _clamp_duration(since_raw: str, max_range_s: int) -> tuple[str, int]:
    seconds = parse_since_seconds(since_raw)
    if seconds <= 0:
        raise ToolValidationError("since must be positive")
    if seconds > max_range_s:
        return f"{max_range_s}s", max_range_s
    return since_raw, seconds


def _default_loki_url() -> str:
    return (os.environ.get("LOKI_URL") or "http://lgtm:3100").rstrip("/")


def _default_prom_url() -> str:
    return (os.environ.get("PROM_URL") or "http://lgtm:9090").rstrip("/")


def _http_get_json(url: str, params: Mapping[str, Any], headers: Mapping[str, str], timeout_s: float) -> dict[str, Any]:
    qs = urllib.parse.urlencode(params)
    full_url = f"{url}?{qs}" if qs else url
    req = urllib.request.Request(full_url, headers=dict(headers), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        raise ConnectorCallError(f"upstream HTTP {exc.code}: {body[:200]}") from exc
    except Exception as exc:
        raise ConnectorCallError(f"upstream request failed: {exc}") from exc
    try:
        data = json.loads(raw)
    except Exception as exc:
        raise ConnectorCallError(f"upstream returned invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConnectorCallError("upstream JSON payload was not an object")
    return data


def _builtin_loki_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    params = {
        "query": ctx.arguments["query"],
        "since": ctx.arguments.get("since", "30m"),
        "limit": str(ctx.arguments.get("limit", 100)),
        "direction": ctx.arguments.get("direction", "backward"),
    }
    payload = _http_get_json(ctx.target_url, params, ctx.headers, ctx.timeout_s)
    text, row_count = format_loki_response(payload)
    return ConnectorReadOutput(text=text, row_count=row_count, query_text=str(ctx.arguments["query"]))


def _builtin_prom_handler(ctx: ConnectorCallContext) -> ConnectorReadOutput:
    params = {
        "query": ctx.arguments["query"],
        "start": str(int(ctx.range_start.timestamp())),
        "end": str(int(ctx.range_end.timestamp())),
        "step": str(ctx.arguments.get("step", "60s")),
    }
    payload = _http_get_json(ctx.target_url, params, ctx.headers, ctx.timeout_s)
    text, row_count = format_prom_response(payload)
    return ConnectorReadOutput(text=text, row_count=row_count, query_text=str(ctx.arguments["query"]))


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
    ) -> None:
        self._registry = tool_registry
        self._store = evidence_store
        self._secret_store = secret_store
        self._connection_store = connection_store
        self._egress_config = egress_config
        self._egress_client = EgressHTTPClient(egress_config) if egress_config is not None else None
        self._token_secret = token_secret
        self._revocations = revocations or TokenRevocationList()
        self._limits = limits or ReadLimits()
        self._allow_insecure_internal = allow_insecure_internal
        self._clock = clock or (lambda: datetime.now(timezone.utc))

        self._connectors: dict[str, ConnectorHandler] = {
            "loki_query_range": _builtin_loki_handler,
            "prom_query_range": _builtin_prom_handler,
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
        return verify_turn_token(
            token,
            secret=self._token_secret,
            expected_org_id=expected_org_id,
            expected_investigation_id=expected_investigation_id,
            revoked_investigations=revoked_invs,
            revoked_jtis=revoked_jtis,
        )

    def list_tools(
        self,
        token: str | None,
        *,
        expected_investigation_id: str | None = None,
    ) -> list[dict[str, Any]]:
        claims = self.authenticate(token, expected_investigation_id=expected_investigation_id)
        records = self._registry.list_tools(claims.org_id)
        out: list[dict[str, Any]] = []
        for rec in records:
            if rec.kind != ToolKind.READ or rec.permission == ToolPermission.BLOCKED:
                continue
            schema = _schema_for_record(rec)
            out.append({
                "name": rec.name,
                "kind": rec.kind.value,
                "permission": rec.permission.value,
                "connection_id": rec.connection_id,
                "input_schema": dict(schema or {}),
                "input_schema_sha256": rec.input_schema_sha256,
            })
        return out

    def _resolve_connection(
        self,
        org_id: str,
        connection: str,
        tool_record: ToolRecord,
    ) -> tuple[str | None, str, dict[str, str]]:
        """Return (connection_id, target_url, header_template)."""
        conn_id = tool_record.connection_id
        target_url = self._endpoint_urls.get(connection) or self._endpoint_urls.get(tool_record.name) or ""
        headers = dict(self._header_templates.get(connection, {}))
        headers.update(self._header_templates.get(tool_record.name, {}))

        if self._connection_store is not None:
            record = None
            if conn_id:
                record = self._connection_store.get_connection(conn_id, org_id=org_id)
            if record is None:
                record = self._connection_store.get_by_name(org_id, connection)
            if record is None:
                for candidate in self._connection_store.list_connections(org_id):
                    if candidate.id == connection or candidate.name == connection or candidate.plugin == connection:
                        record = candidate
                        break
            if record is not None:
                conn_id = record.id
                cfg_url = str(record.config.get("base_url") or record.config.get("url") or "").strip()
                if cfg_url and not target_url:
                    target_url = cfg_url
                cfg_headers = record.config.get("headers")
                if isinstance(cfg_headers, Mapping):
                    for k, v in cfg_headers.items():
                        headers.setdefault(str(k), str(v))

        return conn_id, target_url, headers

    def _check_outbound_policy(self, org_id: str, connection_id: str | None, target_url: str) -> None:
        if not target_url:
            return
        if self._connection_store is not None and connection_id is not None:
            self._connection_store.require_destination(org_id, connection_id, target_url)
        if self._egress_client is not None:
            self._egress_client._check_host(target_url)
            if not self._allow_insecure_internal:
                self._egress_client._check_scheme(target_url)

    def _lookup_tool(self, org_id: str, connection: str, tool: str) -> ToolRecord | None:
        rec = self._registry.find_by_name(org_id, connection, tool)
        if rec is not None:
            return rec
        for candidate in self._registry.list_tools(org_id):
            if candidate.name == tool:
                return candidate
        return None

    def read(
        self,
        *,
        token: str | None,
        connection: str,
        tool: str,
        arguments: Mapping[str, Any] | None = None,
        expected_investigation_id: str | None = None,
    ) -> ReadResult:
        # 1. Authenticate per-turn token (bound to org_id + investigation_id).
        claims = self.authenticate(token, expected_investigation_id=expected_investigation_id)

        # 2. Look up tool and permission (M02-01); refuse blocked/unknown/non-read with no evidence row.
        tool_record = self._lookup_tool(claims.org_id, connection, tool)
        if tool_record is None:
            raise ToolBlockedError(f"unknown tool {tool!r}")
        if tool_record.kind != ToolKind.READ:
            raise ToolBlockedError(f"tool {tool!r} is not a read tool")
        if tool_record.permission == ToolPermission.BLOCKED:
            raise ToolBlockedError(f"tool {tool!r} is blocked")

        # 3. Validate arguments against JSON schema; refuse with no connector call and no evidence row.
        args_dict = dict(arguments or {})
        schema = _schema_for_record(tool_record)
        if schema:
            try:
                jsonschema.validate(instance=args_dict, schema=dict(schema))
            except jsonschema.ValidationError as exc:
                raise ToolValidationError(exc.message) from exc

        # 4. Apply limits (range cap, row limit cap, timeout cap).
        now = self._clock()
        since_raw = str(args_dict.get("since") or "30m")
        try:
            clamped_since, range_s = _clamp_duration(since_raw, self._limits.max_range_s)
        except ValueError as exc:
            raise ToolValidationError(str(exc)) from exc
        if "since" in args_dict:
            args_dict["since"] = clamped_since
        range_end = now
        range_start = now - timedelta(seconds=range_s)

        if "limit" in args_dict:
            args_dict["limit"] = min(int(args_dict["limit"]), self._limits.max_limit)
        elif tool == "loki_query_range":
            args_dict["limit"] = self._limits.default_limit

        raw_timeout = float(args_dict.get("timeout_s", self._limits.default_timeout_s))
        timeout_s = min(max(raw_timeout, 1.0), self._limits.max_timeout_s)

        # 5. Inject read secrets (M02-04), check destination (M02-03) and egress allowlist (M17-07), call connector.
        connection_id, target_url, header_template = self._resolve_connection(claims.org_id, connection, tool_record)
        injection = resolve_read_headers(self._secret_store, claims.org_id, connection_id, header_template)
        self._check_outbound_policy(claims.org_id, connection_id, target_url)

        handler = self._connectors.get(tool) or self._connectors.get(connection)
        if handler is None:
            raise ToolBlockedError(f"no read connector registered for tool {tool!r} on connection {connection!r}")

        ctx = ConnectorCallContext(
            org_id=claims.org_id,
            investigation_id=claims.investigation_id,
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
        output = handler(ctx)

        # 6. Redact the result (scrub injected secrets + M06-02 redaction) and hash returned bytes.
        scrubbed = injection.scrub(output.text)
        redacted = redact_text(scrubbed)
        result_sha256 = hashlib.sha256(redacted.encode("utf-8")).hexdigest()

        query_text = output.query_text or str(args_dict.get("query") or json.dumps(args_dict, sort_keys=True))
        redacted_query = redact_text(injection.scrub(query_text))

        # 7. Write the evidence row BEFORE returning the result.
        evidence = add_evidence(
            self._store,
            claims.org_id,
            claims.investigation_id,
            source=connection,
            connection_id=connection_id,
            tool=tool,
            query_text=redacted_query,
            range_start=range_start,
            range_end=range_end,
            result_hash=result_sha256,
            result_sha256=result_sha256,
            result={
                "connection": connection,
                "tool": tool,
                "text": redacted,
                "row_count": output.row_count,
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
            org_id=claims.org_id,
            investigation_id=claims.investigation_id,
            range_start=range_start,
            range_end=range_end,
        )
