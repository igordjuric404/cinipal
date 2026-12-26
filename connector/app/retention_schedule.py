"""Runs control/jobs/retention.py on the M01 DBOS job queue (M04-09)."""

from datetime import datetime
from typing import Any

from dbos import DBOS

from control.jobs import retention

from . import agent, audit_retention, workflow

SCHEDULE_NAME = "cinipal-retention"
CRON = "*/15 * * * *"
_TARGET: tuple | None = None


def _forget_workflow(workflow_id: str) -> None:
    """DBOS keeps each step's output: a copy of the raw turn result."""
    DBOS.delete_workflow(workflow_id, delete_children=True)


@DBOS.workflow()
def retention_workflow(scheduled_at: datetime, context: Any) -> None:
    store, org_id, maintenance_store = _TARGET
    counts = retention.run_retention(
        store, org_id, remove_volume=agent.remove_expired_volume, forget_workflow=_forget_workflow
    )
    purged = audit_retention.run_retention_job(store, maintenance_store=maintenance_store)
    print(f"retention run: {counts} audit_purged={purged.deleted_rows}", flush=True)


def configure(store, org_id: str) -> None:
    global _TARGET
    _TARGET = (store, org_id, audit_retention.configured_maintenance_store())


def start() -> None:
    """Register the schedule after DBOS launches."""
    DBOS.apply_schedules([{
        "schedule_name": SCHEDULE_NAME,
        "workflow_fn": retention_workflow,
        "schedule": CRON,
        "context": None,
        "queue_name": workflow.TASK_QUEUE_NAME,
    }])
