"""Sessions REST service: idempotency, follow-ups, concurrency cap, and timeout sweeper (M11-04)."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .errors import ApiError, ErrorCode

ALLOWED_THINKING_MODES: tuple[str, ...] = ("default", "lightning", "auto", "deep", "fast")
ACTIVE_STATUSES: frozenset[str] = frozenset({"running", "follow_up_running"})
WINDOW_CONFLICT_MESSAGE = "start a new investigation to change the analysis window"


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def _request_fingerprint(
    *,
    input_text: str,
    title: str,
    time_window: Any,
    thinking_mode: str,
    follow_up_session_id: str | None,
) -> str:
    payload = json.dumps(
        {
            "input": input_text,
            "title": title,
            "time": time_window,
            "thinking_mode": thinking_mode,
            "follow_up_session_id": follow_up_session_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _public_summary(rec: dict[str, Any]) -> dict[str, Any]:
    """Session summary for POST and list routes (REQ-API-012: never includes 'messages')."""
    return {
        "id": rec["id"],
        "investigation_id": rec["investigation_id"],
        "title": rec["title"],
        "status": rec["status"],
        "idempotency_key": rec["idempotency_key"],
        "time": rec["time_window"],
        "thinking_mode": rec["thinking_mode"],
        "agent_session_id": rec["agent_session_id"],
        "created_at": rec["created_at"],
        "updated_at": rec["updated_at"],
    }


class SessionRepository:
    """Durable session repository (in-memory or JSON-file backed for restart survival)."""

    def __init__(
        self,
        *,
        storage_path: Path | None = None,
        concurrency_cap: int | None = None,
        retry_after_s: int | None = None,
        session_timeout_s: int | None = None,
    ) -> None:
        self.storage_path = storage_path
        self.concurrency_cap = (
            concurrency_cap if concurrency_cap is not None else _env_int("API_SESSION_CONCURRENCY_CAP", 15)
        )
        self.retry_after_s = (
            retry_after_s if retry_after_s is not None else _env_int("API_RETRY_AFTER_DEFAULT_S", 30)
        )
        self.session_timeout_s = (
            session_timeout_s if session_timeout_s is not None else _env_int("SESSION_TIMEOUT_S", 3600)
        )
        self._sessions: dict[str, dict[str, Any]] = {}
        self._idem_index: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        if self.storage_path is None or not self.storage_path.exists():
            return
        data = json.loads(self.storage_path.read_text(encoding="utf-8"))
        self._sessions = dict(data.get("sessions") or {})
        self._idem_index = dict(data.get("idem_index") or {})
        self.events = list(data.get("events") or [])

    def _save(self) -> None:
        if self.storage_path is None:
            return
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(
            json.dumps(
                {
                    "sessions": self._sessions,
                    "idem_index": self._idem_index,
                    "events": self.events,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def _idem_key(self, org_id: str, key_id: str, idempotency_key: str) -> str:
        return f"{org_id}:{key_id}:{idempotency_key}"

    def active_count(self, org_id: str) -> int:
        return sum(
            1 for s in self._sessions.values() if s["org_id"] == org_id and s["status"] in ACTIVE_STATUSES
        )

    def create_or_continue(
        self,
        org_id: str,
        *,
        created_by_key_id: str,
        input_text: str | None,
        idempotency_key: str | None,
        title: str | None = None,
        time_window: Any = None,
        thinking_mode: str | None = None,
        follow_up_session_id: str | None = None,
        agent_runner: Callable[[dict[str, Any]], Any] | None = None,
        now: datetime | None = None,
    ) -> tuple[int, dict[str, Any]]:
        clean_input = (input_text or "").strip()
        if not clean_input:
            raise ApiError(ErrorCode.invalid_argument, "'input' is required.")
        clean_idem = (idempotency_key or "").strip()
        if not clean_idem:
            raise ApiError(ErrorCode.invalid_argument, "'idempotency_key' is required.")
        if len(clean_idem) > 128:
            raise ApiError(ErrorCode.invalid_argument, "'idempotency_key' must be at most 128 characters.")
        clean_title = (title or "").strip()
        if len(clean_title) > 256:
            raise ApiError(ErrorCode.invalid_argument, "'title' must be at most 256 characters.")
        mode = (thinking_mode or "default").strip() or "default"
        if mode not in ALLOWED_THINKING_MODES:
            raise ApiError(
                ErrorCode.invalid_argument,
                f"Invalid 'thinking_mode': {mode!r}; expected one of {', '.join(ALLOWED_THINKING_MODES)}.",
            )

        fp = _request_fingerprint(
            input_text=clean_input,
            title=clean_title,
            time_window=time_window,
            thinking_mode=mode,
            follow_up_session_id=follow_up_session_id,
        )
        ik = self._idem_key(org_id, created_by_key_id, clean_idem)
        existing_idem = self._idem_index.get(ik)
        if existing_idem is not None:
            if existing_idem["fingerprint"] != fp:
                raise ApiError(
                    ErrorCode.conflict,
                    "Idempotency key was already used with a different request body.",
                )
            existing_rec = self._sessions[existing_idem["session_id"]]
            return 200, _public_summary(existing_rec)

        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        ts_iso = ts.isoformat()

        if follow_up_session_id:
            target = self._sessions.get(follow_up_session_id)
            if target is None or target["org_id"] != org_id:
                raise ApiError(ErrorCode.not_found, f"Session not found: {follow_up_session_id}")
            if target["created_by_key_id"] != created_by_key_id:
                raise ApiError(ErrorCode.permission_denied, "Caller does not own this session.")
            if time_window is not None and time_window != target["time_window"]:
                raise ApiError(ErrorCode.conflict, WINDOW_CONFLICT_MESSAGE)
            if target["status"] not in ACTIVE_STATUSES and self.active_count(org_id) >= self.concurrency_cap:
                raise ApiError(
                    ErrorCode.resource_exhausted,
                    f"Organization concurrency cap ({self.concurrency_cap}) reached.",
                    retry_after=self.retry_after_s,
                )
            target["status"] = "follow_up_running"
            target["updated_at"] = ts_iso
            target["started_at"] = ts_iso
            target["messages"].append({"role": "user", "content": clean_input, "created_at": ts_iso})
            self._idem_index[ik] = {"session_id": target["id"], "fingerprint": fp}
            self._save()
            if agent_runner is not None:
                agent_runner(
                    {
                        "session_id": target["id"],
                        "agent_session_id": target["agent_session_id"],
                        "input": clean_input,
                        "is_follow_up": True,
                    }
                )
            return 201, _public_summary(target)

        if self.active_count(org_id) >= self.concurrency_cap:
            raise ApiError(
                ErrorCode.resource_exhausted,
                f"Organization concurrency cap ({self.concurrency_cap}) reached.",
                retry_after=self.retry_after_s,
            )

        sid = str(uuid.uuid4())
        rec = {
            "id": sid,
            "org_id": org_id,
            "investigation_id": str(uuid.uuid4()),
            "title": clean_title or clean_input[:80],
            "status": "running",
            "idempotency_key": clean_idem,
            "created_by_key_id": created_by_key_id,
            "time_window": time_window,
            "thinking_mode": mode,
            "agent_session_id": f"agent-sess-{uuid.uuid4().hex[:12]}",
            "created_at": ts_iso,
            "updated_at": ts_iso,
            "started_at": ts_iso,
            "messages": [{"role": "user", "content": clean_input, "created_at": ts_iso}],
        }
        self._sessions[sid] = rec
        self._idem_index[ik] = {"session_id": sid, "fingerprint": fp}
        self._save()
        if agent_runner is not None:
            agent_runner(
                {
                    "session_id": sid,
                    "agent_session_id": rec["agent_session_id"],
                    "input": clean_input,
                    "is_follow_up": False,
                }
            )
        return 201, _public_summary(rec)

    def mark_idle(self, org_id: str, session_id: str, *, now: datetime | None = None) -> dict[str, Any]:
        rec = self._sessions.get(session_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Session not found: {session_id}")
        rec["status"] = "idle"
        rec["updated_at"] = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        self._save()
        return _public_summary(rec)

    def list_sessions(self, org_id: str) -> list[dict[str, Any]]:
        rows = [s for s in self._sessions.values() if s["org_id"] == org_id]
        rows.sort(key=lambda r: r["created_at"], reverse=True)
        return [_public_summary(r) for r in rows]

    def get_session(self, org_id: str, session_id: str) -> dict[str, Any]:
        rec = self._sessions.get(session_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Session not found: {session_id}")
        out = _public_summary(rec)
        out["messages"] = list(rec["messages"])
        return out

    def sweep_timeouts(
        self,
        org_id: str,
        *,
        now: datetime | None = None,
        timeout_s: int | None = None,
    ) -> list[str]:
        """Mark running / follow_up_running sessions older than timeout_s as failed with one event each."""
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        limit_s = timeout_s if timeout_s is not None else self.session_timeout_s
        timed_out: list[str] = []
        for rec in self._sessions.values():
            if rec["org_id"] != org_id or rec["status"] not in ACTIVE_STATUSES:
                continue
            started = datetime.fromisoformat(rec["started_at"])
            if (ts - started).total_seconds() > limit_s:
                rec["status"] = "failed"
                rec["updated_at"] = ts.isoformat()
                self.events.append(
                    {
                        "kind": "session_timed_out",
                        "org_id": org_id,
                        "session_id": rec["id"],
                        "timeout_s": limit_s,
                        "at": ts.isoformat(),
                    }
                )
                timed_out.append(rec["id"])
        if timed_out:
            self._save()
        return timed_out
