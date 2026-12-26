"""Write gates for paging adapters: read-only, write access, policy, live flag, human-handled pages."""

from __future__ import annotations

from ..policy import write_refusal
from ..store import paging as store_paging
from ..store import write_access
from .adapter import PagingAdapter, WriteResult, is_human_handled

WRITE_ACTIONS = {
    "escalate": "pagerduty_escalate",
    "resolve": "pagerduty_resolve",
    "page": "page",
}


class PagingWriteRefused(PermissionError):
    """A paging write was refused by capability, policy, or write access."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def paging_write_refusal(store, org_id: str, action: str, connection: dict | None) -> str | None:
    """Return a refusal reason, or None when the write may proceed to the adapter."""
    if connection is None:
        return "no_paging_connection"
    if not connection.get("live_enabled"):
        return "live_writes_disabled"
    if connection.get("write_enabled") is not True:
        return "connection_write_disabled"
    mapped = WRITE_ACTIONS.get(action, action)
    settings = write_access.get_settings(store, org_id, mapped)
    if settings.blocked:
        return "action_guardrail_blocked"
    if not settings.write_access:
        return "org_write_disabled"
    if not settings.allowed:
        # Fall back to the generic page action used by M12-07 escalation.
        page_settings = write_access.get_settings(store, org_id, "page")
        if page_settings.blocked:
            return "action_guardrail_blocked"
        if not page_settings.allowed:
            return "action_not_allowlisted"
    refusal = write_refusal(store, org_id, mapped if settings.allowed else "page")
    if refusal in {"org_write_disabled", "action_guardrail_blocked", "action_not_allowlisted"}:
        return refusal
    return None


def guarded_write(
    adapter: PagingAdapter,
    page_id: str,
    action: str,
    reason: str,
    *,
    store,
    org_id: str,
) -> WriteResult:
    """Read page state, refuse human-handled pages, then write only when policy allows."""
    connection = store_paging.get_connection(store, org_id)
    if adapter.capabilities == "read-only":
        raise PagingWriteRefused("read_only")
    refusal = paging_write_refusal(store, org_id, action, connection)
    if refusal:
        raise PagingWriteRefused(refusal)
    current = adapter.page_state(page_id)
    if is_human_handled(current):
        return WriteResult(True, False, "human_handled", current)
    if action == "escalate":
        return adapter.escalate(page_id, reason)
    if action == "resolve":
        return adapter.resolve(page_id, reason)
    raise ValueError(f"unsupported paging write: {action!r}")
