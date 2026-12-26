#!/usr/bin/env python3
"""Zero-cost local watchdog for Cinipal's local_orchestrator.py.

Intended to be invoked every 3 minutes by macOS launchd:
1. Checks `.local-orchestrator/epic-filter.json` — if paused (`__pause__`), does nothing.
2. Checks if `local_orchestrator.py run` is alive; if dead and ready tickets remain, restarts it with the normal model profile.
3. Detects any NEW `needs-attention` tickets in `state.json` and sends a macOS notification (once per ticket).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = REPO_ROOT / ".local-orchestrator"
STATE_FILE = STATE_DIR / "state.json"
FILTER_FILE = STATE_DIR / "epic-filter.json"
NOTIFIED_FILE = STATE_DIR / "watchdog-notified.json"
LOG_FILE = STATE_DIR / "watchdog.log"
RUN_LOG = STATE_DIR / "run.log"


def _log(msg: str) -> None:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(f"[{ts}] {msg}\n")


def _notify_macos(title: str, subtitle: str, body: str) -> None:
    safe_title = title.replace('"', "'")
    safe_sub = subtitle.replace('"', "'")
    safe_body = body.replace('"', "'")[:180]
    script = f'display notification "{safe_body}" with title "{safe_title}" subtitle "{safe_sub}"'
    subprocess.run(["osascript", "-e", script], check=False, capture_output=True)


def _is_paused() -> bool:
    if not FILTER_FILE.exists():
        return False
    try:
        data = json.loads(FILTER_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    only = data.get("only_epics") or []
    return "__pause__" in only


def _orchestrator_running() -> bool:
    res = subprocess.run(
        ["pgrep", "-f", "scripts/local_orchestrator.py run"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def _pid_alive(pid) -> bool:
    try:
        pid = int(pid or 0)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _has_live_detached_workers() -> bool:
    """True when a ticket worker is still alive outside any orchestrator supervisor."""
    if not STATE_FILE.exists():
        return False
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return any(
        rec.get("status") in ("running", "retrying-transient") and _pid_alive(rec.get("pid"))
        for rec in state.get("tickets", {}).values()
    )


def _scope_args() -> list[str]:
    """CLI scope flags mirroring epic-filter.json for the dry-run scheduler probe."""
    if not FILTER_FILE.exists():
        return []
    try:
        data = json.loads(FILTER_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    args: list[str] = []
    for epic in data.get("exclude_epics") or []:
        args += ["--exclude-epic", str(epic)]
    for epic in data.get("only_epics") or []:
        args += ["--only-epic", str(epic)]
    return args


def _has_schedulable_tickets() -> bool:
    res = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "local_orchestrator.py"),
            "run",
            "--dry-run",
            *_scope_args(),
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    return "WOULD RUN " in res.stdout


def _check_new_blockers() -> None:
    if not STATE_FILE.exists():
        return
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return

    notified: dict[str, str] = {}
    if NOTIFIED_FILE.exists():
        try:
            notified = json.loads(NOTIFIED_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            notified = {}

    changed = False
    for tid, rec in sorted(state.get("tickets", {}).items()):
        if rec.get("status") != "needs-attention":
            continue
        stamp = str(rec.get("updated_at", ""))
        if notified.get(tid) == stamp:
            continue
        err = (rec.get("last_error") or "exhausted local attempts").strip().splitlines()[0]
        _log(f"ALERT needs-attention {tid}: {err[:200]}")
        _notify_macos("Cinipal Orchestrator", f"Ticket {tid} needs attention", err)
        notified[tid] = stamp
        changed = True

    if changed:
        NOTIFIED_FILE.write_text(json.dumps(notified, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    _check_new_blockers()

    if _is_paused():
        return 0

    if _orchestrator_running():
        return 0

    if _has_live_detached_workers():
        _log("Orchestrator not running, but live detached workers exist; not restarting (avoids duplicate tickets).")
        return 0

    if not _has_schedulable_tickets():
        _log("Orchestrator not running and no schedulable tickets remain; idle.")
        return 0

    _log("Orchestrator not running with ready tickets available — auto-restarting.")
    cmd = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "local_orchestrator.py"),
        "run",
        "--workers",
        "3",
        "--push-cadence",
        "ticket",
        "--allow-shared-core",
        "--allow-checkpoint",
        "external-writes,live-paging,m01-durable-recovery",
    ]
    cmd += _scope_args()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CURSOR_") and not k.startswith("MCP_")}
    env.pop("CURSOR_AGENT", None)
    with RUN_LOG.open("a", encoding="utf-8") as log_fh:
        subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env=env,
        )
    _notify_macos("Cinipal Orchestrator", "Auto-restarted", "Detected stopped orchestrator with ready tickets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
