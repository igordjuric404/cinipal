"""Secret-free HTTP audit logging for the Cinipal outbound gateway (M17-08).

Implements REQ-INT-017 and REQ-INT-018:
- When ``enableAuditLogging`` is true, every external HTTP request produces one
  structured audit record tagged ``"audit": True`` with ``method``, ``url``
  (query string redacted), ``body`` (redacted or omitted), ``status``,
  ``integration_key``, ``outcome``, ``ts`` and ``org_id``.
- Authentication secrets (``Authorization``, ``Cookie``, ``X-*`` token headers,
  URL userinfo/query params, JSON secret fields, and any value matching the
  secret forms in ``connector/app/messages.py``) are stripped before the record
  is built.
- Records are stored as append-only rows in the M06 ``audit_events`` table
  (never in ``events.jsonl``).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REDACTED = "[redacted]"
DEFAULT_MAX_BODY_CHARS = 4096

# Fallback token patterns mirroring connector/app/messages.py plus common auth/vendor tokens.
_EXTRA_SECRET_RE = re.compile(
    r"("
    r"xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+"
    r"|sk-ant-[A-Za-z0-9_-]+|sk-proj-[A-Za-z0-9_-]+|sk-svcacct-[A-Za-z0-9_-]+|sk-[A-Za-z0-9]{20,}"
    r"|key_[A-Za-z0-9_-]{16,}|crsr_[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r")"
)

_AUTH_SCHEME_RE = re.compile(
    r"(?i)\b(Bearer|Basic|Token|ApiKey|Digest|AWS4-HMAC-SHA256)\s+[A-Za-z0-9._~+/=-]{4,}"
)

_HEADER_LINE_SECRET_RE = re.compile(
    r"(?im)^((?:Proxy-)?Authorization|Cookie|Set-Cookie|X-[A-Za-z0-9-]*(?:Token|Key|Secret|Auth|Session|Cookie|Credential)[A-Za-z0-9-]*)\s*:\s*.*$"
)

_SENSITIVE_HEADER_EXACT = frozenset({
    "authorization",
    "proxy-authorization",
    "cookie",
    "set-cookie",
    "api-key",
    "apikey",
    "x-api-key",
    "x-auth-token",
    "x-access-token",
    "x-csrf-token",
    "x-xsrf-token",
    "x-session-token",
    "x-vault-token",
    "x-datadog-api-key",
    "x-datadog-app-key",
    "dd-api-key",
    "dd-application-key",
})

_SENSITIVE_HEADER_SUBSTRINGS = (
    "token",
    "secret",
    "key",
    "auth",
    "cookie",
    "session",
    "credential",
    "password",
    "passwd",
    "signature",
)

_SENSITIVE_BODY_KEYS = frozenset({
    "password",
    "passwd",
    "secret",
    "client_secret",
    "api_key",
    "apikey",
    "app_key",
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "auth_token",
    "authorization",
    "cookie",
    "cookies",
    "credential",
    "credentials",
    "private_key",
    "signing_key",
    "session_id",
    "session_token",
})


def _load_messages_redact() -> Callable[[str], str] | None:
    for mod_name in ("connector.app.messages", "app.messages"):
        try:
            mod = __import__(mod_name, fromlist=["redact"])
            fn = getattr(mod, "redact", None)
            if callable(fn):
                return fn
        except Exception:
            continue
    return None


def _load_audit_modules() -> tuple[Any, Any]:
    for audit_mod_name, store_mod_name in (
        ("connector.app.audit", "connector.app.store.audit"),
        ("app.audit", "app.store.audit"),
    ):
        try:
            audit_mod = __import__(audit_mod_name, fromlist=["AuditEvent"])
            store_mod = __import__(store_mod_name, fromlist=["insert_audit_events"])
            return audit_mod, store_mod
        except Exception:
            continue
    raise ImportError("Could not import Cinipal M06 audit modules")


def is_sensitive_header(name: str) -> bool:
    """Return True for Authorization, Cookie, X-* token headers, and other secret headers."""
    lower = name.strip().lower()
    if lower in _SENSITIVE_HEADER_EXACT:
        return True
    if lower.startswith("x-") and any(sub in lower for sub in _SENSITIVE_HEADER_SUBSTRINGS):
        return True
    return any(sub in lower for sub in ("authorization", "cookie", "token", "secret", "password", "api-key", "apikey"))


def extract_header_secrets(headers: Mapping[str, Any] | None) -> tuple[str, ...]:
    """Collect raw values of sensitive headers so they can be stripped from URL/body too."""
    if not headers:
        return ()
    secrets: list[str] = []
    for key, value in headers.items():
        if not isinstance(key, str) or value is None:
            continue
        raw = str(value).strip()
        if not raw:
            continue
        if is_sensitive_header(key):
            secrets.append(raw)
            # Also capture the credential part after 'Bearer ' / 'Basic ' / 'Token '
            parts = raw.split(None, 1)
            if len(parts) == 2 and len(parts[1].strip()) >= 4:
                secrets.append(parts[1].strip())
            # Also capture individual cookie values (name=value; ...)
            if key.strip().lower() in {"cookie", "set-cookie"}:
                for chunk in raw.split(";"):
                    chunk = chunk.strip()
                    if "=" in chunk:
                        _, cval = chunk.split("=", 1)
                        cval = cval.strip()
                        if len(cval) >= 4:
                            secrets.append(cval)
    # Longest first so partial replacements never leave fragments
    return tuple(sorted(set(secrets), key=len, reverse=True))


def strip_sensitive_headers(headers: Mapping[str, Any] | None) -> dict[str, str]:
    """Return a copy of headers with Authorization, Cookie, X-* token and secret-bearing values removed."""
    if not headers:
        return {}
    cleaned: dict[str, str] = {}
    for key, value in headers.items():
        if not isinstance(key, str) or value is None:
            continue
        if is_sensitive_header(key):
            continue
        raw = str(value)
        redacted = redact_text(raw)
        if redacted != raw:
            continue
        cleaned[key] = redacted
    return cleaned


def redact_text(text: str, *, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub secret forms (messages.py + gateway patterns + explicit header secrets) from text."""
    out = str(text)
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            out = out.replace(secret, REDACTED)
    messages_redact = _load_messages_redact()
    if messages_redact is not None:
        out = messages_redact(out)
    out = _HEADER_LINE_SECRET_RE.sub(rf"\1: {REDACTED}", out)
    out = _AUTH_SCHEME_RE.sub(rf"\1 {REDACTED}", out)
    out = _EXTRA_SECRET_RE.sub(REDACTED, out)
    return out


