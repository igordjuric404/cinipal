"""Crash-safe local state store (.local-orchestrator/state.json) with atomic persistence."""
from __future__ import annotations

import datetime as dt
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from .config import CHECKPOINTS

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
        "checkpoints": {
            cp.id: {
                "status": "pending",
                "title": cp.title,
                "triggered_at": None,
                "approved_at": None,
                "note": "",
            }
            for cp in CHECKPOINTS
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
            # Ensure all defined checkpoints exist even after upgrades
            cps = base.setdefault("checkpoints", {})
            for cp in CHECKPOINTS:
                cps.setdefault(
                    cp.id,
                    {
                        "status": "pending",
                        "title": cp.title,
                        "triggered_at": None,
                        "approved_at": None,
                        "note": "",
                    },
                )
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

    def reset_ticket(self, ticket_id: str) -> bool:
        with self._lock:
            if ticket_id not in self.data["tickets"]:
                return False
            rec = self.data["tickets"][ticket_id]
            rec["status"] = "reset"
            rec["attempts"] = 0
            rec["pid"] = None
            rec["last_error"] = ""
            rec["updated_at"] = utc_now_iso()
            self.save()
            return True

    def checkpoint_status(self, checkpoint_id: str) -> str:
        with self._lock:
            return self.data["checkpoints"][checkpoint_id]["status"]

    def trigger_checkpoint(self, checkpoint_id: str) -> bool:
        with self._lock:
            cp = self.data["checkpoints"][checkpoint_id]
            if cp["status"] != "pending":
                return False
            cp["status"] = "waiting_approval"
            cp["triggered_at"] = utc_now_iso()
            self.save()
            return True

    def approve_checkpoint(self, checkpoint_id: str, note: str = "") -> None:
        with self._lock:
            cp = self.data["checkpoints"][checkpoint_id]
            cp["status"] = "approved"
            cp["approved_at"] = utc_now_iso()
            cp["note"] = note
            self.save()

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
