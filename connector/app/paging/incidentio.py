"""incident.io paging adapter. Same PagingAdapter interface as PagerDuty (M08-08)."""

from __future__ import annotations

from typing import Any, Mapping

from .adapter import (
    Capability,
    ConnectionTestResult,
    OnCallPerson,
    PageState,
    PagingAdapter,
    WriteResult,
    is_human_handled,
)
from .http import HttpClient, UrllibHttpClient

DEFAULT_BASE_URL = "https://api.incident.io"


class IncidentIoAdapter(PagingAdapter):
    name = "incidentio"
    provider = "incidentio"

    def __init__(
        self,
        token: str,
        *,
        http: HttpClient | None = None,
        base_url: str = DEFAULT_BASE_URL,
        write_enabled: bool = False,
    ):
        if not (token or "").strip():
            raise ValueError("incident.io token is required")
        self.token = token.strip()
        self._write_enabled = bool(write_enabled)
        self.http = http if http is not None else UrllibHttpClient(base_url)

    @property
    def capabilities(self) -> Capability:
        return "read-write" if self._write_enabled else "read-only"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _call(self, method: str, path: str, *, json_body: Mapping[str, Any] | None = None) -> tuple[int, Any]:
        return self.http.request(method, path, headers=self._headers(), json_body=json_body)

    def test_connection(self) -> ConnectionTestResult:
        status, _body = self._call("GET", "/v2/incidents")
        if status != 200:
            return ConnectionTestResult(False, f"incident.io incidents probe failed ({status})")
        return ConnectionTestResult(True, "ok")

    def on_call(self) -> OnCallPerson | None:
        status, body = self._call("GET", "/v2/schedules")
        if status != 200:
            return None
        schedules = list((body or {}).get("schedules") or [])
        if not schedules:
            return None
        current = schedules[0].get("current_shifts") or schedules[0].get("on_call") or []
        person = current[0] if current else schedules[0]
        user = person.get("user") if isinstance(person, dict) else None
        user = user or person
        user_id = str((user or {}).get("id") or "").strip()
        if not user_id:
            return None
        return OnCallPerson(
            id=user_id,
            name=str(user.get("name") or user_id),
            email=user.get("email"),
        )

    def page_state(self, page_id: str) -> PageState:
        status, body = self._call("GET", f"/v2/incidents/{page_id}")
        if status != 200:
            return PageState(page_id=page_id, status="unknown", raw=dict(body or {}))
        incident = dict((body or {}).get("incident") or body or {})
        raw_status = str(incident.get("status") or "unknown")
        mapped = {
            "triage": "triggered",
            "investigating": "triggered",
            "live": "acknowledged",
            "closed": "resolved",
            "resolved": "resolved",
        }.get(raw_status, raw_status)
        if incident.get("reassigned"):
            mapped = "reassigned"
        assignee = incident.get("assignee") or incident.get("lead") or {}
        return PageState(
            page_id=str(incident.get("id") or page_id),
            status=mapped,
            assignee_id=str(assignee.get("id") or "") or None,
            human_handled=mapped in {"acknowledged", "resolved", "reassigned"},
            raw=incident,
        )

    def escalate(self, page_id: str, reason: str) -> WriteResult:
        return self._write(page_id, reason, action="escalate")

    def resolve(self, page_id: str, reason: str) -> WriteResult:
        return self._write(page_id, reason, action="resolve")

    def _write(self, page_id: str, reason: str, *, action: str) -> WriteResult:
        if self.capabilities == "read-only":
            return WriteResult(False, False, "read_only")
        current = self.page_state(page_id)
        if is_human_handled(current):
            return WriteResult(True, False, "human_handled", current)
        status, _body = self._call(
            "POST",
            f"/v2/incidents/{page_id}/actions/edit",
            json_body={"incident": {"status": "closed" if action == "resolve" else "live"}, "reason": reason},
        )
        if status not in {200, 201}:
            return WriteResult(False, False, f"write_failed_{status}", current)
        return WriteResult(True, True, action, self.page_state(page_id))
