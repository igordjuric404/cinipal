"""PagerDuty REST API v2 paging adapter (M08-08)."""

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

DEFAULT_BASE_URL = "https://api.pagerduty.com"
ACCEPT = "application/vnd.pagerduty+json;version=2"


class PagerDutyAdapter(PagingAdapter):
    name = "pagerduty"
    provider = "pagerduty"

    def __init__(
        self,
        token: str,
        *,
        http: HttpClient | None = None,
        base_url: str = DEFAULT_BASE_URL,
        service_id: str | None = None,
        write_enabled: bool = False,
    ):
        if not (token or "").strip():
            raise ValueError("PagerDuty token is required")
        self.token = token.strip()
        self.service_id = (service_id or "").strip() or None
        self._write_enabled = bool(write_enabled)
        self.http = http if http is not None else UrllibHttpClient(base_url)

    @property
    def capabilities(self) -> Capability:
        return "read-write" if self._write_enabled else "read-only"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Token token={self.token}",
            "Accept": ACCEPT,
        }

    def _call(
        self,
        method: str,
        path: str,
        *,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, Any] | None = None,
    ) -> tuple[int, Any]:
        return self.http.request(method, path, headers=self._headers(), json_body=json_body, params=params)

    def test_connection(self) -> ConnectionTestResult:
        status, body = self._call("GET", "/services")
        if status != 200:
            return ConnectionTestResult(False, f"PagerDuty services probe failed ({status})")
        services = list((body or {}).get("services") or [])
        if self.service_id and not any(str(item.get("id")) == self.service_id for item in services):
            return ConnectionTestResult(False, f"configured service {self.service_id} is not visible", self.service_id)
        oncall_status, oncall_body = self._call("GET", "/oncalls")
        if oncall_status != 200:
            return ConnectionTestResult(False, f"PagerDuty on-call probe failed ({oncall_status})")
        if not list((oncall_body or {}).get("oncalls") or []):
            return ConnectionTestResult(False, "PagerDuty returned no current on-call")
        chosen = self.service_id or (str(services[0]["id"]) if services else None)
        return ConnectionTestResult(True, "ok", chosen)

    def on_call(self) -> OnCallPerson | None:
        status, body = self._call("GET", "/oncalls")
        if status != 200:
            return None
        rows = list((body or {}).get("oncalls") or [])
        primary = None
        for row in rows:
            level = row.get("escalation_level")
            if level in (1, "1", None) and primary is None:
                primary = row
            if level in (1, "1"):
                primary = row
                break
        if primary is None and rows:
            primary = rows[0]
        if not primary:
            return None
        user = primary.get("user") or {}
        user_id = str(user.get("id") or "").strip()
        if not user_id:
            return None
        return OnCallPerson(
            id=user_id,
            name=str(user.get("summary") or user.get("name") or user_id),
            email=(str(user["email"]) if user.get("email") else None),
            extra={"escalation_level": primary.get("escalation_level"), "schedule": primary.get("schedule")},
        )

    def page_state(self, page_id: str) -> PageState:
        status, body = self._call("GET", f"/incidents/{page_id}")
        if status != 200:
            return PageState(page_id=page_id, status="unknown", raw=dict(body or {}))
        incident = dict((body or {}).get("incident") or {})
        return _map_incident(page_id, incident)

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
        payload: dict[str, Any] = {"incident": {"type": "incident_reference"}}
        if action == "resolve":
            payload["incident"]["status"] = "resolved"
            payload["incident"]["resolution"] = reason
        else:
            on_call = self.on_call()
            payload["incident"]["escalation_level"] = 2
            if on_call is not None:
                payload["incident"]["assignments"] = [
                    {"assignee": {"id": on_call.id, "type": "user_reference"}},
                ]
        status, body = self._call("PUT", f"/incidents/{page_id}", json_body=payload)
        if status != 200:
            return WriteResult(False, False, f"write_failed_{status}", current)
        incident = dict((body or {}).get("incident") or {})
        return WriteResult(True, True, action, _map_incident(page_id, incident))


def _map_incident(page_id: str, incident: Mapping[str, Any]) -> PageState:
    status = str(incident.get("status") or "unknown")
    assignments = list(incident.get("assignments") or [])
    assignee_id = None
    if assignments:
        assignee = (assignments[0] or {}).get("assignee") or {}
        assignee_id = str(assignee.get("id") or "") or None
    acknowledgements = list(incident.get("acknowledgements") or [])
    reassigned = bool(incident.get("reassigned"))
    last_change = incident.get("last_status_change_by") or {}
    person_changed = str(last_change.get("type") or "") in {"user", "user_reference"}
    human = (
        status in {"acknowledged", "resolved"}
        or bool(acknowledgements)
        or reassigned
        or (person_changed and status != "triggered")
    )
    mapped = status
    if reassigned and status == "triggered":
        mapped = "reassigned"
        human = True
    return PageState(
        page_id=str(incident.get("id") or page_id),
        status=mapped,
        assignee_id=assignee_id,
        human_handled=human,
        raw=dict(incident),
    )
