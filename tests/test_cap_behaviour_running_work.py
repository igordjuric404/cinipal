"""Unit and regression tests for M12-07 cap behaviour for running work and paging."""

from __future__ import annotations

import ast
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from app import flow as flow_mod
from app import limits
from app.eventlog import EventLog
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    alerts,
    events,
    investigations,
    ledger,
    sessions,
    write_access,
)
from app.store import limits as store_limits

REPO_ROOT = Path(__file__).resolve().parents[1]


class _FakeSlack:
    def __init__(self, channel_names: dict[str, str] | None = None):
        self.channel_names = channel_names or {}
        self.posts: list[dict] = []
        self.updates: list[dict] = []
        self.ephemerals: list[dict] = []
        self.joined: list[str] = []
        self._seq = 0

    def conversations_join(self, channel: str):
        self.joined.append(channel)
        return {"ok": True}

    def conversations_info(self, channel: str):
        return {"channel": {"id": channel, "name": self.channel_names.get(channel, "inc-0001-alert")}}

    def conversations_history(self, channel: str, limit: int = 50):
        return {"messages": [{"text": "StalePrices alert firing", "user": "U_ALERT"}]}

    def users_info(self, user: str):
        return {"user": {"id": user, "is_bot": False, "name": "alice", "profile": {"email": "alice@example.com"}}}

    def chat_postMessage(self, **kwargs):
        self._seq += 1
        self.posts.append(kwargs)
        return {"ts": f"1000.{self._seq}"}

    def chat_update(self, **kwargs):
        self.updates.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}


class _RaisingStore:
    is_memory = False

    def connection(self):
        raise RuntimeError("database connection refused")


class _FakePagingAdapter:
    name = "fake_pagerduty"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def escalate(self, page_id: str, reason: str) -> dict:
        self.calls.append((page_id, reason))
        return {"ok": True, "page_id": page_id, "reason": reason}


def _make_flow(store, slack=None, limit_store=None, paging_adapter=None, tmp_path=None):
    client = slack or _FakeSlack()
    log_path = str(tmp_path / "events.jsonl") if tmp_path else "/tmp/test-m12-07-events.jsonl"
    ev = EventLog(log_path, store=store, org_id=DEFAULT_ORG_ID)
    return flow_mod.Flow(
        client,
        "UBOT",
        "BBOT",
        ev,
        store=store,
        org_id=DEFAULT_ORG_ID,
        limit_store=limit_store,
        paging_adapter=paging_adapter,
    )


def _ok_investigate_result(*_args, **_kwargs):
    return {
        "type": "cinipal_result",
        "ok": True,
        "session_id": "sess-running-1",
        "result": {
            "root_cause": {
                "summary": "Cache expired",
                "component": "orders-sync",
                "trigger_component": "orders-sync",
            },
            "evidence": [],
            "fix": {"action": "none", "target": "orders-sync", "reason": "test"},
        },
    }


def _ok_ask_result(*_args, **_kwargs):
    return {
        "type": "cinipal_result",
        "ok": True,
        "session_id": "sess-ask-1",
        "result": {"answer": "Cache is recovering.", "evidence": []},
    }


# ---------- AC 1: Running work is never stopped when a limit changes to 0 ----------


