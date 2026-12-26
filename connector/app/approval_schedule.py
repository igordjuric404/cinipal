"""Expire unanswered approvals on the M01 DBOS job queue."""

from datetime import datetime
from typing import Any

from dbos import DBOS

from . import workflow

_FLOW = None


def configure(flow) -> None:
    global _FLOW
    _FLOW = flow


@DBOS.workflow()
def expiry_workflow(scheduled_at: datetime, context: Any) -> None:
    _FLOW.expire_approvals()


def start() -> None:
    DBOS.apply_schedules([{
        "schedule_name": "cinipal-approval-expiry",
        "workflow_fn": expiry_workflow,
        "schedule": "* * * * *",
        "context": None,
        "queue_name": workflow.TASK_QUEUE_NAME,
    }])
