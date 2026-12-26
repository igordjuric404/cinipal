"""Crash-safe local state store (.local-orchestrator/state.json) with atomic persistence."""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

STATE_VERSION = 1


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def iso_week_key(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    iso = now.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _default_state(weekly_cap: float) -> dict[str, Any]:
    return {
        "version": STATE_VERSION,
        "updated_at": utc_now_iso(),
        "tickets": {},
        "review": {
            "pending": [],
            "history": [],
        },
        "cloud_acu": {
            "week_key": iso_week_key(),
            "cap_acus": float(weekly_cap),
            "used_acus": 0.0,
            "escalations": [],
        },
        "pushed_epics": [],
        "runs": [],
    }


class StateStore:
    """Thread-safe, crash-safe JSON state store using temp-file + fsync + os.replace."""

    def __init__(self, path: Path, weekly_cloud_acu_cap: float = 100.0) -> None:
        self.path = Path(path)
        self.weekly_cloud_acu_cap = float(weekly_cloud_acu_cap)
        self._lock = threading.RLock()
        self.data: dict[str, Any] = _default_state(self.weekly_cloud_acu_cap)
        self.load()

    def load(self) -> None:
        with self._lock:
            if not self.path.exists():
                self.data = _default_state(self.weekly_cloud_acu_cap)
                return
            raw = self.path.read_text(encoding="utf-8")
            loaded = json.loads(raw)
            base = _default_state(self.weekly_cloud_acu_cap)
            base.update(loaded)
            rev = base.setdefault("review", {})
            rev.setdefault("pending", [])
            rev.setdefault("history", [])
            acu = base.setdefault("cloud_acu", {})
            acu["cap_acus"] = float(self.weekly_cloud_acu_cap)
            self.data = base
            self._roll_week_if_needed()

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.data["updated_at"] = utc_now_iso()
            payload = json.dumps(self.data, indent=2, sort_keys=True) + "\n"
            fd, tmp_name = tempfile.mkstemp(prefix=".state-", suffix=".tmp", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp_name, self.path)
            except BaseException:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise

    def _roll_week_if_needed(self) -> None:
        current = iso_week_key()
        acu = self.data["cloud_acu"]
        if acu.get("week_key") != current:
            acu["week_key"] = current
            acu["used_acus"] = 0.0
            acu["escalations"] = []

    def reconcile_on_startup(self, max_attempts: int) -> list[str]:
        """Recover from an unclean shutdown by marking dead running workers as interrupted."""
        recovered: list[str] = []
        with self._lock:
            for tid, rec in self.data["tickets"].items():
                if rec.get("status") != "running":
                    continue
                if _pid_alive(rec.get("pid")):
                    continue
                attempts = int(rec.get("attempts", 0))
                rec["pid"] = None
                rec["updated_at"] = utc_now_iso()
                rec["last_error"] = "Previous orchestrator or worker process exited unexpectedly (crash recovery)."
                if attempts >= max_attempts:
                    rec["status"] = "needs-attention"
                else:
                    rec["status"] = "interrupted"
                recovered.append(tid)
            if recovered:
                self.save()
        return recovered

    def get_ticket(self, ticket_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self.data["tickets"].get(ticket_id, {}))

    def start_attempt(
        self,
        ticket_id: str,
        *,
        model: str,
        ticket_class: str,
        worktree_path: Path,
        branch: str,
        pid: int | None = None,
    ) -> int:
        with self._lock:
            rec = self.data["tickets"].setdefault(
                ticket_id,
                {
                    "status": "running",
                    "attempts": 0,
                    "history": [],
                },
            )
            rec["attempts"] = int(rec.get("attempts", 0)) + 1
            rec["status"] = "running"
            rec["model"] = model
            rec["ticket_class"] = ticket_class
            rec["worktree_path"] = str(worktree_path)
            rec["branch"] = branch
            rec["pid"] = pid
            rec["started_at"] = utc_now_iso()
            rec["updated_at"] = utc_now_iso()
            self.save()
            return rec["attempts"]

    def set_worker_pid(self, ticket_id: str, pid: int | None) -> None:
        with self._lock:
            if ticket_id in self.data["tickets"]:
                self.data["tickets"][ticket_id]["pid"] = pid
                self.data["tickets"][ticket_id]["updated_at"] = utc_now_iso()
                self.save()

    def update_worker_heartbeat(
        self,
        ticket_id: str,
        *,
        phase: str = "working",
        last_line: str = "",
        idle_s: int = 0,
        log_path: Path | None = None,
    ) -> None:
        """Update live telemetry for a running worker (saved atomically)."""
        with self._lock:
            if ticket_id not in self.data["tickets"]:
                return
            rec = self.data["tickets"][ticket_id]
            rec["phase"] = phase
            rec["idle_s"] = int(idle_s)
            if last_line:
                rec["last_log_line"] = last_line[:240]
            if log_path is not None:
                rec["log_path"] = str(log_path)
            rec["last_heartbeat_at"] = utc_now_iso()
            self.save()

    def rollback_transient_attempt(self, ticket_id: str, *, error: str) -> None:
        """Undo attempt counter increment after a transient network/API error so retries don't burn attempts."""
        with self._lock:
            rec = self.data["tickets"].get(ticket_id)
            if not rec:
                return
            rec["attempts"] = max(0, int(rec.get("attempts", 1)) - 1)
            rec["status"] = "retrying-transient"
            rec["phase"] = "retrying"
            rec["pid"] = None
            rec["last_error"] = error[:1000]
            rec["transient_retries"] = int(rec.get("transient_retries", 0)) + 1
            rec["updated_at"] = utc_now_iso()
            self.save()

    def record_event(self, kind: str, ticket_id: str, message: str) -> None:
        """Append a structured timeline event to .local-orchestrator/events.jsonl."""
        events_path = self.path.parent / "events.jsonl"
        entry = {
            "at": utc_now_iso(),
            "kind": kind,
            "ticket_id": ticket_id,
            "message": message[:500],
        }
        with self._lock:
            try:
                events_path.parent.mkdir(parents=True, exist_ok=True)
                with events_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, sort_keys=True) + "\n")
            except OSError:
                pass

    def read_recent_events(self, limit: int = 12) -> list[dict[str, Any]]:
        """Read the most recent timeline events from events.jsonl."""
        events_path = self.path.parent / "events.jsonl"
        if not events_path.exists():
            return []
        try:
            lines = events_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        out: list[dict[str, Any]] = []
        for raw in lines[-limit:]:
            try:
                out.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        return out

    def write_live_status(
        self,
        *,
        run_id: str,
        active_ticket_ids: list[str],
        skipped: dict[str, str],
        completed: list[str],
        failed_needs_attention: list[str],
        max_workers: int,
    ) -> None:
        """Write an atomic live-status.json snapshot for `status` and `watch`."""
        live_path = self.path.parent / "live-status.json"
        with self._lock:
            workers: list[dict[str, Any]] = []
            for tid in active_ticket_ids:
                rec = self.data["tickets"].get(tid, {})
                workers.append({
                    "ticket_id": tid,
                    "model": rec.get("model", ""),
                    "attempt": rec.get("attempts", 0),
                    "phase": rec.get("phase", "working"),
                    "pid": rec.get("pid"),
                    "pid_alive": _pid_alive(rec.get("pid")),
                    "started_at": rec.get("started_at", ""),
                    "idle_s": rec.get("idle_s", 0),
                    "last_log_line": rec.get("last_log_line", ""),
                    "log_path": rec.get("log_path", ""),
                })
            snapshot = {
                "run_id": run_id,
                "updated_at": utc_now_iso(),
                "orchestrator_pid": os.getpid(),
                "max_workers": max_workers,
                "active_workers": workers,
                "skipped": dict(sorted(skipped.items())),
                "completed_count": len(completed),
                "completed": list(completed[-10:]),
                "needs_attention_count": len(failed_needs_attention),
                "needs_attention": list(failed_needs_attention[-10:]),
            }
            self._write_board_md(snapshot, workers)
            try:
                live_path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp_name = tempfile.mkstemp(prefix=".live-", suffix=".tmp", dir=str(live_path.parent))
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
                    fh.flush()
                os.replace(tmp_name, live_path)
            except OSError:
                pass

    def _write_board_md(self, snapshot: dict[str, Any], workers: list[dict[str, Any]]) -> None:
        """Human-readable board next to live-status.json for the supervising agent."""
        lines = [
            f"# Orchestrator board",
            "",
            f"- Updated: `{snapshot.get('updated_at', '')}`",
            f"- Run: `{snapshot.get('run_id', '')}` pid `{snapshot.get('orchestrator_pid', '')}`",
            f"- Slots: {len(workers)}/{snapshot.get('max_workers', 3)}",
            f"- Completed this run: {snapshot.get('completed_count', 0)} ({', '.join(snapshot.get('completed') or []) or 'none'})",
            f"- Needs attention this run: {snapshot.get('needs_attention_count', 0)} ({', '.join(snapshot.get('needs_attention') or []) or 'none'})",
            "",
            "## Active workers",
            "",
        ]
        if workers:
            for w in workers:
                lines.append(
                    f"- **{w.get('ticket_id')}** {w.get('model')} attempt {w.get('attempt')} "
                    f"phase={w.get('phase')} idle={w.get('idle_s')}s pid={w.get('pid')} "
                    f"{'alive' if w.get('pid_alive') else 'DEAD'} — {w.get('last_log_line') or ''}"
                )
        else:
            lines.append("- (none)")
        skipped = snapshot.get("skipped") or {}
        lines += ["", "## Held ready tickets", ""]
        if skipped:
            for tid, reason in sorted(skipped.items()):
                lines.append(f"- `{tid}`: {reason}")
        else:
            lines.append("- (none)")
        blocked = [
            (tid, rec)
            for tid, rec in sorted(self.data.get("tickets", {}).items())
            if rec.get("status") == "needs-attention"
        ]
        lines += ["", "## Needs attention (state.json)", ""]
        if blocked:
            for tid, rec in blocked:
                err = str(rec.get("last_error") or "").splitlines()[:1]
                lines.append(f"- `{tid}` attempts={rec.get('attempts')} {err[0][:160] if err else ''}")
        else:
            lines.append("- (none)")
        board_path = self.path.parent / "BOARD.md"
        try:
            board_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass

    def mark_landed_tickets(self, ticket_ids: list[str], *, commit_sha: str = "") -> list[str]:
        """Mark tickets already on main as completed so they leave the retry/block queues."""
        flipped: list[str] = []
        with self._lock:
            for tid in ticket_ids:
                rec = self.data["tickets"].get(tid)
                if rec is None:
                    continue
                if rec.get("status") == "completed":
                    continue
                rec["status"] = "completed"
                rec["pid"] = None
                rec["last_error"] = ""
                rec["commit_sha"] = commit_sha or rec.get("commit_sha", "")
                rec["updated_at"] = utc_now_iso()
                rec.setdefault("history", []).append({
                    "attempt": rec.get("attempts", 0),
                    "outcome": "completed-landed",
                    "commit_sha": rec.get("commit_sha", ""),
                    "at": rec["updated_at"],
                })
                flipped.append(tid)
            if flipped:
                self.save()
        return flipped

    def mark_completed(self, ticket_id: str, *, commit_sha: str, model: str) -> None:
        with self._lock:
            rec = self.data["tickets"].setdefault(ticket_id, {"attempts": 1, "history": []})
            rec["status"] = "completed"
            rec["commit_sha"] = commit_sha
            rec["model"] = model
            rec["pid"] = None
            rec["last_error"] = ""
            rec["updated_at"] = utc_now_iso()
            rec.setdefault("history", []).append({
                "attempt": rec.get("attempts", 1),
                "outcome": "completed",
                "commit_sha": commit_sha,
                "model": model,
                "at": rec["updated_at"],
            })
            self.save()

    def mark_attempt_failed(
        self,
        ticket_id: str,
        *,
        error: str,
        diff_summary: str,
        max_attempts: int,
        escalation_bundle: Path | None = None,
    ) -> str:
        with self._lock:
            rec = self.data["tickets"].setdefault(ticket_id, {"attempts": 1, "history": []})
            attempts = int(rec.get("attempts", 1))
            exhausted = attempts >= max_attempts
            new_status = "needs-attention" if exhausted else "failed"
            rec["status"] = new_status
            rec["pid"] = None
            rec["last_error"] = error
            rec["last_diff_summary"] = diff_summary
            if escalation_bundle is not None:
                rec["escalation_bundle"] = str(escalation_bundle)
            rec["updated_at"] = utc_now_iso()
            rec.setdefault("history", []).append({
                "attempt": attempts,
                "outcome": new_status,
                "error": error[:1000],
                "model": rec.get("model", ""),
                "at": rec["updated_at"],
            })
            self.save()
            return new_status

    def reset_ticket(self, ticket_id: str, reason: str = "") -> bool:
        with self._lock:
            if ticket_id not in self.data["tickets"]:
                return False
            rec = self.data["tickets"][ticket_id]
            cleared_error = rec.get("last_error", "")
            rec["status"] = "reset"
            rec["attempts"] = 0
            rec["pid"] = None
            rec["last_error"] = ""
            rec["updated_at"] = utc_now_iso()
            rec["reset_reason"] = reason
            rec["reset_at"] = rec["updated_at"]
            rec.setdefault("reset_history", []).append({
                "at": rec["updated_at"],
                "reason": reason,
                "cleared_error": cleared_error[:500],
            })
            self.save()
        self.record_event("reset", ticket_id, reason or "manual reset")
        return True

    def can_escalate_to_cloud(self) -> bool:
        with self._lock:
            self._roll_week_if_needed()
            acu = self.data["cloud_acu"]
            return float(acu.get("used_acus", 0.0)) < float(acu.get("cap_acus", self.weekly_cloud_acu_cap))

    def record_cloud_acu(self, ticket_id: str, acus: float, note: str = "") -> dict[str, Any]:
        with self._lock:
            self._roll_week_if_needed()
            acu = self.data["cloud_acu"]
            acu["used_acus"] = round(float(acu.get("used_acus", 0.0)) + float(acus), 4)
            acu.setdefault("escalations", []).append({
                "ticket_id": ticket_id,
                "acus": float(acus),
                "note": note,
                "at": utc_now_iso(),
            })
            self.save()
            return dict(acu)

    def mark_epic_pushed(self, epic_id: str) -> None:
        with self._lock:
            pushed = self.data.setdefault("pushed_epics", [])
            if epic_id not in pushed:
                pushed.append(epic_id)
                self.save()

    def record_run(self, run_id: str) -> None:
        with self._lock:
            self.data.setdefault("runs", []).append({
                "run_id": run_id,
                "started_at": utc_now_iso(),
            })
            self.save()

    def record_unreviewed_ticket(
        self,
        ticket_id: str,
        *,
        commit_sha: str,
        size: str,
        ticket_class: str,
        title: str,
    ) -> None:
        with self._lock:
            rev = self.data.setdefault("review", {"pending": [], "history": []})
            pending = rev.setdefault("pending", [])
            pending[:] = [item for item in pending if item.get("ticket_id") != ticket_id]
            pending.append({
                "ticket_id": ticket_id,
                "commit_sha": commit_sha,
                "size": str(size).upper(),
                "ticket_class": ticket_class,
                "title": title,
                "at": utc_now_iso(),
            })
            self.save()

    def pending_review_tickets(self) -> list[dict[str, Any]]:
        with self._lock:
            rev = self.data.get("review", {})
            return [dict(item) for item in rev.get("pending", [])]

    def should_trigger_review(self, batch_size: int, *, flush: bool = False) -> tuple[bool, str]:
        with self._lock:
            pending = self.data.get("review", {}).get("pending", [])
            if not pending:
                return False, ""
            if flush:
                return True, f"manual/flush review ({len(pending)} pending ticket(s))"
            big_or_risky = [
                item["ticket_id"]
                for item in pending
                if item.get("ticket_class") == "risky-core" or str(item.get("size", "")).upper() in ("L", "XL")
            ]
            if big_or_risky:
                return True, f"big/risky ticket completed ({', '.join(big_or_risky)})"
            if len(pending) >= batch_size:
                return True, f"small-ticket batch threshold reached ({len(pending)}/{batch_size})"
            return False, ""

    def record_review_result(
        self,
        *,
        review_id: str,
        tickets: list[str],
        outcome: str,
        model: str,
        report_path: Path | None,
        fix_commit_sha: str = "",
        error: str = "",
    ) -> None:
        with self._lock:
            rev = self.data.setdefault("review", {"pending": [], "history": []})
            reviewed_set = set(tickets)
            rev["pending"] = [
                item for item in rev.get("pending", []) if item.get("ticket_id") not in reviewed_set
            ]
            rev.setdefault("history", []).append({
                "review_id": review_id,
                "tickets": list(tickets),
                "outcome": outcome,
                "model": model,
                "fix_commit_sha": fix_commit_sha,
                "report_path": str(report_path) if report_path else "",
                "error": error[:1000],
                "at": utc_now_iso(),
            })
            self.save()