def test_setting_limit_to_zero_mid_run_lets_running_turn_finish_without_signal(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 2)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "month", 10)
    slack = _FakeSlack({
        "C_RUN_1": "inc-0101-stale",
        "C_RUN_2": "inc-0102-stale",
    })
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)

    started = threading.Event()
    allow_finish = threading.Event()
    signals_received: list[str] = []
    completed: list[str] = []

    def fake_runner(incident_id, turn, input_obj, on_line, name, timeout=300):
        started.set()
        if not allow_finish.wait(timeout=5.0):
            signals_received.append("timeout_wait")
        completed.append(incident_id)
        return _ok_investigate_result()

    with patch("app.flow.run_turn", side_effect=fake_runner) as mock_run:
        worker = threading.Thread(target=flow.run_incident, args=("C_RUN_1", "inc-0101-stale"), daemon=True)
        worker.start()
        assert started.wait(timeout=5.0), "fake runner did not start"

        # Drop both day and month org auto limits to 0 while the turn is running.
        store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0)
        store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "month", 0)
        time.sleep(0.05)

        assert worker.is_alive(), "running turn should still be waiting for completion"
        assert signals_received == []

        allow_finish.set()
        worker.join(timeout=5.0)
        assert not worker.is_alive()

        # The running investigation finished cleanly without interruption.
        assert completed == ["C_RUN_1"]
        assert signals_received == []
        rc_events = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_RUN_1", event_type="root_cause_posted")
        assert len(rc_events) == 1
        inv1 = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_RUN_1", "")
        assert inv1 is not None
        latest_sess = sessions.get_latest_session(store, DEFAULT_ORG_ID, inv1["id"])
        assert latest_sess is not None
        assert latest_sess["status"] == "idle"

        # A subsequent new alert started after the limit became 0 is refused and escalated,
        # never starting a second container.
        flow.run_incident("C_RUN_2", "inc-0102-stale")
        assert mock_run.call_count == 1
        esc_events = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_RUN_2", event_type="escalation_triggered")
        assert len(esc_events) == 1
        assert esc_events[0]["data"]["reason"] == limits.ESCALATE_REASON_LIMIT_REACHED


# ---------- AC 2: Follow-up asks and reads succeed when owner's limit is exhausted ----------


def test_followup_ask_skips_check_before_start_and_reads_succeed_when_limit_exhausted(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 1)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "U_ALICE", "human", "day", 1)
    slack = _FakeSlack({"C_FOLLOW_1": "inc-0201-ask"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.sessions["C_FOLLOW_1"] = "sess-existing-1"
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_ask_result) as mock_run:
        # First mention consumes U_ALICE's only human unit (1/1).
        flow.on_mention(
            {"channel": "C_FOLLOW_1", "ts": "3001.1", "user": "U_ALICE", "text": "<@UBOT> initial question"},
            "slack",
        )
        assert mock_run.call_count == 1

        # Also lower the limit to 0 to make exhaustion unambiguous.
        store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "U_ALICE", "human", "day", 0)
        store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 0)

        # Follow-up in the same thread must NOT even call check_before_start.
        with patch("app.limits.check_before_start", wraps=limits.check_before_start) as spy_check:
            flow.on_mention(
                {
                    "channel": "C_FOLLOW_1",
                    "ts": "3001.2",
                    "thread_ts": "3001.1",
                    "user": "U_ALICE",
                    "text": "<@UBOT> follow-up question",
                },
                "slack",
            )
            assert spy_check.call_count == 0

            # Reading past investigations, ledger entries, and events succeeds and never calls check_before_start.
            inv = investigations.get_by_slack_thread(store, DEFAULT_ORG_ID, "C_FOLLOW_1", "3001.1")
            assert inv is not None
            fetched = investigations.get_investigation(store, DEFAULT_ORG_ID, inv["id"])
            assert fetched is not None
            assert fetched["id"] == inv["id"]
            listed = investigations.list_investigations(store, DEFAULT_ORG_ID)
            assert any(item["id"] == inv["id"] for item in listed)
            entries = ledger.list_ledger_entries(store, DEFAULT_ORG_ID, inv["id"])
            assert len(entries) >= 1
            ev_rows = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FOLLOW_1")
            assert len(ev_rows) >= 1
            assert len(flow.events.get("C_FOLLOW_1")) >= 1
            assert spy_check.call_count == 0

    assert mock_run.call_count == 2
    answered = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FOLLOW_1", event_type="ask_answered")
    assert len(answered) == 2
    assert events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FOLLOW_1", event_type="investigation_refused") == []


# ---------- AC 3: analysis_route over headroom states and alert escalation ----------


