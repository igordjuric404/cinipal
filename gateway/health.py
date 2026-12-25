"""Liveness and readiness probes for the Cinipal gateway and connector (M17-05, REQ-DEP-041).

- ``/healthz`` reports process liveness (HTTP 200 whenever the process is running).
- ``/readyz`` probes Slack socket connectivity, Loki, Prometheus, and Postgres with
  a short timeout, returning 200 when all are ready and 503 otherwise.
- Every error/detail string is scrubbed of URL credentials, query parameters, auth
  schemes, and secret token patterns before being placed in the response body.
"""

from __future__ import annotations

import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse

DEFAULT_HTTP_PORT = 8080
DEFAULT_PROBE_TIMEOUT_S = 2.0
REDACTED = "[redacted]"

_TOKEN_FALLBACK_RE = re.compile(
    r"("
    r"xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+"
    r"|sk-ant-[A-Za-z0-9_-]+|sk-proj-[A-Za-z0-9_-]+|sk-svcacct-[A-Za-z0-9_-]+|sk-[A-Za-z0-9]{20,}"
    r"|key_[A-Za-z0-9_-]{16,}|crsr_[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r")"
)
_AUTH_SCHEME_RE = re.compile(r"(?i)\b(Bearer|Basic|Token|ApiKey)\s+[A-Za-z0-9._~+/=-]{4,}")
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s@]+)@")
_QUERY_SECRET_RE = re.compile(r"([?&][^=\s&#]+=)[^&\s#]+")

HTTPProbe = Callable[[str, float], tuple[bool, str]]


def _messages_redact(text: str) -> str:
    for mod_name in ("connector.app.messages", "app.messages"):
        try:
            mod = __import__(mod_name, fromlist=["redact"])
            fn = getattr(mod, "redact", None)
            if callable(fn):
                return fn(text)
        except Exception:
            continue
    return text


def sanitize_detail(text: str) -> str:
    """Remove tokens, URL credentials, query values, and auth headers from health details."""
    cleaned = _messages_redact(str(text))
    cleaned = _URL_CREDS_RE.sub(rf"\1{REDACTED}@", cleaned)
    cleaned = _QUERY_SECRET_RE.sub(rf"\1{REDACTED}", cleaned)
    cleaned = _AUTH_SCHEME_RE.sub(rf"\1 {REDACTED}", cleaned)
    cleaned = _TOKEN_FALLBACK_RE.sub(REDACTED, cleaned)
    return cleaned.strip()[:200]


def resolve_http_port(env: Mapping[str, str] | None = None, *, default: int = DEFAULT_HTTP_PORT) -> int:
    """Resolve the gateway HTTP port from ``HTTP_PORT`` (default 8080, REQ-DEP-041)."""
    source = os.environ if env is None else env
    raw = (source.get("HTTP_PORT") or "").strip()
    if not raw:
        return default
    port = int(raw)
    if not (1 <= port <= 65535):
        raise ValueError(f"HTTP_PORT out of range: {port}")
    return port


def _default_http_probe(url: str, timeout_s: float) -> tuple[bool, str]:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "invalid probe url"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            if isinstance(status, int) and 200 <= status < 300:
                return True, "ok"
            return False, f"http {status}"
    except urllib.error.HTTPError as exc:
        return False, f"http {exc.code}"
    except Exception as exc:
        return False, sanitize_detail(f"{type(exc).__name__}: {exc}")


def _probe_postgres(store: Any) -> tuple[bool, str]:
    if store is None:
        return True, "not configured"
    if getattr(store, "is_memory", False):
        return True, "ok"
    try:
        with store.connection() as conn:
            conn.execute("SELECT 1")
        return True, "ok"
    except Exception as exc:
        return False, sanitize_detail(f"{type(exc).__name__}: {exc}")


def check_readiness(
    *,
    slack_connected: Callable[[], bool] | None = None,
    loki_url: str | None = None,
    prometheus_url: str | None = None,
    store: Any = None,
    timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
    http_probe: HTTPProbe | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Run all dependency readiness checks and return ``(ok, sanitized_body)``."""
    probe = http_probe or _default_http_probe
    checks: dict[str, dict[str, Any]] = {}

    if slack_connected is not None:
        try:
            slack_ok = bool(slack_connected())
            checks["slack"] = {"ok": slack_ok, "detail": "connected" if slack_ok else "disconnected"}
        except Exception as exc:
            checks["slack"] = {"ok": False, "detail": sanitize_detail(f"{type(exc).__name__}: {exc}")}

    if loki_url:
        try:
            ok, detail = probe(f"{loki_url.rstrip('/')}/ready", timeout_s)
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks["loki"] = {"ok": bool(ok), "detail": sanitize_detail(detail)}

    if prometheus_url:
        try:
            ok, detail = probe(f"{prometheus_url.rstrip('/')}/-/ready", timeout_s)
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        checks["prometheus"] = {"ok": bool(ok), "detail": sanitize_detail(detail)}

    if store is not None:
        pg_ok, pg_detail = _probe_postgres(store)
        checks["postgres"] = {"ok": pg_ok, "detail": sanitize_detail(pg_detail)}

    all_ok = all(item["ok"] for item in checks.values())
    return all_ok, {"ok": all_ok, "checks": checks}


def create_health_app(
    *,
    slack_connected: Callable[[], bool] | None = None,
    loki_url: str | None = None,
    prometheus_url: str | None = None,
    store: Any = None,
    timeout_s: float = DEFAULT_PROBE_TIMEOUT_S,
    http_probe: HTTPProbe | None = None,
) -> FastAPI:
    """Create a FastAPI app exposing ``/healthz`` (liveness) and ``/readyz`` (readiness)."""
    app = FastAPI()

    @app.get("/healthz")
    def healthz():
        return JSONResponse({"ok": True, "status": "alive"}, status_code=200)

    @app.get("/readyz")
    def readyz():
        ok, body = check_readiness(
            slack_connected=slack_connected,
            loki_url=loki_url,
            prometheus_url=prometheus_url,
            store=store,
            timeout_s=timeout_s,
            http_probe=http_probe,
        )
        return JSONResponse(body, status_code=200 if ok else 503)

    return app
