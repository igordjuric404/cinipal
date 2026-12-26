"""Replaces `$.load.<NAME>` header placeholders with secret values (M02-04, REQ-DEP-089, REQ-DEP-090).

The code that builds a request holds only placeholders. `resolve_headers()` loads the values, and the
outbound client calls `ResolvedHeaders.apply()` at the moment it sends. Runs in-process until M17
moves it into the gateway (D7).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from secrets_store import SECRET_NAME_RE, SecretStore

READ_CALLER = "tool_server"
WRITE_CALLER = "action_executor"
MCP_CALLER = "mcp_client"

REDACTED = "[redacted]"
# Takes the whole word, so `$.load.TOKEN-2` is an invalid name and not `TOKEN` plus `-2`.
_PLACEHOLDER_RE = re.compile(r"\$\.load\.(\S*)")
_MARKER_RE = re.compile(r"\$\.load", re.IGNORECASE)
_BAD_VALUE_RE = re.compile(r"[^\x20-\x7e]")


class InjectionError(Exception):
    """A header could not be resolved, so nothing was sent. The text never holds a secret value."""


class ScrubbedTransportError(Exception):
    """Stands in for a transport error whose text quoted a secret value."""


class ResolvedHeaders:
    """The header templates and secret values of one request. Its repr shows names only."""

    __slots__ = ("_templates", "_values")

    def __init__(self, templates: Mapping[str, str], values: Mapping[str, str]):
        self._templates = dict(templates)
        self._values = dict(values)

    def __repr__(self) -> str:
        return f"ResolvedHeaders(names={sorted(self._values)})"

    @property
    def longest_value(self) -> int:
        return max((len(value) for value in self._values.values()), default=0)

    def apply(self, headers: Mapping[str, str]) -> dict[str, str]:
        """The templates with values filled in, plus `headers`, which win and are sent as they are."""
        filled = {
            name: _PLACEHOLDER_RE.sub(lambda match: self._values[match.group(1)], text)
            for name, text in self._templates.items()
        }
        own = {name.lower() for name in headers}
        return {**{name: text for name, text in filled.items() if name.lower() not in own}, **headers}

    def scrub(self, text: str) -> str:
        for value in sorted(self._values.values(), key=len, reverse=True):
            text = text.replace(value, REDACTED)
        return text

    def scrub_bytes(self, data: bytes) -> bytes:
        for value in sorted(self._values.values(), key=len, reverse=True):
            data = data.replace(value.encode("ascii"), REDACTED.encode("ascii"))
        return data

    def scrub_error(self, error: Exception) -> Exception:
        """Return `error` itself when neither it nor its causes quote a value, else a replacement."""
        seen: set[int] = set()
        current: BaseException | None = error
        while current is not None and id(current) not in seen:
            seen.add(id(current))
            shown = f"{current} {current!r}"
            if self.scrub(shown) != shown:
                return ScrubbedTransportError(self.scrub(f"{type(error).__name__}: {error}"))
            current = current.__cause__ or current.__context__
        return error


def placeholder_names(headers: Mapping[str, str]) -> list[str]:
    """The secret names that header templates ask for. Raises on a malformed placeholder."""
    names: list[str] = []
    for header, text in headers.items():
        if not isinstance(text, str):
            raise InjectionError(f"header {header!r} must be text")
        if _MARKER_RE.search(header):
            raise InjectionError("a placeholder is allowed in a header value only")
        found = _PLACEHOLDER_RE.findall(text)
        if len(found) != len(_MARKER_RE.findall(text)) or not all(SECRET_NAME_RE.fullmatch(n) for n in found):
            raise InjectionError(f"header {header!r} has a malformed placeholder; use $.load.<NAME>")
        names.extend(name for name in found if name not in names)
    return names


def describe_placeholders(names: Iterable[str]) -> list[str]:
    """The form for logs and events."""
    return [f"$.load.{name}" for name in names]


def _resolve(
    secret_store: SecretStore | None,
    org_id: str,
    connection_id: str | None,
    headers: Mapping[str, str],
    *,
    purpose: str,
    caller: str,
) -> ResolvedHeaders:
    values: dict[str, str] = {}
    for name in placeholder_names(headers):
        if secret_store is None or not connection_id:
            raise InjectionError(f"no secret store or connection to resolve $.load.{name}")
        record = secret_store.active_secret(connection_id, purpose, org=org_id, name=name)
        if record is None:
            raise InjectionError(f"no active {purpose} secret is named exactly {name!r} on this connection")
        raw = secret_store.get_for_use(record.id, caller, org_id=org_id)
        text = raw.decode("ascii", errors="replace")
        if not text.strip():
            raise InjectionError(f"secret {name!r} is empty")
        # http.client quotes a value it rejects in its error, so reject it here first.
        if _BAD_VALUE_RE.search(text):
            raise InjectionError(f"secret {name!r} has characters that a header cannot carry")
        values[name] = text
    return ResolvedHeaders(headers, values)


def write_credential_state(repo, org_id: str, connection_id: str, names: Iterable[str]) -> str | None:
    """State of a connection's write credential, from a secrets repository; no value is read.

    "active", "revoked" or "missing". None when the action names no secret and none was ever stored.
    """
    rows = repo.list_for_connection(connection_id, org_id=org_id, purpose="write")
    active = {row.name for row in rows if row.status == "active"}
    if any(name not in active for name in names):
        if rows and not active and all(row.status == "revoked" for row in rows):
            return "revoked"
        return "missing"
    if active:
        return "active"
    return "revoked" if rows else None


def resolve_read_headers(
    secret_store: SecretStore | None, org_id: str, connection_id: str | None, headers: Mapping[str, str],
) -> ResolvedHeaders:
    """For the tool server's read path. It can load `read` secrets only."""
    return _resolve(secret_store, org_id, connection_id, headers, purpose="read", caller=READ_CALLER)


def resolve_mcp_auth_headers(
    secret_store: SecretStore | None, org_id: str, connection_id: str | None, headers: Mapping[str, str],
) -> ResolvedHeaders:
    """For the MCP client's auth hooks (tools/mcp_auth.py). It can load `mcp_auth` secrets only."""
    return _resolve(secret_store, org_id, connection_id, headers, purpose="mcp_auth", caller=MCP_CALLER)


def resolve_write_headers(
    secret_store: SecretStore | None, org_id: str, connection_id: str | None, headers: Mapping[str, str],
) -> ResolvedHeaders:
    """For tools/executor.py only, after its approval check."""
    return _resolve(secret_store, org_id, connection_id, headers, purpose="write", caller=WRITE_CALLER)
