"""Unit tests for M17-10: Sandbox stop, sub-agent cancellation, and standby/resume."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from connector.app.agent import container_name, docker_command
from connector.app.sandbox import (
    SandboxManager,
    sandbox_volume_name,
    subagent_container_name,
)
from connector.app.store import DEFAULT_ORG_ID, MemoryStore
from connector.app.store import audit as store_audit


class FakeDocker:
    """In-memory fake Docker client recording kill/remove/network calls."""

    def __init__(self, running: list[str] | None = None) -> None:
        self.running: list[str] = list(running or [])
        self.killed: list[str] = []
        self.removed_containers: list[str] = []
        self.removed_networks: list[str] = []
        self.removed_volumes: list[str] = []

    def kill(self, container: str) -> None:
        self.killed.append(container)

    def remove_container(self, container: str) -> None:
        self.removed_containers.append(container)
        if container in self.running:
            self.running.remove(container)

    def list_containers(self, prefix: str) -> list[str]:
        return [c for c in self.running if c.startswith(prefix)]

    def remove_network(self, network: str) -> None:
        self.removed_networks.append(network)


class FakeEventLog:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, channel: str, event_type: str, **fields) -> None:
        self.rows.append({"channel": channel, "type": event_type, **fields})

    def get(self, channel: str | None = None) -> list[dict]:
        if channel is None:
            return list(self.rows)
        return [r for r in self.rows if r["channel"] == channel]


class FakeClock:
    def __init__(self, start: float = 1_000_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# ---------------------------------------------------------------------------
# REQ-DEP-206: Stop kills container, propagates to sub-agents, releases sandbox
# ---------------------------------------------------------------------------


def test_stop_kills_inflight_container_and_records_stopped_by_user_and_audit():
    cname = container_name("C-INC-1", "investigate", 1)
    docker = FakeDocker(running=[cname])
    events = FakeEventLog()
    store = MemoryStore()
    mgr = SandboxManager(docker=docker, events=events, store=store, org_id=DEFAULT_ORG_ID)
    mgr.register_turn("C-INC-1", cname, session_id="sess-001", owner_id="U-OWNER")

    res = mgr.stop_investigation("C-INC-1", actor_id="U-OWNER")

    assert res["ok"] is True
    assert res["end_reason"] == "stopped_by_user"
    assert docker.killed == [cname]
    assert docker.removed_containers == [cname]

    types = [r["type"] for r in events.get("C-INC-1")]
    assert types == ["stop_requested", "ended"]
    assert events.get("C-INC-1")[-1]["end_reason"] == "stopped_by_user"
    assert events.get("C-INC-1")[-1]["actor_id"] == "U-OWNER"

    audit_rows = store_audit.list_audit_events(store, DEFAULT_ORG_ID)
    assert [r["activity_type"] for r in audit_rows] == ["stop_requested", "ended"]
    assert audit_rows[-1]["actor_id"] == "U-OWNER"
    assert audit_rows[-1]["payload"]["end_reason"] == "stopped_by_user"


def test_stop_propagates_to_three_subagent_containers():
    parent = container_name("C-INC-2", "investigate", 1)
    subs = [subagent_container_name(parent, i) for i in (1, 2, 3)]
    docker = FakeDocker(running=[parent, *subs])
    events = FakeEventLog()
    mgr = SandboxManager(docker=docker, events=events)
    mgr.register_turn("C-INC-2", parent, session_id="sess-002", owner_id="U-OWNER")

    res = mgr.stop_investigation("C-INC-2", actor_id="U-OWNER")

    assert res["killed_containers"] == [parent, *subs]
    assert docker.killed == [parent, *subs]
    assert docker.removed_containers == [parent, *subs]
    assert events.get("C-INC-2")[-1]["killed_containers"] == 4


def test_stop_keeps_the_active_container_until_the_runner_confirms_removal(monkeypatch):
    parent = container_name("C-RETRY", "investigate", 1)
    docker = FakeDocker(running=[parent])
    manager = SandboxManager(docker=docker, events=FakeEventLog())
    state = manager.register_turn("C-RETRY", parent, owner_id="U-OWNER")

    def unavailable(_container):
        raise RuntimeError("Runner unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(docker, "remove_container", unavailable)
        with pytest.raises(RuntimeError, match="Runner unavailable"):
            manager.stop_investigation("C-RETRY", actor_id="U-OWNER")
    assert state.active_container == parent
    assert manager.stop_investigation("C-RETRY", actor_id="U-OWNER")["ok"]


def test_stop_releases_container_and_network_while_preserving_volume_and_closing_transcript():
    parent = container_name("C-INC-3", "investigate", 1)
    docker = FakeDocker(running=[parent])
    events = FakeEventLog()
    mgr = SandboxManager(docker=docker, events=events)
    mgr.register_turn(
        "C-INC-3",
        parent,
        session_id="sess-003",
        owner_id="U-OWNER",
        sandbox_network="cinipal-sandbox-C-INC-3",
    )

    res = mgr.stop_investigation("C-INC-3", actor_id="U-OWNER")

    assert res["network_removed"] is True
    assert docker.removed_networks == ["cinipal-sandbox-C-INC-3"]
    assert docker.removed_containers == [parent]
    assert docker.removed_volumes == []
    assert res["volume_preserved"] == "cinipal-agent-state-C-INC-3"
    assert mgr.get("C-INC-3").status == "ended"
    assert events.get("C-INC-3")[-1]["type"] == "ended"


# ---------------------------------------------------------------------------
# REQ-DEP-180: Session volume persists across restarts & resumes after standby
# ---------------------------------------------------------------------------


def test_session_volume_name_matches_agent_and_survives_connector_restart():
    inv_id = "C-INC-4"
    cmd = docker_command(inv_id, "investigate", container_name(inv_id, "investigate", 1))
    assert f"{sandbox_volume_name(inv_id)}:/state" in cmd

    events = FakeEventLog()
    events.add(inv_id, "agent_finished", session_id="sess-persisted-42", ok=True)

    # Simulate connector restart: brand-new SandboxManager with empty in-memory dict.
    restarted_mgr = SandboxManager(docker=FakeDocker(), events=events)
    resumed = restarted_mgr.resume(inv_id)

    assert resumed["volume"] == f"cinipal-agent-state-{inv_id}"
    assert resumed["session_id"] == "sess-persisted-42"
    assert restarted_mgr.get(inv_id).status == "active"


def test_standby_after_idle_period_detaches_and_resumes_same_session_id():
    clock = FakeClock(start=5000.0)
    cname = container_name("C-INC-5", "investigate", 1)
    docker = FakeDocker(running=[cname])
    events = FakeEventLog()
    mgr = SandboxManager(docker=docker, events=events, clock=clock, standby_seconds=1800)
    mgr.register_turn("C-INC-5", cname, session_id="sess-standby-99", owner_id="U-OWNER")

    # Still active before 30 min idle
    clock.advance(1799)
    assert mgr.check_standby("C-INC-5") is False
    assert docker.removed_containers == []

    # Past 30 min idle -> detaches container, keeps volume and session_id
    clock.advance(2)
    assert mgr.check_standby("C-INC-5") is True
    assert docker.removed_containers == [cname]
    assert docker.removed_volumes == []
    assert mgr.get("C-INC-5").status == "standby"

    # Follow-up resumes exact same session_id on the same persistent volume
    resumed = mgr.resume("C-INC-5")
    assert resumed["resumed_from"] == "standby"
    assert resumed["session_id"] == "sess-standby-99"
    assert resumed["volume"] == "cinipal-agent-state-C-INC-5"
    assert mgr.get("C-INC-5").status == "active"


# ---------------------------------------------------------------------------
# Authorization (M15-02 compatible): unauthorized user cannot stop
# ---------------------------------------------------------------------------


def test_unauthorized_user_is_refused_and_container_keeps_running():
    cname = container_name("C-INC-6", "investigate", 1)
    docker = FakeDocker(running=[cname])
    events = FakeEventLog()
    mgr = SandboxManager(docker=docker, events=events)
    mgr.register_turn("C-INC-6", cname, session_id="sess-006", owner_id="U-OWNER")

    with pytest.raises(PermissionError):
        mgr.stop_investigation("C-INC-6", actor_id="U-OTHER", actor_role="member")

    assert docker.killed == []
    assert docker.removed_containers == []
    assert events.get("C-INC-6") == []

    # Admin override succeeds
    res = mgr.stop_investigation("C-INC-6", actor_id="U-ADMIN", actor_role="admin")
    assert res["ok"] is True
    assert docker.killed == [cname]


def test_http_stop_endpoint_returns_403_for_unauthorized_and_200_for_owner():
    cname = container_name("C-INC-7", "investigate", 1)
    docker = FakeDocker(running=[cname])
    mgr = SandboxManager(docker=docker, events=FakeEventLog())
    mgr.register_turn("C-INC-7", cname, session_id="sess-007", owner_id="U-OWNER")

    api = FastAPI()

    @api.post("/investigations/{investigation_id}/stop")
    def stop_route(investigation_id: str, payload: dict):
        try:
            return mgr.stop_investigation(
                investigation_id,
                actor_id=payload.get("actor_id", ""),
                actor_role=payload.get("actor_role"),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    client = TestClient(api)
    assert client.post("/investigations/C-INC-7/stop", json={"actor_id": "U-INTRUDER"}).status_code == 403
    ok_resp = client.post("/investigations/C-INC-7/stop", json={"actor_id": "U-OWNER"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["end_reason"] == "stopped_by_user"
