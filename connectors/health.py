"""Scheduled connector health checks and badge derivation."""

import logging
import os
import urllib.request
from datetime import datetime, timedelta
from threading import Event
from typing import Callable

from .service import ConnectionService
from .store import ConnectionHealthRecord

log = logging.getLogger(__name__)


def health_period_s() -> int:
    period = int(os.environ.get("CONNECTION_HEALTH_S", "300"))
    if period < 1:
        raise ValueError("CONNECTION_HEALTH_S must be positive")
    return period


def health_badge(health: ConnectionHealthRecord | None, now: datetime, period_s: int) -> str:
    if health is None:
        return "grey"
    if now - health.checked_at > timedelta(seconds=2 * period_s):
        return "amber"
    return "green" if health.ok else "red"


def check_connections(service: ConnectionService) -> None:
    for row in service.connections.connections_for_health():
        if row.plugin not in service.plugins:
            continue
        try:
            service.check_health(row.org_id, row.id)
        except Exception as exc:
            log.warning("Could not record connection health for %s: %s", row.id, type(exc).__name__)


def run_health_checks(check: Callable[[], None], stop: Event, period_s: int) -> None:
    while not stop.is_set():
        try:
            check()
        except Exception as exc:
            log.warning("Could not list connections for health checks: %s", type(exc).__name__)
        stop.wait(period_s)


def request_health_checks(control_url: str, service_key: str) -> None:
    request = urllib.request.Request(
        f"{control_url.rstrip('/')}/api/v1/internal/connections/health", method="POST",
        headers={"Authorization": f"Bearer {service_key}"},
    )
    with urllib.request.urlopen(request, timeout=60):
        pass
