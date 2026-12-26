"""Cron-style digest job on the M01 DBOS scheduler. No-ops when no paging connection exists."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from dbos import DBOS

from .. import workflow
from ..store import paging as store_paging
from .digest import send_digest
from .pagerduty import DEFAULT_BASE_URL, PagerDutyAdapter

SCHEDULE_NAME = "cinipal-paging-digest"
CRON = "* * * * *"
_TARGET: tuple | None = None


def adapter_for_connection(connection: dict[str, Any], token: str, *, http=None) -> PagerDutyAdapter:
    return PagerDutyAdapter(
        token,
        http=http,
        base_url=connection.get("base_url") or DEFAULT_BASE_URL,
        service_id=connection.get("service_id"),
        write_enabled=bool(connection.get("write_enabled")),
    )


@DBOS.workflow()
def digest_workflow(scheduled_at: datetime, context: Any) -> None:
    store, org_id, post_fn, token_loader = _TARGET
    connection = store_paging.get_connection(store, org_id)
    if connection is None or connection.get("status") != "healthy":
        return
    token = token_loader(connection) if token_loader is not None else ""
    if not token:
        return
    adapter = adapter_for_connection(connection, token)
    send_digest(store, org_id, adapter, post_fn, now=scheduled_at)


def start(store, org_id: str, post_fn: Callable, token_loader: Callable | None = None) -> None:
    """Call after `workflow.init_dbos`. Existing `inc-` flow is unchanged when no connection exists."""
    global _TARGET
    _TARGET = (store, org_id, post_fn, token_loader)
    DBOS.apply_schedules([{
        "schedule_name": SCHEDULE_NAME,
        "workflow_fn": digest_workflow,
        "schedule": CRON,
        "context": None,
        "queue_name": workflow.TASK_QUEUE_NAME,
    }])
