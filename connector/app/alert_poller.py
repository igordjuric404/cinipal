"""Connector-side scheduling and execution for pulled alert connections (M05-05)."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping

from control.ingest.cloudwatch import AWS_CONNECTOR_PLUGINS, DescribeAlarmsReader
from control.ingest.poller import POLL_CONNECTION_KINDS, PollOutcome, poll_connection
from control.ingest.store import AlertStore

from .store import tasks as store_tasks


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ToolServerPullReader:
    """Adapter from the poller reader protocol to ToolServer.read_for_job()."""

    def __init__(self, tool_server: Any, org_id: str, connection_id: str, *, declarations: list[Any] | None = None) -> None:
        self.tool_server = tool_server
        self.org_id = org_id
        self.connection_id = connection_id
        self._declarations = list(declarations or [])

    def tools(self) -> list[Any]:
        return list(self._declarations)

    def read(self, tool: str, arguments: Mapping[str, Any]) -> Any:
        output = self.tool_server.read_for_job(self.org_id, self.connection_id, tool, arguments)
        text = getattr(output, "text", "")
        try:
            return json.loads(text or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError(f"read tool {tool!r} did not return a JSON object") from exc


class AlertPollService:
    """Resolve the right read connector for one alert connection and run one poll."""

    def __init__(
        self,
        alert_store: AlertStore,
        org_id: str,
        *,
        connection_store: Any = None,
        investigation_store: Any = None,
        tool_server: Any = None,
        reader_factory: Callable[[Any], Any] | None = None,
        on_alert: Callable[[Any], None] | None = None,
    ) -> None:
        self.alert_store = alert_store
        self.org_id = org_id
        self.connection_store = connection_store
        self.investigation_store = investigation_store
        self.tool_server = tool_server
        self.reader_factory = reader_factory
        self.on_alert = on_alert

    def _aws_connection(self, connection_id: str | None = None) -> Any | None:
        if self.connection_store is None:
            return None
        for row in self.connection_store.list_connections(self.org_id):
            if (str(getattr(row, "plugin", "")).lower() in AWS_CONNECTOR_PLUGINS
                    and getattr(row, "status", "") == "healthy" and not getattr(row, "disabled_at", None)
                    and (connection_id is None or row.id == connection_id)):
                return row
        return None

    def _reader_for(self, connection: Any) -> Any:
        if self.reader_factory is not None:
            return self.reader_factory(connection)
        if connection.kind == "cloudwatch":
            aws = self._aws_connection((connection.poll_config or {}).get("connection_id"))
            if aws is None:
                return None  # poll_connection reports the clear disabled message before touching the reader.
            return DescribeAlarmsReader(dict(aws.config or {}))

        cfg = dict(connection.poll_config or {})
        source_connection_id = str(cfg.get("connection_id") or cfg.get("source_connection_id") or "").strip()
        if not source_connection_id:
            raise ValueError("poll_config.connection_id is required for a poller alert connection")
        if self.tool_server is None:
            raise ValueError("no tool server is configured for pulled alert reads")
        row = self.connection_store.get_connection(source_connection_id, org_id=self.org_id) if self.connection_store else None
        declarations = []
        if row is not None:
            plugins = getattr(self.tool_server, "_plugins", {})
            plugin = plugins.get(row.plugin) if isinstance(plugins, Mapping) else None
            declarations = plugin.tools() if plugin is not None else []
        return ToolServerPullReader(
            self.tool_server,
            self.org_id,
            source_connection_id,
            declarations=declarations,
        )

    def execute_connection(self, connection_id: str) -> PollOutcome:
        connection = self.alert_store.get_connection(self.org_id, connection_id)
        if connection is None:
            return PollOutcome(connection_id=connection_id, status="missing", message="alert connection not found")
        try:
            reader = None if connection.disabled_at is not None else self._reader_for(connection)
            return poll_connection(
                self.alert_store,
                self.org_id,
                connection,
                reader,
                connection_store=self.connection_store,
                investigation_store=self.investigation_store,
                on_alert=self.on_alert,
            )
        except Exception as exc:
            # A remote API failure must not end the recurring durable job. Process death is
            # still retried by DBOS; ordinary connector errors are health and next-interval work.
            message = str(exc) or exc.__class__.__name__
            self.alert_store.record_health(self.org_id, connection.id, status="unhealthy", errors=[message])
            return PollOutcome(
                connection_id=connection.id,
                status="error",
                poll_every_s=connection.poll_every_s,
                message=message,
            )

    def execute_task(self, task: Mapping[str, Any]) -> dict[str, Any]:
        connection_id = str((task.get("payload") or {}).get("connection_id") or "")
        if not connection_id:
            raise ValueError("alert_poll task payload has no connection_id")
        return self.execute_connection(connection_id).as_dict()


class AlertPollSupervisor:
    """Keep one durable alert_poll task for every enabled pull connection."""

    def __init__(
        self,
        store: Any,
        org_id: str,
        alert_store: AlertStore,
        task_manager: Any,
        *,
        scan_interval_s: float = 15.0,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.store = store
        self.org_id = org_id
        self.alert_store = alert_store
        self.task_manager = task_manager
        self.scan_interval_s = scan_interval_s
        self.clock = clock
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def sync_once(self) -> list[dict[str, Any]]:
        now = self.clock()
        synced: list[dict[str, Any]] = []
        for conn in self.alert_store.list_connections(self.org_id):
            if conn.kind not in POLL_CONNECTION_KINDS or conn.disabled_at is not None or not conn.poll_every_s:
                continue
            task_id = store_tasks.alert_poll_task_id(self.org_id, conn.id)
            existing = store_tasks.get_task(self.store, self.org_id, task_id)
            wake_at = now
            if existing is not None and existing.get("state") in store_tasks.OPEN_STATES and existing.get("wake_at"):
                wake_at = existing["wake_at"]
            row = store_tasks.upsert_alert_poll_task(
                self.store,
                self.org_id,
                conn.id,
                wake_at=wake_at,
                payload={"poll_every_s": int(conn.poll_every_s)},
            )
            synced.append(row)
            if existing is None or existing.get("state") in store_tasks.TERMINAL_STATES:
                self.task_manager.park_id(task_id)
            elif row.get("wake_at") is not None and row["wake_at"] <= now and not row.get("workflow_id"):
                self.task_manager.run_local(row["id"])
        return synced

    def _loop(self) -> None:
        while not self._stop.wait(self.scan_interval_s):
            try:
                self.sync_once()
            except Exception as exc:  # scheduling must not kill the connector thread
                print(f"alert poll sync failed: {exc}", flush=True)

    def start(self) -> None:
        self.sync_once()
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, name="alert-poll-supervisor", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)


def next_wake(clock: Callable[[], datetime], outcome: Mapping[str, Any], default_s: int = 300) -> datetime:
    seconds = outcome.get("poll_every_s") or default_s
    try:
        seconds = max(1, int(seconds))
    except (TypeError, ValueError):
        seconds = default_s
    return clock() + timedelta(seconds=seconds)
