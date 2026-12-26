"""Tests for M14-01 raw telemetry retention (REQ-ENG-153)."""

from __future__ import annotations

import json
import pathlib
import shutil
from types import SimpleNamespace
from unittest.mock import MagicMock

from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.retention import (
    RETENTION_DELETED_MESSAGE,
    RetentionManager,
    raw_retention_hours_from_env,
)

REPO = pathlib.Path(__file__).resolve().parent.parent


def _fake_volume_runner(volumes_root: pathlib.Path):
    """Fake docker runner that executes the sweep against a local directory per volume."""
    commands: list[list[str]] = []

    def runner(cmd: list[str]):
        commands.append(cmd)
        # Extract `-v <vol>:/state`
        vol_name = ""
        for idx, token in enumerate(cmd):
            if token == "-v" and idx + 1 < len(cmd):
                vol_name = cmd[idx + 1].split(":", 1)[0]
                break
        claude_dir = volumes_root / vol_name / "claude"
        if claude_dir.exists():
            for child in list(claude_dir.iterdir()):
                if child.name == "session_id":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    return runner, commands


def _seed_volume(volumes_root: pathlib.Path, cid: str) -> pathlib.Path:
    claude_dir = volumes_root / f"cinipal-agent-state-{cid}" / "claude"
    (claude_dir / "projects" / "tool-results").mkdir(parents=True, exist_ok=True)
    (claude_dir / "session_id").write_text("sess-123\n", encoding="utf-8")
    (claude_dir / "projects" / "session.jsonl").write_text('{"raw":"loki_lines"}\n', encoding="utf-8")
    (claude_dir / "projects" / "tool-results" / "out.txt").write_text("raw telemetry\n", encoding="utf-8")
    return claude_dir


def test_open_incident_is_never_swept(tmp_path: pathlib.Path):
    events = EventLog(str(tmp_path / "events.jsonl"))
    events.add("C-OPEN", "investigate_done", {"cinipal_result": {"root_cause": "db pool"}})
    claude_dir = _seed_volume(tmp_path / "vols", "C-OPEN")
    runner, commands = _fake_volume_runner(tmp_path / "vols")

    mgr = RetentionManager(events, retention_hours=0, runner=runner)
    swept = mgr.sweep(now=10_000_000_000.0)

    assert swept == []
    assert commands == []
    assert (claude_dir / "projects" / "session.jsonl").exists()
    assert (claude_dir / "projects" / "tool-results" / "out.txt").exists()


def test_closed_incident_past_window_is_swept_and_events_jsonl_keeps_cinipal_result(
    tmp_path: pathlib.Path,
):
    events_path = tmp_path / "events.jsonl"
    events = EventLog(str(events_path))
    events.add("C-CLOSED", "investigate_done", {"cinipal_result": {"root_cause": "stale price cache"}})
    events.add("C-CLOSED", "incident_resolved", {"by": "U1"})

    claude_dir = _seed_volume(tmp_path / "vols", "C-CLOSED")
    runner, commands = _fake_volume_runner(tmp_path / "vols")

    closed_at = 1_700_000_000.0
    mgr = RetentionManager(events, retention_hours=24, runner=runner)
    mgr.mark_closed("C-CLOSED", closed_at=closed_at)

    # Before 24h window: not swept yet
    assert mgr.sweep(now=closed_at + 23 * 3600) == []
    assert (claude_dir / "projects" / "session.jsonl").exists()

    # Past 24h window: swept
    swept = mgr.sweep(now=closed_at + 24 * 3600 + 1)
    assert swept == ["C-CLOSED"]
    assert len(commands) == 1
    assert mgr.is_swept("C-CLOSED") is True

    # Everything under /state/claude/ deleted except session_id
    remaining = sorted(p.name for p in claude_dir.iterdir())
    assert remaining == ["session_id"]

    # cinipal_result is still intact in the event log after the sweep
    results = [ev for ev in events.get("C-CLOSED") if ev.get("type") == "investigate_done"]
    assert len(results) == 1
    assert results[0]["data"]["cinipal_result"]["root_cause"] == "stale price cache"


def test_raw_retention_hours_env_and_zero_deletes_at_close(tmp_path: pathlib.Path, monkeypatch):
    monkeypatch.setenv("RAW_RETENTION_HOURS", "6")
    assert raw_retention_hours_from_env() == 6.0

    monkeypatch.setenv("RAW_RETENTION_HOURS", "0")
    assert raw_retention_hours_from_env() == 0.0

    events = EventLog(str(tmp_path / "events.jsonl"))
    claude_dir = _seed_volume(tmp_path / "vols", "C-ZERO")
    runner, _commands = _fake_volume_runner(tmp_path / "vols")

    closed_at = 1_700_000_500.0
    mgr = RetentionManager(events, retention_hours=raw_retention_hours_from_env(), runner=runner)
    mgr.mark_closed("C-ZERO", closed_at=closed_at)

    # Window 0 means delete immediately at close (now == closed_at)
    assert mgr.sweep(now=closed_at) == ["C-ZERO"]
    assert sorted(p.name for p in claude_dir.iterdir()) == ["session_id"]


def test_ask_on_swept_incident_posts_retention_message_without_calling_agent(tmp_path: pathlib.Path):
    events = EventLog(str(tmp_path / "events.jsonl"))
    events.add("C-SWEPT", "raw_telemetry_swept", {"volume": "cinipal-agent-state-C-SWEPT"})

    client = MagicMock()
    flow = Flow(client, "U_BOT", "B_BOT", events)
    flow.sessions["C-SWEPT"] = "sess-old"

    agent_called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal agent_called
        agent_called = True
        raise AssertionError("agent must not be called for a swept incident")

    flow.run_agent = fail_if_called  # type: ignore[method-assign]
    posted: list[tuple[str, str, dict]] = []
    flow.update_quiet = lambda cid, ts, payload: posted.append((cid, ts, payload))  # type: ignore[method-assign]

    flow.answer_question("C-SWEPT", "100.1", "100.2", "why did latency spike?", "U_HUMAN", 0.0)

    assert agent_called is False
    assert len(posted) == 1
    assert posted[0][0] == "C-SWEPT"
    assert posted[0][1] == "100.2"
    assert RETENTION_DELETED_MESSAGE in json.dumps(posted[0][2])


def test_connector_never_writes_loki_or_prometheus_query_range_to_data():
    """Static check (M14-01): connector/app/ never writes Loki or Prometheus query_range bodies to /data."""
    connector_app = REPO / "connector" / "app"
    offenders: list[str] = []
    for py_file in sorted(connector_app.rglob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        if "query_range" in src and "/data" in src:
            offenders.append(str(py_file.relative_to(REPO)))
    assert offenders == [], f"connector/app must not write query_range output to /data: {offenders}"