@pytest.mark.parametrize(
    ("limit_value", "used", "expected_action", "expected_reason"),
    [
        (None, 0, limits.ROUTE_ANALYZE, None),
        (None, 50, limits.ROUTE_ANALYZE, None),
        (5, 0, limits.ROUTE_ANALYZE, None),
        (5, 4, limits.ROUTE_ANALYZE, None),
        (5, 5, limits.ROUTE_ESCALATE, limits.ESCALATE_REASON_LIMIT_REACHED),
        (2, 5, limits.ROUTE_ESCALATE, limits.ESCALATE_REASON_LIMIT_REACHED),
        (0, 0, limits.ROUTE_ESCALATE, limits.ESCALATE_REASON_LIMIT_REACHED),
    ],
)
def test_analysis_route_over_auto_headroom_states(limit_value, used, expected_action, expected_reason):
    store = MemoryStore()
    at = datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)
    if limit_value is not None:
        store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", limit_value, at=at)
    if used:
        store_limits.increment_usage_counters(
            store,
            DEFAULT_ORG_ID,
            [("org", DEFAULT_ORG_ID)],
            "auto",
            at=at,
            amount=used,
        )

    # Via store/org_id trigger dict.
    route_from_store = limits.analysis_route(
        {"trigger_class": "auto", "org_id": DEFAULT_ORG_ID, "store": store, "at": at}
    )
    assert route_from_store.action == expected_action
    assert route_from_store.reason == expected_reason
    assert route_from_store.is_escalate == (expected_action == limits.ROUTE_ESCALATE)
    assert route_from_store.is_analyze == (expected_action == limits.ROUTE_ANALYZE)

    # Via HeadroomResult directly.
    hr = store_limits.has_headroom(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "auto", at=at)
    route_from_hr = limits.analysis_route(hr)
    assert route_from_hr.action == expected_action
    assert route_from_hr.reason == expected_reason


def test_analysis_route_fail_open_and_non_auto_classes():
    # Limit store unavailable -> fail open -> analyze.
    route_unavail = limits.analysis_route(
        {"trigger_class": "auto", "org_id": DEFAULT_ORG_ID, "store": _RaisingStore()}
    )
    assert route_unavail.is_analyze
    assert route_unavail.reason is None
    assert route_unavail.limit_result is not None
    assert route_unavail.limit_result.is_unavailable

    # Human refusal does not auto-escalate on-call paging.
    human_refusal = limits.LimitCheckResult.refuse(
        reason="member_limit_zero",
        scope="member",
        window="day",
        resets_at=datetime(2026, 12, 26, 0, 0, 0, tzinfo=timezone.utc),
        trigger_class="human",
        limit_value=0,
        used=0,
    )
    assert limits.analysis_route(human_refusal).is_analyze


def test_alert_at_auto_cap_skips_investigate_and_escalates_with_limit_reached(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 1)
    slack = _FakeSlack({
        "C_ALERT_1": "inc-0301-stale",
        "C_ALERT_2": "inc-0302-stale",
    })
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        # First alert uses the 1/1 auto headroom and runs investigate.
        flow.on_channel_created({"id": "C_ALERT_1", "name": "inc-0301-stale"})
        assert mock_run.call_count == 1

        # Second alert hits the auto cap: skips investigate turn, runs escalation with reason=limit_reached.
        flow.on_channel_created({"id": "C_ALERT_2", "name": "inc-0302-stale"})
        assert mock_run.call_count == 1

    esc = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_ALERT_2", event_type="escalation_triggered")
    assert len(esc) == 1
    assert esc[0]["data"]["reason"] == "limit_reached"
    assert esc[0]["data"]["adapter"] == "slack_stub"
    assert esc[0]["data"]["scope"] == "org"
    assert esc[0]["data"]["window"] == "day"

    refused = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_ALERT_2", event_type="investigation_refused")
    assert len(refused) == 1

    alert2_posts = [p for p in slack.posts if p["channel"] == "C_ALERT_2"]
    assert len(alert2_posts) == 1
    assert "limit_reached" in alert2_posts[0]["text"]
    assert "escalating" in alert2_posts[0]["text"].lower()
    assert alert2_posts[0]["blocks"][0]["block_id"] == "cinipal_limit_refused"