def redact_url(url: str, *, extra_secrets: Iterable[str] = ()) -> str:
    """Redact userinfo, all query parameter values, and any secret tokens from a URL."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{host}:{parts.port}" if parts.port is not None else host
    if parts.username or parts.password:
        netloc = f"{REDACTED}@{netloc}"

    path = redact_text(parts.path, extra_secrets=extra_secrets)

    if parts.query:
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        if pairs:
            redacted_pairs = [(redact_text(k, extra_secrets=extra_secrets), REDACTED) for k, _ in pairs]
            query = urlencode(redacted_pairs, safe="[]")
        else:
            query = REDACTED
    else:
        query = ""

    fragment = redact_text(parts.fragment, extra_secrets=extra_secrets) if parts.fragment else ""
    return urlunsplit((parts.scheme, netloc, path, query, fragment))


def _redact_json_value(value: Any, *, extra_secrets: tuple[str, ...]) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).strip().lower()
            if key_lower in _SENSITIVE_BODY_KEYS or any(
                sub in key_lower for sub in ("password", "secret", "token", "api_key", "apikey", "cookie", "authorization")
            ):
                out[k] = REDACTED
            else:
                out[k] = _redact_json_value(v, extra_secrets=extra_secrets)
        return out
    if isinstance(value, list):
        return [_redact_json_value(item, extra_secrets=extra_secrets) for item in value]
    if isinstance(value, str):
        return redact_text(value, extra_secrets=extra_secrets)
    return value


def redact_body(
    body: Any,
    *,
    omit_body: bool = False,
    extra_secrets: Iterable[str] = (),
    max_chars: int = DEFAULT_MAX_BODY_CHARS,
) -> str | None:
    """Redact a request body (bytes, str, dict/list) or return None when omitted/absent."""
    if omit_body or body is None:
        return None
    secrets = tuple(extra_secrets)
    if isinstance(body, (bytes, bytearray)):
        text = body.decode("utf-8", errors="replace")
    elif isinstance(body, (dict, list)):
        text = json.dumps(_redact_json_value(body, extra_secrets=secrets), sort_keys=True)
    else:
        text = str(body)

    if not text:
        return ""

    stripped = text.strip()
    if (stripped.startswith("{") and stripped.endswith("}")) or (
        stripped.startswith("[") and stripped.endswith("]")
    ):
        try:
            parsed = json.loads(stripped)
            text = json.dumps(_redact_json_value(parsed, extra_secrets=secrets), sort_keys=True)
        except (ValueError, TypeError):
            text = redact_text(text, extra_secrets=secrets)
    else:
        text = redact_text(text, extra_secrets=secrets)

    if len(text) > max_chars:
        return text[:max_chars] + "...[truncated]"
    return text


def http_outcome(status: int | None, *, refused: bool = False) -> str:
    """Map an HTTP status or refusal to a valid M06 AuditEvent outcome."""
    if refused:
        return "not_applied"
    if isinstance(status, int):
        if 200 <= status < 300:
            return "applied"
        if 400 <= status < 500:
            return "not_applied"
    return "unknown"


def build_http_audit_record(
    *,
    method: str,
    url: str,
    status: int | None,
    integration_key: str,
    outcome: str,
    org_id: str | None = None,
    headers: Mapping[str, Any] | None = None,
    body: Any = None,
    omit_body: bool = False,
    ts: datetime | None = None,
) -> dict[str, Any]:
    """Build one secret-free HTTP audit record tagged ``audit: True`` (REQ-INT-017, REQ-INT-018)."""
    header_secrets = extract_header_secrets(headers)
    # Explicitly strip sensitive headers before building any part of the record.
    _ = strip_sensitive_headers(headers)
    now = (ts or datetime.now(timezone.utc)).astimezone(timezone.utc)
    record: dict[str, Any] = {
        "audit": True,
        "method": str(method).upper(),
        "url": redact_url(url, extra_secrets=header_secrets),
        "body": redact_body(body, omit_body=omit_body, extra_secrets=header_secrets),
        "status": status,
        "integration_key": redact_text(str(integration_key), extra_secrets=header_secrets),
        "outcome": outcome,
        "ts": now.isoformat(timespec="milliseconds"),
    }
    if org_id is not None:
        record["org_id"] = str(org_id)
    return record


def write_http_audit_event(store: Any, record: Mapping[str, Any]) -> dict[str, Any]:
    """Persist a secret-free HTTP audit record to the M06 append-only ``audit_events`` table."""
    org_id = record.get("org_id")
    if not org_id:
        raise ValueError("HTTP audit rows must carry org_id")
    audit_mod, store_mod = _load_audit_modules()
    ts_raw = record.get("ts")
    ts_dt = datetime.fromisoformat(ts_raw) if isinstance(ts_raw, str) else datetime.now(timezone.utc)
    if ts_dt.tzinfo is None:
        ts_dt = ts_dt.replace(tzinfo=timezone.utc)

    payload = {
        "audit": True,
        "method": record["method"],
        "url": record["url"],
        "body": record.get("body"),
        "status": record.get("status"),
        "integration_key": record["integration_key"],
        "outcome": record["outcome"],
        "ts": record["ts"],
    }
    event = audit_mod.AuditEvent(
        org_id=str(org_id),
        time=ts_dt,
        category="gateway",
        activity_type="http_request",
        actor_type="system",
        integration_key=str(record["integration_key"]),
        outcome=record["outcome"],
        payload=payload,
    )
    row = event.to_row()
    store_mod.insert_audit_events(store, [row])
    return row


def make_store_audit_writer(store: Any) -> Callable[[dict[str, Any]], None]:
    """Return an ``audit_writer`` callback that appends HTTP audit rows to the M06 audit store."""
    def _writer(record: dict[str, Any]) -> None:
        write_http_audit_event(store, record)
    return _writer
