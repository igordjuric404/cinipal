"""Unit tests for M08-08 paging adapters, routing, digest and setup. Fake HTTP, no network."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

from app.paging.digest import digest_is_due, digest_window, send_digest
from app.paging.guard import PagingWriteRefused, guarded_write
from app.paging.pagerduty import PagerDutyAdapter
from app.paging.routing import on_paging_timeout, route_incoming_page
from app.paging.setup import SetupError, run_setup
from app.store import DEFAULT_ORG_ID, MemoryStore, write_access
from app.store import paging as store_paging
from control.ingest.store import MemoryAlertStore, generate_ingest_token, hash_ingest_token
from mocks.app import DEFAULT_TOKENS, create_vendor_app

ORG = DEFAULT_ORG_ID
TOKEN = "pd_test_token"


class FakePagerDutyHttp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []
        self.incidents = {
            "PDINC001": {
                "id": "PDINC001",
                "status": "triggered",
                "assignments": [],
            },
            "PDINC003": {
                "id": "PDINC003",
                "status": "acknowledged",
                "acknowledgements": [{"acknowledger": {"id": "PDUSER1"}}],
                "assignments": [{"assignee": {"id": "PDUSER1"}}],
            },
            "PDINC004": {
                "id": "PDINC004",
                "status": "triggered",
                "reassigned": True,
                "assignments": [{"assignee": {"id": "PDUSER2"}}],
            },
        }
        self.oncalls = [{
            "escalation_level": 1,
            "user": {"id": "PDUSER1", "summary": "Alex Chen", "email": "alex.chen@example.test"},
        }]
        self.services = [{"id": "PDSVC01", "name": "orders-sync", "status": "critical"}]
        self.fail_services = False

    def request(self, method, path, *, headers=None, json_body=None, params=None):
        self.calls.append((method, path, json_body))
        if path == "/services":
            if self.fail_services:
                return 401, {"error": {"message": "unauthorized"}}
            return 200, {"services": self.services}
        if path == "/oncalls":
            return 200, {"oncalls": self.oncalls}
        if path.startswith("/incidents/") and method == "GET":
            page_id = path.rsplit("/", 1)[-1]
            incident = self.incidents.get(page_id)
            if incident is None:
                return 404, {"error": {"message": "not found"}}
            return 200, {"incident": dict(incident)}
        if path.startswith("/incidents/") and method == "PUT":
            page_id = path.rsplit("/", 1)[-1]
            incident = self.incidents[page_id]
            update = (json_body or {}).get("incident") or {}
            if update.get("status"):
                incident["status"] = update["status"]
            if update.get("assignments"):
                incident["assignments"] = update["assignments"]
            return 200, {"incident": dict(incident)}
        return 500, {}


class MockHttp:
    def __init__(self, token: str):
        self.client = TestClient(create_vendor_app("pagerduty"))
        self.token = token

    def request(self, method, path, *, headers=None, json_body=None, params=None):
        hdrs = {"Authorization": f"Token token={self.token}", **dict(headers or {})}
        response = self.client.request(method, path, headers=hdrs, json=json_body, params=params)
        try:
            body = response.json()
        except Exception:
            body = {}
        return response.status_code, body


def _adapter(http=None, *, write_enabled=False, service_id="PDSVC01") -> PagerDutyAdapter:
    return PagerDutyAdapter(TOKEN, http=http or FakePagerDutyHttp(), service_id=service_id, write_enabled=write_enabled)


def _alert_store():
    store = MemoryAlertStore()
    token = generate_ingest_token()
    conn = store.create_connection(ORG, name="pagerduty-alerts", token_hash=hash_ingest_token(token))
    return store, conn


def test_on_call_parsing_and_page_state_mapping():
    adapter = _adapter()
    person = adapter.on_call()
    assert person is not None
    assert person.id == "PDUSER1"
    assert person.name == "Alex Chen"
    triggered = adapter.page_state("PDINC001")
    assert triggered.status == "triggered"
    assert triggered.human_handled is False
    acked = adapter.page_state("PDINC003")
    assert acked.status == "acknowledged"
    assert acked.human_handled is True
    reassigned = adapter.page_state("PDINC004")
    assert reassigned.status == "reassigned"
    assert reassigned.human_handled is True


def test_write_refused_when_read_only():
    http = FakePagerDutyHttp()
    adapter = _adapter(http, write_enabled=False)
    result = adapter.escalate("PDINC001", "needs a person")
    assert result.ok is False
    assert result.reason == "read_only"
    assert not any(call[0] == "PUT" for call in http.calls)


def test_human_handled_page_is_left_unchanged():
    http = FakePagerDutyHttp()
    adapter = _adapter(http, write_enabled=True)
    acked = adapter.resolve("PDINC003", "close")
    assert acked.changed is False
    assert acked.reason == "human_handled"
    reassigned = adapter.escalate("PDINC004", "escalate")
    assert reassigned.changed is False
    assert reassigned.reason == "human_handled"
    assert not any(call[0] == "PUT" for call in http.calls)
    gets = [call for call in http.calls if call[0] == "GET" and call[1].startswith("/incidents/")]
    assert gets, "page_state must be read before any write"


def test_adapter_contract_against_pagerduty_mock():
    adapter = PagerDutyAdapter(
        DEFAULT_TOKENS["pagerduty"],
        http=MockHttp(DEFAULT_TOKENS["pagerduty"]),
        service_id="PDSVC01",
        write_enabled=True,
    )
    probe = adapter.test_connection()
    assert probe.ok is True
    person = adapter.on_call()
    assert person is not None and person.id == "PDUSER1"
    state = adapter.page_state("PDINC001")
    assert state.status == "triggered"
    acked = adapter.page_state("PDINC003")
    assert acked.human_handled is True
    left = adapter.resolve("PDINC003", "should not change")
    assert left.reason == "human_handled"
    closed = adapter.resolve("PDINC001", "cache rebuilt")
    assert closed.changed is True
    assert adapter.page_state("PDINC001").status == "resolved"


def test_pages_route_to_cinipal_first_and_timeout_still_pages_person():
    store = MemoryStore()
    store_paging.upsert_connection(store, ORG, provider="pagerduty")
    store_paging.set_live_enabled(store, ORG, True)
    adapter = _adapter()
    held = route_incoming_page(
        adapter, "PDINC001", store=store, org_id=ORG, filter_level="handle_pages",
        timeout=timedelta(minutes=15),
    )
    assert held.action == "hold"
    assert held.paged_person is False
    assert held.timeout_fallback is True
    hold = store_paging.get_hold(store, ORG, "PDINC001")
    assert hold is not None and hold["decision"] is None
    timed_out = on_paging_timeout(adapter, "PDINC001", store=store, org_id=ORG)
    assert timed_out.paged_person is True
    assert timed_out.reason == "paging_tool_timeout"
    assert store_paging.get_hold(store, ORG, "PDINC001")["decision"] == "timeout"


def test_investigate_filter_leaves_rotation_unchanged():
    store = MemoryStore()
    store_paging.upsert_connection(store, ORG, provider="pagerduty")
    result = route_incoming_page(_adapter(), "PDINC001", store=store, org_id=ORG, filter_level="investigate")
    assert result.action == "pass_through"
    assert result.paged_person is True
    assert store_paging.get_hold(store, ORG, "PDINC001") is None


def test_digest_window_schedule_and_channel_cap():
    now = datetime(2026, 12, 26, 17, 0, tzinfo=timezone.utc)  # 09:00 Pacific
    start, end = digest_window(now)
    assert end - start == timedelta(hours=24)
    assert digest_is_due(now, None) is True
    earlier = datetime(2026, 12, 26, 16, 59, tzinfo=timezone.utc)
    assert digest_is_due(earlier, None) is False
    assert digest_is_due(now, now) is False
    next_day = now + timedelta(days=1)
    assert digest_is_due(next_day, now) is True

    store = MemoryStore()
    store_paging.upsert_connection(store, ORG, provider="pagerduty", on_call_channel="C-ONCALL")
    store_paging.record_test(store, ORG, ok=True)
    channels = [f"C{i}" for i in range(10)]
    store_paging.set_digest_channels(store, ORG, channels)
    with pytest.raises(store_paging.DigestChannelLimitError):
        store_paging.set_digest_channels(store, ORG, channels + ["C10"])

    posted: list[tuple[str, str]] = []

    def post(channel, msg):
        posted.append((channel, msg[0]))

    result = send_digest(store, ORG, _adapter(), post, now=now, force=True)
    assert result["sent"] is True
    assert result["recipient"]["id"] == "PDUSER1"
    assert posted[0][0] == "C-ONCALL"
    assert {channel for channel, _ in posted} == {"C-ONCALL", *channels}
    assert "previous 24 hours" in posted[0][1]
    assert "Alex Chen" in posted[0][1]


def test_setup_connection_failure_stops_and_success_creates_investigate_only():
    store = MemoryStore()
    alert_store, conn = _alert_store()
    failing = FakePagerDutyHttp()
    failing.fail_services = True
    with pytest.raises(SetupError):
        run_setup(
            _adapter(failing),
            store=store,
            org_id=ORG,
            filter_store=alert_store,
            alert_connection_id=conn.id,
        )
    assert alert_store.list_filters(ORG, conn.id) == []
    assert store_paging.get_connection(store, ORG)["status"] == "unhealthy"

    result = run_setup(
        _adapter(),
        store=store,
        org_id=ORG,
        filter_store=alert_store,
        alert_connection_id=conn.id,
        actor_id=None,
    )
    filters = alert_store.list_filters(ORG, conn.id)
    assert len(filters) == 1
    assert filters[0].level == "investigate"
    assert all(row.level != "handle_pages" for row in filters)
    assert result["filter"].level == "investigate"
    assert store_paging.get_connection(store, ORG)["status"] == "healthy"
    assert store_paging.get_connection(store, ORG)["live_enabled"] is False
    assert store_paging.get_connection(store, ORG)["write_enabled"] is False


def test_write_requires_write_access_and_enabled_policy():
    store = MemoryStore()
    store_paging.upsert_connection(store, ORG, provider="pagerduty")
    adapter = _adapter(write_enabled=True)
    with pytest.raises(PagingWriteRefused, match="live_writes_disabled"):
        guarded_write(adapter, "PDINC001", "escalate", "go", store=store, org_id=ORG)

    store_paging.set_live_enabled(store, ORG, True)
    with pytest.raises(PagingWriteRefused, match="connection_write_disabled"):
        guarded_write(adapter, "PDINC001", "escalate", "go", store=store, org_id=ORG)

    store_paging.set_write_enabled(store, ORG, True)
    with pytest.raises(PagingWriteRefused, match="org_write_disabled"):
        guarded_write(adapter, "PDINC001", "escalate", "go", store=store, org_id=ORG)

    write_access.set_write_access(store, ORG, True, actor_id="admin")
    with pytest.raises(PagingWriteRefused, match="action_not_allowlisted"):
        guarded_write(adapter, "PDINC001", "escalate", "go", store=store, org_id=ORG)

    write_access.set_action_allowed(store, ORG, "pagerduty_escalate", True, actor_id="admin")
    result = guarded_write(adapter, "PDINC001", "escalate", "go", store=store, org_id=ORG)
    assert result.changed is True

    read_only = _adapter(write_enabled=False)
    with pytest.raises(PagingWriteRefused, match="read_only"):
        guarded_write(read_only, "PDINC001", "resolve", "close", store=store, org_id=ORG)


def test_human_handled_guarded_write_does_not_change_page():
    store = MemoryStore()
    store_paging.upsert_connection(store, ORG, provider="pagerduty")
    store_paging.set_live_enabled(store, ORG, True)
    store_paging.set_write_enabled(store, ORG, True)
    write_access.set_write_access(store, ORG, True, actor_id="admin")
    write_access.set_action_allowed(store, ORG, "pagerduty_resolve", True, actor_id="admin")
    http = FakePagerDutyHttp()
    result = guarded_write(_adapter(http, write_enabled=True), "PDINC003", "resolve", "close", store=store, org_id=ORG)
    assert result.reason == "human_handled"
    assert result.changed is False
    assert http.incidents["PDINC003"]["status"] == "acknowledged"


def test_paging_connections_migration_has_required_columns():
    from pathlib import Path

    sql = (Path(__file__).resolve().parent.parent / "db" / "migrations" / "0808_paging_connections.sql").read_text()
    lowered = sql.lower()
    for column in ("org_id", "provider", "write_enabled", "token_ref", "status", "last_test_at"):
        assert column in lowered
    assert "org_id uuid not null" in lowered


@pytest.mark.parametrize("approved,late,lose_reply", [
    (True, False, False), (False, False, False), (True, True, False), (True, False, True),
])
def test_live_paging_close_requires_m03_approval_before_timeout(approved, late, lose_reply, approvers, monkeypatch):
    from unittest.mock import MagicMock

    from app import approvals
    from app.actor import ActorResult
    from app.eventlog import EventLog
    from app.flow import Flow
    from app.paging.decisions import dispatch_approved_close, recommend
    from app.store import investigations, ledger, proposals

    stamp = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
    clock = [stamp]
    store = MemoryStore()
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    http = FakePagerDutyHttp()
    if lose_reply:
        original_request = http.request

        def request(method, path, **kwargs):
            response = original_request(method, path, **kwargs)
            if method == "PUT":
                raise OSError("Lost provider response")
            return response

        monkeypatch.setattr(http, "request", request)
    adapter = _adapter(http, write_enabled=True)
    store_paging.upsert_connection(store, ORG, provider="pagerduty")
    store_paging.set_live_enabled(store, ORG, True)
    store_paging.set_write_enabled(store, ORG, True)
    write_access.set_write_access(store, ORG, True, actor_id="admin")
    write_access.set_action_allowed(store, ORG, "pagerduty_resolve", True, actor_id="admin")
    page = "PDINC001"
    route_incoming_page(adapter, page, store=store, org_id=ORG, filter_level="handle_pages", now=stamp)
    evidence = ledger.add_evidence(
        store, ORG, inv["id"], source="prometheus", tool="prom_query_range", query_text="up",
        range_start=stamp, range_end=stamp, result_hash="test-result", result={"kind": "metric"},
    )
    row = recommend(
        store, ORG, inv["id"], alert_id="alert-1", page_id=page, fired_at=stamp, channel_id="C1",
        recommendation={"outcome": "close", "reason": "Recovery confirmed", "evidence_ids": [evidence["id"]]},
        clock=lambda: clock[0],
    )
    proposal = row["approval_request_id"]
    assert proposal and row["decision"] == "none"
    assert dispatch_approved_close(adapter, store, ORG, proposal, clock=lambda: clock[0]) is None
    if late:
        clock[0] += timedelta(minutes=31)
    if approved:
        slack = MagicMock()
        slack.chat_postMessage.return_value = {"ts": "2.0"}
        flow = Flow(slack, "UBOT", "BBOT", EventLog(store=store, org_id=ORG), store=store,
                    org_id=ORG, paging_adapter=adapter, clock=lambda: clock[0])
        actor = approvals.Actor("admin", ActorResult(
            mapped=True, is_bot=False, user_id="admin", org_id=ORG, role="admin", can_approve=True,
        ), "Admin")
        outcome = approvals.approve(proposal, actor, "web", flow=flow, background=False)
        assert outcome.state == ("refused" if late else "approved")
    if not approved or late:
        clock[0] = stamp + timedelta(minutes=31)
        assert on_paging_timeout(adapter, page, store=store, org_id=ORG, now=clock[0]).paged_person
    writes = [call for call in http.calls if call[0] == "PUT"]
    assert len(writes) == int(approved and not late)
    if writes:
        assert proposals.get_proposal(store, ORG, proposal)["state"] == "executed"
        assert dispatch_approved_close(adapter, store, ORG, proposal, clock=lambda: clock[0]) is None
