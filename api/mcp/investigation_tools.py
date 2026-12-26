"""MCP investigation tools: depth mode, wait_seconds, billable runs, follow-up ownership, ui_url (M11-10)."""

from __future__ import annotations

import os
import uuid
from typing import Any, Callable

from ..errors import ApiError, ErrorCode
from ..investigations import InMemoryInvestigationRepository

DEFAULT_WAIT_CAP_SECONDS = 25
ALLOWED_MCP_MODES: tuple[str, ...] = ("lightning", "default")


def resolve_mode_and_model(mode: str | None) -> tuple[str, str]:
    """Map MCP investigate mode ('lightning' default, or 'default') to model config (REQ-ENG-025)."""
    chosen = (mode or "lightning").strip().lower() or "lightning"
    if chosen not in ALLOWED_MCP_MODES:
        raise ApiError(
            ErrorCode.invalid_argument,
            f"Invalid mode {mode!r}; expected 'lightning' or 'default'.",
        )
    base_model = os.environ.get("AGENT_MODEL", "sonnet").strip() or "sonnet"
    if chosen == "lightning":
        lightning_model = os.environ.get("AGENT_MODEL_LIGHTNING", "").strip()
        return chosen, lightning_model or base_model
    return chosen, base_model


class McpInvestigationService:
    """Service layer backing MCP investigate / start_investigation and get_investigation / read_investigation."""

    def __init__(
        self,
        repo: InMemoryInvestigationRepository,
        *,
        max_wait_seconds: int = DEFAULT_WAIT_CAP_SECONDS,
        wait_hook: Callable[[str, int], None] | None = None,
    ) -> None:
        self.repo = repo
        self.max_wait_seconds = max_wait_seconds
        self.wait_hook = wait_hook
        # Per-investigation MCP run metadata (session_id, owner_key_id, agent_session_id, depth, model, billable).
        self.runs: dict[str, dict[str, Any]] = {}
        self._session_to_canvas: dict[str, str] = {}

    def _validate_wait(self, wait_seconds: Any) -> int:
        if wait_seconds is None:
            return 0
        try:
            ws = int(wait_seconds)
        except (TypeError, ValueError) as exc:
            raise ApiError(ErrorCode.invalid_argument, f"Invalid wait_seconds: {wait_seconds!r}") from exc
        if ws < 0 or ws > self.max_wait_seconds:
            raise ApiError(
                ErrorCode.invalid_argument,
                f"wait_seconds must be between 0 and {self.max_wait_seconds} (got {ws}).",
            )
        return ws

    def _ui_url(self, canvas_id: str) -> str:
        return f"{self.repo.public_url}/investigations/{canvas_id}"

    def investigate(
        self,
        org_id: str,
        *,
        caller_key_id: str,
        source: str | None = None,
        alert_id: str | None = None,
        mode: str | None = None,
        wait_seconds: int = 0,
        follow_up_session_id: str | None = None,
        labels: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        ws = self._validate_wait(wait_seconds)
        depth, model = resolve_mode_and_model(mode)

        if follow_up_session_id:
            prev_canvas = self._session_to_canvas.get(follow_up_session_id)
            if prev_canvas is None:
                raise ApiError(ErrorCode.not_found, f"Session not found: {follow_up_session_id}")
            prev_run = self.runs[prev_canvas]
            if prev_run["org_id"] != org_id or prev_run["owner_key_id"] != caller_key_id:
                raise ApiError(ErrorCode.permission_denied, "Caller does not own this investigation session.")
            agent_session_id = prev_run["agent_session_id"]
            canvas_id = prev_canvas
            session_id = follow_up_session_id
            self.repo.reserve_followup(org_id, canvas_id)
            prev_run["depth"] = depth
            prev_run["model"] = model
            prev_run["follow_ups"] = int(prev_run.get("follow_ups", 0)) + 1
        else:
            # Every call creates a new billable investigation; never dedupe on source text (REQ-MCP-005).
            started = self.repo.start_investigation(
                org_id,
                source=source,
                alert_id=alert_id,
                labels=labels,
                created_by_key_id=caller_key_id,
            )
            canvas_id = started["canvasId"]
            session_id = f"sess-{uuid.uuid4().hex[:12]}"
            agent_session_id = f"agent-sess-{uuid.uuid4().hex[:12]}"
            self.runs[canvas_id] = {
                "org_id": org_id,
                "canvasId": canvas_id,
                "session_id": session_id,
                "agent_session_id": agent_session_id,
                "owner_key_id": caller_key_id,
                "depth": depth,
                "model": model,
                "billable": True,
                "follow_ups": 0,
            }
            self._session_to_canvas[session_id] = canvas_id

        if ws > 0 and self.wait_hook is not None:
            self.wait_hook(canvas_id, ws)

        rec = self.repo.get_investigation(org_id, canvas_id)
        ui_url = self._ui_url(canvas_id)
        if rec["isComplete"]:
            return {
                "canvasId": canvas_id,
                "canvasUrl": ui_url,
                "ui_url": ui_url,
                "session_id": session_id,
                "agent_session_id": agent_session_id,
                "status": rec["status"],
                "isComplete": True,
                "depth": depth,
                "model": model,
                "billable": True,
                "mttrMetrics": rec["mttrMetrics"],
                "reports": rec["reports"],
            }
        return {
            "canvasId": canvas_id,
            "canvasUrl": ui_url,
            "ui_url": ui_url,
            "session_id": session_id,
            "agent_session_id": agent_session_id,
            "status": "running",
            "isComplete": False,
            "depth": depth,
            "model": model,
            "billable": True,
        }

    def read_investigation(
        self,
        org_id: str,
        *,
        identifier: str,
        wait_seconds: int = 0,
    ) -> dict[str, Any]:
        ws = self._validate_wait(wait_seconds)
        canvas_id = self._session_to_canvas.get(identifier, identifier)
        rec = self.repo.get_investigation(org_id, canvas_id)
        if not rec["isComplete"] and ws > 0 and self.wait_hook is not None:
            self.wait_hook(canvas_id, ws)
            rec = self.repo.get_investigation(org_id, canvas_id)
        out = dict(rec)
        out["ui_url"] = self._ui_url(canvas_id)
        run = self.runs.get(canvas_id)
        if run is not None:
            out["session_id"] = run["session_id"]
        return out
