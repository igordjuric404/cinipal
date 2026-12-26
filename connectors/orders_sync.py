"""Built-in demo plugin for the orders-sync service."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Mapping

from tools.registry import demo_tool_specs

from .base import ConnectorPlugin, HealthResult, SecretValues, ToolDef, redact_with_secrets

_USER_AGENT = "Cinipal-Connection-Health/1.0"


class OrdersSyncPlugin(ConnectorPlugin):
    """Verify and describe the synthetic Acme orders-sync/payment-webhook service."""

    plugin_id = "orders-sync"
    scope_text = (
        "Network access to the service: GET /healthz (read) and POST /admin/fix/* (write). "
        "The service has no roles or token scopes."
    )
    config_schema: Mapping[str, Any] = {
        "type": "object",
        "required": ["base_url"],
        "additionalProperties": False,
        "properties": {
            "base_url": {
                "type": "string",
                "pattern": "^https?://(?:[A-Za-z0-9.-]+|\\[[0-9A-Fa-f:]+\\])(?::[0-9]{1,5})?/?$",
                "minLength": 8,
                "maxLength": 300,
            },
            "timeout_s": {
                "type": "number",
                "minimum": 0.1,
                "maximum": 30,
            },
        },
    }

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        base_url = str(config.get("base_url", "")).rstrip("/")
        timeout = float(config.get("timeout_s", 5.0))
        headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
        read_secret = secrets.get("read")
        if read_secret:
            token = read_secret.decode("utf-8", errors="ignore") if isinstance(read_secret, bytes) else str(read_secret)
            if token:
                headers["Authorization"] = f"Bearer {token}"
        started = time.monotonic()
        try:
            request = urllib.request.Request(f"{base_url}/healthz", headers=headers, method="GET")
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read(4096)
                latency = int((time.monotonic() - started) * 1000)
                if not 200 <= response.status < 300:
                    return HealthResult(False, f"health endpoint returned HTTP {response.status}", latency)
                try:
                    payload = json.loads(body.decode("utf-8")) if body else {}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = {}
                if payload.get("ok") is False:
                    return HealthResult(False, "health endpoint reports not ready", latency)
                return HealthResult(True, f"health endpoint returned HTTP {response.status}", latency)
        except urllib.error.HTTPError as exc:
            latency = int((time.monotonic() - started) * 1000)
            return HealthResult(False, f"health endpoint returned HTTP {exc.code}", latency)
        except Exception as exc:
            latency = int((time.monotonic() - started) * 1000)
            detail = redact_with_secrets(f"health check failed: {type(exc).__name__}: {exc}", secrets)
            return HealthResult(False, detail, latency)

    def tools(self) -> list[ToolDef]:
        declarations = []
        for spec in demo_tool_specs():
            kind = spec.kind.value if hasattr(spec.kind, "value") else str(spec.kind or "write")
            service = spec.metadata.get("service", "orders-sync")
            declarations.append(ToolDef(
                name=spec.name,
                kind=kind,
                input_schema=spec.input_schema or {},
                description=f"Demo remediation action {spec.name} on {service}.",
                metadata=dict(spec.metadata),
            ))
        return declarations

    def webhook_parsers(self) -> dict[str, Any]:
        return {}
