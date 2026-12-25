"""Unit tests for M01-03: per-call retry and timeout policies for model and tool calls."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from connector.app import calls
from connector.app import flow as flow_mod
from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    investigations as store_investigations,
    workflows as store_workflows,
)


class _FakeSlack:
    def chat_postMessage(self, channel: str, text: str = "", blocks=None, thread_ts=None) -> dict:
        return {"ok": True, "ts": "1000.1"}

    def chat_update(self, channel: str, ts: str, text: str = "", blocks=None) -> dict:
        return {"ok": True, "ts": ts}


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


# ---------- 1. Policy selection & config defaults ----------


def test_default_policies_match_baseline_when_no_env_set():
    policies = calls.named_policies(env={})
    assert set(policies.keys()) == {"model_turn", "tool_read", "tool_write"}

    model = policies["model_turn"]
    assert model.timeout_s == 300
    assert model.max_retries == 2
    assert model.backoff_s == (10, 30)
    assert model.max_timeout_retries == 1
    assert "rate_limit" in model.retry_on
    assert "timeout" in model.retry_on

    read = policies["tool_read"]
    assert read.timeout_s == 20
    assert read.max_retries == 1
    assert read.backoff_s == (1,)
    assert "timeout" in read.retry_on
    assert "rate_limit" in read.retry_on
    assert "server_error" in read.retry_on
    assert "connection_error" in read.retry_on

    write = policies["tool_write"]
    assert write.timeout_s == 20
    assert write.max_retries == 0
    assert write.backoff_s == ()
    assert write.retry_on == ()


def test_config_keys_override_policy_values_and_never_enable_write_retries():
    env = {
        "CALL_TIMEOUT_MODEL_S": "120",
        "CALL_TIMEOUT_TOOL_S": "7",
        "CALL_RETRIES_TOOL": "3",
    }
    model = calls.get_policy("model_turn", env=env)
    read = calls.get_policy("tool_read", env=env)
    write = calls.get_policy("tool_write", env=env)

    assert model.timeout_s == 120
    assert read.timeout_s == 7
    assert read.max_retries == 3
    assert read.backoff_s == (1, 2, 4)
    assert write.timeout_s == 7
    assert write.max_retries == 0
    assert write.retry_on == ()


def test_model_turn_falls_back_to_agent_turn_timeout():
    p = calls.get_policy("model_turn", env={"AGENT_TURN_TIMEOUT": "180"})
    assert p.timeout_s == 180
    p2 = calls.get_policy("model_turn", env={"AGENT_TURN_TIMEOUT": "180", "CALL_TIMEOUT_MODEL_S": "90"})
    assert p2.timeout_s == 90


def test_unknown_policy_and_unsafe_tool_write_construction_rejected():
    with pytest.raises(ValueError, match="unknown call policy"):
        calls.get_policy("does_not_exist", env={})

    with pytest.raises(ValueError, match="tool_write"):
        calls.CallPolicy(20, 1, (1,), ("timeout",), call_kind="tool_write")


# ---------- 2. Backoff sequence, timeouts, and no-retry for writes ----------


def test_model_turn_429_retries_with_policy_backoff_and_caps_at_max_attempts():
    clock = _FakeClock()
    events: list[dict] = []
    seen: list[tuple[int, int | float]] = []

    def fake_call(attempt: int, timeout_s: int | float) -> dict:
        seen.append((attempt, timeout_s))
        return {"ok": False, "error": "HTTP 429 Too Many Requests"}

    policy = calls.get_policy("model_turn", env={})
    res = calls.run_with_policy(policy, fake_call, on_attempt=events.append, sleep=clock.sleep)

    assert res["ok"] is False
    assert len(seen) == policy.max_retries + 1 == 3
    assert [t for _, t in seen] == [300, 300, 300]
    assert clock.sleeps == [10.0, 30.0]
    assert [e["attempt"] for e in events] == [1, 2, 3]
    assert all(e["call_kind"] == "model_turn" and e["timeout_s"] == 300 for e in events)


def test_model_turn_timeout_retries_once_with_backoff():
    clock = _FakeClock()
    events: list[dict] = []
    attempts = 0

    def fake_call(attempt: int, timeout_s: int | float) -> dict:
        nonlocal attempts
        attempts += 1
        return {"ok": False, "timed_out": True, "error": f"the agent turn took longer than {timeout_s} seconds"}

    policy = calls.get_policy("model_turn", env={})
    res = calls.run_with_policy(policy, fake_call, on_attempt=events.append, sleep=clock.sleep)

    assert res["ok"] is False
    assert attempts == 2
    assert clock.sleeps == [10.0]
    assert [e["attempt"] for e in events] == [1, 2]
    assert events[0]["will_retry"] is True
    assert events[1]["will_retry"] is False


def test_tool_read_timeout_retries_once_with_own_timeout():
    clock = _FakeClock()
    events: list[dict] = []
    seen_timeouts: list[int | float] = []

    def fake_tool(attempt: int, timeout_s: int | float) -> dict:
        seen_timeouts.append(timeout_s)
        if attempt == 1:
            raise TimeoutError("Loki query timed out")
        return {"ok": True, "rows": 3}

    policy = calls.get_policy("tool_read", env={"CALL_TIMEOUT_TOOL_S": "12", "CALL_RETRIES_TOOL": "1"})
    res = calls.run_with_policy(policy, fake_tool, on_attempt=events.append, sleep=clock.sleep)

    assert res == {"ok": True, "rows": 3}
    assert seen_timeouts == [12, 12]
    assert clock.sleeps == [1.0]
    assert len(events) == 2
    assert events[0]["call_kind"] == "tool_read"
    assert events[0]["attempt"] == 1
    assert events[0]["timeout_s"] == 12
    assert events[0]["ok"] is False
    assert events[1]["attempt"] == 2
    assert events[1]["ok"] is True


def test_tool_write_is_never_retried_on_error_or_timeout():
    clock = _FakeClock()
    events: list[dict] = []
    calls_count = 0

    def fake_write(attempt: int, timeout_s: int | float) -> dict:
        nonlocal calls_count
        calls_count += 1
        return {"ok": False, "timed_out": True, "error": "HTTP 429 rate limit"}

    policy = calls.get_policy("tool_write", env={"CALL_RETRIES_TOOL": "5"})
    res = calls.run_with_policy(policy, fake_write, on_attempt=events.append, sleep=clock.sleep)

    assert res["ok"] is False
    assert calls_count == 1
    assert clock.sleeps == []
    assert len(events) == 1
    assert events[0]["call_kind"] == "tool_write"
    assert events[0]["will_retry"] is False

    # Also verify exception path on tool_write never retries.
    exc_calls = 0

    def failing_write(attempt: int, timeout_s: int | float):
        nonlocal exc_calls
        exc_calls += 1
        raise TimeoutError("write timed out")

    with pytest.raises(TimeoutError):
        calls.run_with_policy(policy, failing_write, sleep=clock.sleep)
    assert exc_calls == 1
    assert clock.sleeps == []


# ---------- 3. Redaction of error text in attempt events ----------


def test_attempt_event_redacts_secrets_in_error_text():
    clock = _FakeClock()
    events: list[dict] = []
    secret_tok = "sk-ant-api03-supersecret1234567890"
    slack_tok = "xoxb-1234567890-abcdefghijkl"

    def fake_call(attempt: int, timeout_s: int | float) -> dict:
        if attempt == 1:
            return {"ok": False, "error": f"HTTP 429 for {secret_tok} and {slack_tok}"}
        return {"ok": True}

    policy = calls.get_policy("model_turn", env={})
    res = calls.run_with_policy(policy, fake_call, on_attempt=events.append, sleep=clock.sleep)

    assert res["ok"] is True
    assert len(events) == 2
    assert secret_tok not in events[0]["error"]
    assert slack_tok not in events[0]["error"]
    assert "[redacted]" in events[0]["error"]


# ---------- 4. Connector integration: per-attempt step_runs & events ----------


def test_flow_model_turn_429_creates_step_run_per_attempt_and_emits_redacted_events():
    store = MemoryStore()
    events = EventLog(store=store)
    clock = _FakeClock()
    flow = Flow(_FakeSlack(), "U_BOT", "B_BOT", events, store=store, sleep=clock.sleep)
    inv = store_investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, "C_RETRY_1", "")
    inv_id = inv["id"]

    secret_tok = "sk-ant-secret9876543210abcdef"
    seen_timeouts: list[int | float] = []
    attempt_num = 0

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout):
        nonlocal attempt_num
        attempt_num += 1
        seen_timeouts.append(timeout)
        if attempt_num < 3:
            return {"type": "cinipal_result", "ok": False, "error": f"HTTP 429 rate limit ({secret_tok})"}
        return {"type": "cinipal_result", "ok": True, "session_id": "sess-ok-3"}

    with patch.object(flow_mod, "run_turn", side_effect=fake_run_turn):
        res = flow.submit_agent(
            "C_RETRY_1",
            "investigate",
            lambda: {"turn": "investigate"},
            lambda o, n: None,
            investigation_id=inv_id,
        ).result()

    assert res["ok"] is True
    assert attempt_num == 3
    assert seen_timeouts == [300, 300, 300]
    assert clock.sleeps == [10.0, 30.0]

    step_runs = store_workflows.list_step_runs(store, DEFAULT_ORG_ID, investigation_id=inv_id)
    assert len(step_runs) == 3
    assert [r["attempt"] for r in step_runs] == [1, 2, 3]
    assert step_runs[-1]["status"] == "done"

    ev_list = events.get("C_RETRY_1")
    attempt_events = [e for e in ev_list if e["type"] == "call_attempt"]
    retry_events = [e for e in ev_list if e["type"] == "agent_retry"]
    assert len(attempt_events) == 3
    assert len(retry_events) == 2
    assert [e["data"]["attempt"] for e in attempt_events] == [1, 2, 3]
    assert all(e["data"]["call_kind"] == "model_turn" for e in attempt_events)
    assert all(e["data"]["timeout_s"] == 300 for e in attempt_events)
    for ev in attempt_events + retry_events:
        assert secret_tok not in str(ev["data"].get("error", ""))
    assert "[redacted]" in attempt_events[0]["data"]["error"]
    assert "[redacted]" in retry_events[0]["data"]["error"]


def test_flow_model_turn_429_exhausted_caps_at_max_retries_plus_one():
    store = MemoryStore()
    events = EventLog(store=store)
    clock = _FakeClock()
    flow = Flow(_FakeSlack(), "U_BOT", "B_BOT", events, store=store, sleep=clock.sleep)
    inv = store_investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, "C_RETRY_2", "")
    inv_id = inv["id"]

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout):
        return {"type": "cinipal_result", "ok": False, "error": "429 Too Many Requests"}

    with patch.object(flow_mod, "run_turn", side_effect=fake_run_turn):
        res = flow.submit_agent(
            "C_RETRY_2",
            "investigate",
            lambda: {"turn": "investigate"},
            lambda o, n: None,
            investigation_id=inv_id,
        ).result()

    assert res["ok"] is False
    assert clock.sleeps == [10.0, 30.0]
    step_runs = store_workflows.list_step_runs(store, DEFAULT_ORG_ID, investigation_id=inv_id)
    assert len(step_runs) == 3
    assert [r["attempt"] for r in step_runs] == [1, 2, 3]
    assert step_runs[-1]["status"] == "failed"
