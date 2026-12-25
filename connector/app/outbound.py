"""The connector's outbound HTTP client: each call writes one `integration_call` audit row (M06-05).

The row holds the method, the URL without credentials, query string and fragment, the size and
SHA-256 of the request body, the status and the outcome. Request bodies, response bodies and
headers are never stored (D11). Slack SDK calls and the connector's calls to Cinipal's own control
API do not go through this client.
"""

import hashlib
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from tools.inject import ResolvedHeaders

from . import audit, audit_redact
from . import messages as M
from .store import audit as store_audit

MAX_ERROR_CHARS = 500


@dataclass(frozen=True)
class OutboundResponse:
    status: int
    body: bytes = b""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A followed redirect would be a second call with no audit row, so a 3xx is returned as is."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def safe_url(url: str) -> str:
    """Scheme, host, port and redacted path only."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return "[invalid url]"
    if ":" in host:
        host = f"[{host}]"
    # Redact the decoded path, so a percent-encoded email or token is found too.
    decoded = unquote(parts.path)
    redacted = audit_redact.redact_text(decoded)
    path = parts.path if redacted == decoded else redacted
    return f"{parts.scheme}://{host}{f':{port}' if port else ''}{path}"


def safe_error(error: Exception, url: str) -> str:
    """Error text without the parts of `url` that `safe_url` removes (urllib may quote them)."""
    text = str(error) or type(error).__name__
    authority = url.partition("://")[2].partition("/")[0]
    if "@" in authority:
        for part in authority.rpartition("@")[0].split(":"):
            if part:
                text = text.replace(part, audit_redact.REDACTED_SECRET)
    if "?" in url or "#" in url:
        text = re.sub(r"[?#].*", audit_redact.REDACTED_SECRET, text, flags=re.DOTALL)
    return audit_redact.redact_text(text)[:MAX_ERROR_CHARS]


def _read_result(resp, limit: int, injection: ResolvedHeaders | None = None) -> bytes:
    try:
        if injection is None:
            return resp.read(limit)
        # A value can be cut where the read stops: read past the limit, then drop that tail.
        size = limit + injection.longest_value
        data = resp.read(size)
        clean = injection.scrub_bytes(data)
        if len(data) == size:
            clean = clean[:len(clean) - injection.longest_value]
        return clean[:limit]
    except Exception as e:
        text = injection.scrub(str(e)) if injection else e
        print(f"response body not read: {M.redact(text)}", flush=True)
        return b""


class OutboundClient:
    def __init__(self, store, org_id: str, *, transport: Callable | None = None):
        self.store = store
        self.org_id = org_id
        self._transport = transport or _open

    def request(
        self,
        method: str,
        url: str,
        *,
        integration_key: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30,
        action_id: str | None = None,
        incident_id: str = "",
        investigation_id: str | None = None,
        read_body: bool = False,
        result_limit: int | None = None,
        injection: ResolvedHeaders | None = None,
    ) -> OutboundResponse:
        """Send one request. Any HTTP status is returned; a transport error is raised.

        `result_limit` is for writes: it returns up to that many bytes of the body, also for an
        error status, and a failed read gives an empty body, because the call already ran.

        `injection` adds its headers, with secret values, on the wire only. The values are removed
        from the response body and from a transport error before anything else sees them."""
        started = time.monotonic()
        status = error = None
        try:
            sent_headers = injection.apply(headers or {}) if injection else headers or {}
            req = urllib.request.Request(url, data=body, headers=sent_headers, method=method)
            try:
                with self._transport(req, timeout=timeout) as resp:
                    status = resp.status
                    if result_limit is not None:
                        return OutboundResponse(status, _read_result(resp, result_limit, injection))
                    result = resp.read() if read_body else b""
                    return OutboundResponse(status, injection.scrub_bytes(result) if injection else result)
            except urllib.error.HTTPError as e:
                status = e.code
                result = b"" if result_limit is None else _read_result(e, result_limit, injection)
                e.close()
                return OutboundResponse(status, result)
        except Exception as e:
            error = injection.scrub_error(e) if injection else e
            if error is e:
                raise
        finally:
            duration_ms = round((time.monotonic() - started) * 1000)
            self._record(method, url, body or b"", status, error, duration_ms,
                         integration_key, action_id, incident_id, investigation_id)
        raise error  # outside the except block, so the original error is not its __context__

    def _record(
        self, method, url, body, status, error, duration_ms,
        integration_key, action_id, incident_id, investigation_id,
    ) -> None:
        """A failed audit write must not hide the result of a call that already ran."""
        ok = error is None and status is not None and 200 <= status < 300
        try:
            event = audit.AuditEvent(
                org_id=self.org_id,
                category="integration",
                activity_type="integration_call",
                actor_type="system",
                integration_key=integration_key,
                action_id=action_id,
                incident_id=incident_id,
                investigation_id=investigation_id,
                payload={
                    "type": "integration_call",
                    "audit": True,
                    "method": method,
                    "url": safe_url(url),
                    "request_body_bytes": len(body),
                    "request_body_sha256": hashlib.sha256(body).hexdigest(),
                    "status": status,
                    "outcome": "success" if ok else "error",
                    "error": safe_error(error, url) if error is not None else None,
                    "duration_ms": duration_ms,
                },
            )
            store_audit.insert_audit_events(self.store, [event.to_row()])
        except Exception as e:
            print(f"integration_call audit row not written: {M.redact(e)}", flush=True)
