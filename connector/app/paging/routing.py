"""Hold a page for Cinipal first; the paging-tool timeout stays the fallback (WF-007, ENG-012)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..store import paging as store_paging
from ..store.db import now_utc
from .adapter import PagingAdapter, is_human_handled


@dataclass(frozen=True)
class RouteResult:
    action: str
    paged_person: bool
    timeout_fallback: bool
    reason: str = ""
    page_id: str = ""


def route_incoming_page(
    adapter: PagingAdapter,
    page_id: str,
    *,
    store,
    org_id: str,
    filter_level: str = "investigate",
    timeout: timedelta | None = None,
    now: datetime | None = None,
) -> RouteResult:
    """Route one page. Investigate still pages the person; Handle pages holds for Cinipal."""
    clock = now or now_utc()
    connection = store_paging.get_connection(store, org_id)
    state = adapter.page_state(page_id)
    if is_human_handled(state):
        return RouteResult("leave", True, False, "human_handled", page_id)
    live = bool(connection and connection.get("live_enabled"))
    if filter_level != "handle_pages" or not live:
        # Trust-building Investigate, or live routing still off: existing rotation is unchanged.
        return RouteResult("pass_through", True, True, "rotation_unchanged", page_id)
    timeout_at = clock + (timeout or timedelta(minutes=30))
    store_paging.hold_page(
        store, org_id, page_id, connection_id=connection["id"], timeout_at=timeout_at, held_at=clock,
    )
    return RouteResult("hold", False, True, "held_for_cinipal", page_id)


def on_paging_timeout(
    adapter: PagingAdapter,
    page_id: str,
    *,
    store,
    org_id: str,
    now: datetime | None = None,
) -> RouteResult:
    """The paging tool timeout fired. Cinipal does not write; the person is paged by the tool."""
    clock = now or now_utc()
    hold = store_paging.get_hold(store, org_id, page_id)
    state = adapter.page_state(page_id)
    if hold and hold.get("decision") is None:
        store_paging.record_hold_decision(store, org_id, page_id, "timeout", at=clock)
    if is_human_handled(state):
        return RouteResult("leave", True, True, "human_handled", page_id)
    return RouteResult("timeout", True, True, "paging_tool_timeout", page_id)


def apply_decision(
    adapter: PagingAdapter,
    page_id: str,
    decision: str,
    reason: str,
    *,
    store,
    org_id: str,
    write_fn,
    now: datetime | None = None,
) -> RouteResult:
    """Apply a Cinipal close or escalate after a state check. Timeout remains if no decision."""
    clock = now or now_utc()
    if decision not in {"close", "escalate"}:
        raise ValueError(f"unsupported decision: {decision!r}")
    result = write_fn(adapter, page_id, "resolve" if decision == "close" else "escalate", reason,
                      store=store, org_id=org_id)
    store_paging.record_hold_decision(store, org_id, page_id, decision, at=clock)
    if result.reason == "human_handled":
        return RouteResult("leave", True, False, "human_handled", page_id)
    paged = decision == "escalate" and result.changed
    return RouteResult(decision, paged, True, result.reason, page_id)
