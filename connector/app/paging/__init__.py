"""Paging adapters, routing, setup and the daily digest (M08-08)."""

from .adapter import (
    ConnectionTestResult,
    OnCallPerson,
    PageState,
    PagingAdapter,
    WriteResult,
)
from .digest import digest_is_due, digest_window, send_digest
from .guard import PagingWriteRefused, guarded_write, paging_write_refusal
from .incidentio import IncidentIoAdapter
from .opsgenie import OpsgenieAdapter
from .pagerduty import PagerDutyAdapter
from .plugin import PagingPlugin
from .routing import apply_decision, on_paging_timeout, route_incoming_page
from .setup import SetupError, run_setup

__all__ = [
    "ConnectionTestResult",
    "IncidentIoAdapter",
    "OnCallPerson",
    "OpsgenieAdapter",
    "PageState",
    "PagerDutyAdapter",
    "PagingAdapter",
    "PagingPlugin",
    "PagingWriteRefused",
    "SetupError",
    "WriteResult",
    "apply_decision",
    "digest_is_due",
    "digest_window",
    "guarded_write",
    "on_paging_timeout",
    "paging_write_refusal",
    "route_incoming_page",
    "run_setup",
    "send_digest",
]
