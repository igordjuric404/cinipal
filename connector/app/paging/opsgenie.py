"""Opsgenie paging adapter. Same PagingAdapter interface as PagerDuty (M08-08)."""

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

DEFAULT_BASE_URL = "https://api.opsgenie.com"


class OpsgenieAdapter(PagingAdapter):
    name = "opsgenie"
    provider = "opsgenie"

    def __init__(
        self,
        token: str,
        *,
        http: HttpClient | None = None,
        base_url: str = DEFAULT_BASE_URL,
        schedule_id: str | None = None,
        write_enabled: bool = False,
    ):
        if not (token or "").strip():
            raise ValueError("Opsgenie token is required")
        self.token = token.strip()
        self.schedule_id = (schedule_id or "").strip() or None
        self._write_enabled = bool(write_enabled)
        self.http = http if http is not None else UrllibHttpClient(base_url)

    @property
    def capabilities(self) -> Capability:
        return "read-write" if self._write_enabled else "read-only"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"GenieKey {self.token}"}

    def _call(self, method: str, path: str, *, json_body: Mapping[str, Any] | None = None) -> tuple[int, Any]:
        return self.http.request(method, path, headers=self._headers(), json_body=json_body)

    def test_connection(self) -> ConnectionTestResult:
        status, body = self._call("GET", "/v2/alerts")
        if status != 200:
            return ConnectionTestResult(False, f"Opsgenie alerts probe failed ({status})")
        return ConnectionTestResult(True, "ok")

    def on_call(self) -> OnCallPerson | None:
        path = f"/v2/schedules/{self.schedule_id}/on-calls" if self.schedule_id else "/v2/schedules"
        status, body = self._call("GET", path)
        if status != 200:
            return None
        data = (body or {}).get("data")
        if isinstance(data, list) and data:
            first = data[0] if isinstance(data[0], dict) else {}
            participants = first.get("onCallParticipants") or first.get("participants") or []
            person = participants[0] if participants else first
        elif isinstance(data, dict):
            participants = data.get("onCallParticipants") or data.get("participants") or []
            person = participants[0] if participants else data
        else:
            return None
        user_id = str(person.get("id") or person.get("username") or "").strip()
        if not user_id:
            return None
        return OnCallPerson(
            id=user_id,
            name=str(person.get("name") or person.get("username") or user_id),
            email=person.get("username") if "@" in str(person.get("username") or "") else None,
        )

    def page_state(self, page_id: str) -> PageState:
        status, body = self._call("GET", f"/v2/alerts/{page_id}")
        if status != 200:
            return PageState(page_id=page_id, status="unknown", raw=dict(body or {}))
        alert = dict((body or {}).get("data") or {})
        acked = bool(alert.get("acknowledged"))
        closed = str(alert.get("status") or "") == "closed"
        owner = str(alert.get("owner") or "") or None
        mapped = "resolved" if closed else ("acknowledged" if acked else "triggered")
        if alert.get("reassigned"):
            mapped = "reassigned"
        return PageState(
            page_id=str(alert.get("id") or page_id),
            status=mapped,
            assignee_id=owner,
            human_handled=acked or closed or bool(alert.get("reassigned")),
            raw=alert,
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
        if action == "resolve":
            status, _body = self._call("POST", f"/v2/alerts/{page_id}/close", json_body={"note": reason})
        else:
            status, _body = self._call(
                "POST", f"/v2/alerts/{page_id}/escalate", json_body={"note": reason},
            )
        if status not in {200, 202}:
            return WriteResult(False, False, f"write_failed_{status}", current)
        return WriteResult(True, True, action, self.page_state(page_id))
