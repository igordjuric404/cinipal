"""Raw telemetry retention manager (M14-01, REQ-ENG-153).

Queries to Loki/Prometheus are live; the only raw telemetry persisted on disk
lives in per-incident Claude Code session volumes (`cinipal-agent-state-<id>`,
mounted at `/state/claude/`). Once an investigation closes (resolved, archived,
judged ended, or hang timeout), this module sweeps `/state/claude/` after
`RAW_RETENTION_HOURS` (default 24, 0 = delete immediately at close) while
preserving the session id file and leaving `events.jsonl` (`cinipal_result`)
untouched.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from .agent import state_volume

DEFAULT_RAW_RETENTION_HOURS = 24.0
SWEEP_INTERVAL_SECONDS = 3600

RETENTION_DELETED_MESSAGE = (
    "The raw data for this investigation was deleted under the retention rule. "
    "Use the report; start a new investigation for new data."
)

CLOSED_EVENT_KINDS: frozenset[str] = frozenset(
    {
        "incident_resolved",
        "incident_closed",
        "incident_archived",
        "channel_archived",
        "judge_ended",
        "judge_hang_timeout",
        "resolved",
        "archived",
        "hang_timeout",
    }
)


def raw_retention_hours_from_env() -> float:
    raw = os.environ.get("RAW_RETENTION_HOURS", "").strip()
    if not raw:
        return DEFAULT_RAW_RETENTION_HOURS
    try:
        val = float(raw)
    except ValueError:
        return DEFAULT_RAW_RETENTION_HOURS
    return max(0.0, val)


def _parse_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            return float(text)
        except ValueError:
            pass
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return None
    return None


def build_sweep_command(incident_id: str) -> list[str]:
    """Build the short busybox container command that wipes `/state/claude/` except `session_id`."""
    return [
        "docker",
        "run",
        "--rm",
        "-v",
        f"{state_volume(incident_id)}:/state",
        "busybox",
        "sh",
        "-c",
        "find /state/claude -mindepth 1 ! -name 'session_id' -exec rm -rf {} + 2>/dev/null || true",
    ]


class RetentionManager:
    """Tracks closed investigations and sweeps expired raw telemetry volumes."""

    def __init__(
        self,
        events: Any = None,
        *,
        retention_hours: float | None = None,
        runner: Callable[[list[str]], Any] | None = None,
    ) -> None:
        self._events = events
        self._retention_hours = (
            raw_retention_hours_from_env()
            if retention_hours is None
            else max(0.0, float(retention_hours))
        )
        self._runner = runner or (
            lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        )
        self._closed: dict[str, float] = {}
        self._swept: set[str] = set()
        self._lock = threading.Lock()
        self._refresh_from_events()

    @property
    def retention_hours(self) -> float:
        return self._retention_hours

    def _iter_events(self) -> Iterable[dict[str, Any]]:
        if self._events is None:
            return ()
        if hasattr(self._events, "get"):
            return self._events.get()
        if hasattr(self._events, "read"):
            return self._events.read()
        if isinstance(self._events, Iterable):
            return self._events
        return ()

    def _refresh_from_events(self) -> None:
        for ev in self._iter_events():
            if not isinstance(ev, dict):
                continue
            cid = str(ev.get("incident_id") or ev.get("channel") or "").strip()
            kind = str(ev.get("type") or ev.get("kind") or "").strip()
            if not cid or not kind:
                continue
            if kind in CLOSED_EVENT_KINDS:
                ts = _parse_ts(ev.get("ts") or ev.get("at") or ev.get("closed_at"))
                if ts is not None:
                    prev = self._closed.get(cid)
                    if prev is None or ts < prev:
                        self._closed[cid] = ts
            elif kind == "raw_telemetry_swept":
                self._swept.add(cid)

    def mark_closed(self, incident_id: str, *, closed_at: float | None = None) -> None:
        ts = time.time() if closed_at is None else float(closed_at)
        with self._lock:
            prev = self._closed.get(incident_id)
            if prev is None or ts < prev:
                self._closed[incident_id] = ts

    def is_swept(self, incident_id: str) -> bool:
        with self._lock:
            if incident_id in self._swept:
                return True
            self._refresh_from_events()
            return incident_id in self._swept

    def sweep(self, *, now: float | None = None) -> list[str]:
        """Sweep all closed incidents past `retention_hours`; returns swept incident IDs."""
        ts_now = time.time() if now is None else float(now)
        window_s = self._retention_hours * 3600.0
        swept_now: list[str] = []

        with self._lock:
            self._refresh_from_events()
            candidates = [
                (cid, closed_at)
                for cid, closed_at in sorted(self._closed.items())
                if cid not in self._swept and (ts_now - closed_at) >= window_s
            ]

        for cid, closed_at in candidates:
            cmd = build_sweep_command(cid)
            res = self._runner(cmd)
            rc = getattr(res, "returncode", 0)
            if rc != 0:
                continue
            with self._lock:
                self._swept.add(cid)
            if self._events is not None and hasattr(self._events, "add"):
                try:
                    self._events.add(
                        cid,
                        "raw_telemetry_swept",
                        {
                            "volume": state_volume(cid),
                            "closed_at": closed_at,
                            "swept_at": ts_now,
                            "retention_hours": self._retention_hours,
                        },
                    )
                except Exception:
                    pass
            swept_now.append(cid)

        return swept_now

    def start_background(
        self,
        *,
        interval_s: float = SWEEP_INTERVAL_SECONDS,
        stop_event: threading.Event | None = None,
    ) -> threading.Thread:
        """Run one sweep at startup and then hourly in a daemon thread."""
        stop = stop_event or threading.Event()

        def _loop() -> None:
            while not stop.is_set():
                try:
                    self.sweep()
                except Exception as exc:
                    print(f"raw retention sweep failed: {exc}", flush=True)
                if stop.wait(interval_s):
                    break

        t = threading.Thread(target=_loop, name="raw-retention-sweep", daemon=True)
        t.start()
        return t


def run_cli_sweep() -> int:
    from .eventlog import EventLog

    events = EventLog()
    mgr = RetentionManager(events)
    swept = mgr.sweep()
    print(f"raw retention sweep complete: swept={len(swept)} retention_hours={mgr.retention_hours}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli_sweep())