def test_alert_at_auto_cap_delegates_to_paging_adapter_when_configured(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0)
    connection_id = "f07fd78b-bedb-4267-9cb5-f39013d97853"
    alert = alerts.put_memory_alert(store, {
        "org_id": DEFAULT_ORG_ID, "connection_id": connection_id, "source_id": "alert",
        "fingerprint": "fp", "action": "fire", "alert_time": None,
    })
    investigations.create_investigation(
        store, DEFAULT_ORG_ID, slack_channel_id="C_ALERT_ADAPTER", thread_ts="", alert_record_id=alert["id"],
    )
    write_access.set_write_access(store, DEFAULT_ORG_ID, True, actor_id="admin")
    write_access.set_alert_write_enabled(store, DEFAULT_ORG_ID, connection_id, True, actor_id="admin")
    write_access.set_action_allowed(store, DEFAULT_ORG_ID, "page", True, actor_id="admin")
    slack = _FakeSlack({"C_ALERT_ADAPTER": "inc-0303-stale"})
    adapter = _FakePagingAdapter()
    flow = _make_flow(store, slack=slack, paging_adapter=adapter, tmp_path=tmp_path)
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        flow.on_channel_created({"id": "C_ALERT_ADAPTER", "name": "inc-0303-stale"})

    assert mock_run.call_count == 0
    assert adapter.calls == [("C_ALERT_ADAPTER", "limit_reached")]
    esc = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_ALERT_ADAPTER", event_type="escalation_triggered")
    assert len(esc) == 1
    assert esc[0]["data"]["reason"] == "limit_reached"
    assert esc[0]["data"]["adapter"] == "fake_pagerduty"


def test_alert_at_auto_cap_does_not_page_with_write_access_off(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0)
    slack = _FakeSlack({"C_ALERT_ADAPTER": "inc-0303-stale"})
    adapter = _FakePagingAdapter()
    flow = _make_flow(store, slack=slack, paging_adapter=adapter, tmp_path=tmp_path)
    flow.start = lambda target, *args: target(*args)

    flow.on_channel_created({"id": "C_ALERT_ADAPTER", "name": "inc-0303-stale"})

    assert adapter.calls == []
    assert any("Write access is off" in post["text"] for post in slack.posts)


# ---------- AC 4: Grep-based test: no limits module imports or calls abort_run, cancel, or kill ----------


def test_no_limits_module_imports_or_calls_abort_run_cancel_or_kill():
    forbidden = ("abort_run", "cancel", "kill")
    forbidden_re = re.compile(r"\b(" + "|".join(forbidden) + r")\b")

    limits_files = sorted(
        p
        for root in (REPO_ROOT / "connector", REPO_ROOT / "control")
        if root.exists()
        for p in root.rglob("*.py")
        if "limit" in p.stem.lower() and "tests" not in p.parts
    )
    assert len(limits_files) >= 3, f"expected limits modules, found: {limits_files}"

    for path in limits_files:
        source = path.read_text(encoding="utf-8")

        # 1. Grep-style token check across the file text.
        matches = forbidden_re.findall(source)
        assert not matches, f"forbidden token(s) {matches} found in {path.relative_to(REPO_ROOT)}"

        # 2. AST check for imports and calls.
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in forbidden, f"forbidden import {alias.name} in {path}"
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    assert alias.name not in forbidden, f"forbidden import {alias.name} in {path}"
            elif isinstance(node, ast.Call):
                fn = node.func
                if isinstance(fn, ast.Name):
                    assert fn.id not in forbidden, f"forbidden call {fn.id}() in {path}"
                elif isinstance(fn, ast.Attribute):
                    assert fn.attr not in forbidden, f"forbidden call .{fn.attr}() in {path}"
