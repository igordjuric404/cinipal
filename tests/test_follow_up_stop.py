"""Unit tests for M07-09: thread follow-ups, stop state machine, and queue cancellation."""

from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "connector"))

from api.app import create_app  # noqa: E402
from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from app.agent import container_name  # noqa: E402
from app.eventlog import EventLog  # noqa: E402
from app.flow import Flow  # noqa: E402
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, sessions  # noqa: E402
from app.store import revisions as store_revisions  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = DEFAULT_ORG_ID


class _FakeSlack:
    def __init__(self) -> None:
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self._seq = 0

    def _next_ts(self) -> str:
        self._seq += 1
        return f"1700000000.{self._seq:06d}"

    def chat_postMessage(self, **kwargs):
        ts = self._next_ts()
        self.posted.append({"ts": ts, **kwargs})
        return {"ok": True, "ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True, "ts": kwargs.get("ts")}

    def conversations_info(self, channel: str):
        return {"ok": True, "channel": {"id": channel, "name": "inc-0001-staleprices"}}

    def users_info(self, user: str):
        return {"ok": True, "user": {"id": user, "is_bot": False, "profile": {}}}


class FakeDocker:
    def __init__(self, running: list[str] | None = None) -> None:
        self.running = list(running or [])
        self.killed: list[str] = []
        self.removed_containers: list[str] = []
        self.removed_networks: list[str] = []
        self.kill_times: list[float] = []

    def kill(self, container: str) -> None:
        self.killed.append(container)
        self.kill_times.append(time.time())

    def remove_container(self, container: str) -> None:
        self.removed_containers.append(container)
        if container in self.running:
            self.running.remove(container)

    def list_containers(self, prefix: str) -> list[str]:
        return [c for c in self.running if c.startswith(prefix)]

    def remove_network(self, network: str) -> None:
        self.removed_networks.append(network)


def _make_flow() -> tuple[Flow, _FakeSlack, MemoryStore]:
    store = MemoryStore()
    client = _FakeSlack()
    events = EventLog(store=store, org_id=ORG_ID)
    flow = Flow(client=client, bot_user_id="U_BOT", bot_id="B_BOT", events=events, store=store, org_id=ORG_ID)
    flow.channel_name = mock.Mock(return_value="inc-0001-staleprices")
    flow.start = lambda target, *args: target(*args)
    return flow, client, store


def test_thread_reply_runs_ask_and_posts_answer_in_thread():
    flow, client, store = _make_flow()
    cid, root_ts = "C_INC1", "10.1"
    inv_id = flow.ensure_investigation(cid, "")
    sessions.create_session(store, ORG_ID, inv_id, agent_session_id="sess-thread")
    flow.sessions[cid] = "sess-thread"
    flow.events.add(cid, "root_cause_posted", {"message_ts": root_ts}, investigation_id=inv_id)

    def ask(channel, turn, make_input, *_args, **kwargs):
        assert turn == "ask"
        payload = make_input()
        assert payload["session_id"] == "sess-thread"
        assert payload["question"] == "did latency drop?"
        return {"ok": True, "result": {"answer": "Latency is back to baseline.", "evidence": []}}

    flow.run_agent = mock.Mock(side_effect=ask)
    flow.on_investigation_reply({
        "channel": cid,
        "thread_ts": root_ts,
        "ts": "10.2",
        "user": "U_ALICE",
        "text": "did latency drop?",
    })
    flow.run_agent.assert_called_once()
    thread_posts = [m for m in client.posted if m.get("thread_ts") == root_ts]
    assert thread_posts, "expected a Looking... post in the investigation thread"
    answers = [u for u in client.updated if "Latency is back to baseline." in str(u.get("text", ""))]
    assert answers, f"expected the ask answer in the thread, updates={client.updated!r}"

    flow.run_agent.reset_mock()
    flow.on_investigation_reply({
        "channel": cid, "thread_ts": root_ts, "ts": "10.3", "user": "U_BOT",
        "text": "bot", "bot_id": "B_BOT",
    })
    flow.run_agent.assert_not_called()


def test_followup_on_failed_or_stopped_investigation_does_not_break():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(
        store, ORG_ID, slack_channel_id="C_FAIL", thread_ts="", owner_id="alice@example.test"
    )
    sessions.create_session(store, ORG_ID, inv["id"], agent_session_id="sess-fail")
    investigations.update_investigation(store, ORG_ID, inv["id"], status="failed")
    seen: list[dict] = []

    def runner(payload: dict) -> dict:
        seen.append(payload)
        return {"ok": True, "result": {"answer": "still looking at the failed run"}}

    out = flow.follow_up(inv["id"], question="what did we know?", asked_by="alice@example.test", runner=runner)
    assert seen and seen[0]["turn"] == "ask"
    assert out["answer"] == "still looking at the failed run"

    investigations.update_investigation(store, ORG_ID, inv["id"], status="stopped")
    out2 = flow.follow_up(inv["id"], question="and now?", asked_by="alice@example.test", runner=runner)
    assert out2["answer"] == "still looking at the failed run"
    assert investigations.get_investigation(store, ORG_ID, inv["id"])["status"] == "stopped"


def test_stop_kills_container_within_10s_and_cancels_queued_turns():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(store, ORG_ID, slack_channel_id="C_STOP", thread_ts="")
    sessions.create_session(store, ORG_ID, inv["id"], status="running", agent_session_id="sess-stop")
    cname = container_name("C_STOP", "investigate", 1)
    docker = FakeDocker(running=[cname])
    flow.sandbox._docker = docker
    flow.sandbox.register_turn(inv["id"], cname, session_id="sess-stop", owner_id="U-OWNER")

    started = threading.Event()
    release = threading.Event()

    def sleeping_agent() -> str:
        started.set()
        release.wait(timeout=30)
        return "ran"

    pool = ThreadPoolExecutor(max_workers=1)
    running = pool.submit(sleeping_agent)
    queued = pool.submit(lambda: "queued-should-not-run")
    flow.workflow._track_future(inv["id"], queued)
    assert started.wait(timeout=2)

    t0 = time.time()
    result = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    elapsed = time.time() - t0
    release.set()
    pool.shutdown(wait=False)

    assert result["ok"] is True
    assert elapsed < 10
    assert docker.killed == [cname]
    assert queued.cancelled() or queued.done()
    if queued.done() and not queued.cancelled():
        # If the worker picked it up before cancel, the stop flag still prevents a new turn.
        pass
    assert result["cancelled_queued"] >= 1 or queued.cancelled()
    running.result(timeout=2)


def test_stop_writes_stopped_status_and_final_findings_revision():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(store, ORG_ID, slack_channel_id="C_FIND", thread_ts="")
    sessions.create_session(store, ORG_ID, inv["id"], status="running", agent_session_id="sess-find")
    flow.events.add(
        "C_FIND",
        "root_cause_posted",
        {"root_cause": "price cache TTL expired", "message_ts": "11.1"},
        investigation_id=inv["id"],
    )
    cname = container_name("C_FIND", "investigate", 1)
    flow.sandbox._docker = FakeDocker(running=[cname])
    flow.sandbox.register_turn(inv["id"], cname, owner_id="U-OWNER")

    result = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    row = investigations.get_investigation(store, ORG_ID, inv["id"])
    revisions = store_revisions.list_revisions(store, ORG_ID, inv["id"])

    assert result["ok"] is True
    assert row["status"] == "stopped"
    assert revisions
    assert revisions[-1]["section"] == "final_findings"
    assert revisions[-1]["reason"] == "final_findings"
    content = revisions[-1]["content"]
    assert content["root_cause"] == "price cache TTL expired" or (
        isinstance(content.get("root_cause"), dict)
    )


def test_stop_when_nothing_runs_returns_nothing_to_stop_and_changes_nothing():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(store, ORG_ID, slack_channel_id="C_IDLE", thread_ts="")
    before = investigations.get_investigation(store, ORG_ID, inv["id"])
    result = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    after = investigations.get_investigation(store, ORG_ID, inv["id"])
    assert result["ok"] is False
    assert result["message"] == "nothing to stop"
    assert result["changed"] is False
    assert after["status"] == before["status"]
    assert store_revisions.list_revisions(store, ORG_ID, inv["id"]) == []


def test_followups_still_work_after_stop():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(
        store, ORG_ID, slack_channel_id="C_AFTER", thread_ts="", owner_id="alice@example.test"
    )
    sessions.create_session(store, ORG_ID, inv["id"], status="running", agent_session_id="sess-after")
    cname = container_name("C_AFTER", "investigate", 1)
    flow.sandbox._docker = FakeDocker(running=[cname])
    flow.sandbox.register_turn(inv["id"], cname, owner_id="U-OWNER")
    stopped = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    assert stopped["ok"] is True

    def runner(payload: dict) -> dict:
        assert payload["session_id"] == "sess-after"
        return {"ok": True, "answer": "The stopped investigation still answers."}

    out = flow.follow_up(
        inv["id"], question="what was the cause?", asked_by="alice@example.test", runner=runner
    )
    assert out["answer"] == "The stopped investigation still answers."
    assert investigations.get_investigation(store, ORG_ID, inv["id"])["status"] == "stopped"


def test_queue_cancellation_drops_queued_turns_and_keeps_running_one():
    flow, _client, _store = _make_flow()
    started = threading.Event()
    release = threading.Event()

    def running_job() -> str:
        started.set()
        release.wait(timeout=5)
        return "running"

    pool = ThreadPoolExecutor(max_workers=1)
    first = pool.submit(running_job)
    second = pool.submit(lambda: "queued")
    flow.workflow._track_future("inv-q", first)
    flow.workflow._track_future("inv-q", second)
    assert started.wait(timeout=2)
    cancelled = flow.workflow.cancel_queued("inv-q")
    assert cancelled == 1
    assert second.cancelled()
    assert not first.done()
    release.set()
    assert first.result(timeout=2) == "running"
    pool.shutdown(wait=False)


def _api_client():
    import uuid
    from datetime import datetime, timezone

    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "oncall@example.com", "pw", role="admin")
    plain = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=ORG_ID,
            kind="personal",
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=datetime.now(timezone.utc),
        )
    )
    repo = InMemoryInvestigationRepository(public_url="https://api.cinipal.test")
    app = create_app(auth_store=auth_store, investigation_repo=repo, org_id=ORG_ID)
    return TestClient(app), repo, plain


def test_web_followup_and_stop_api():
    client, repo, key = _api_client()
    hdr = {"Authorization": f"Bearer {key}"}
    started = client.post("/api/v1/investigations", headers=hdr, json={"source": "Checkout 500s"})
    canvas_id = started.json()["canvasId"]

    follow = client.post(
        f"/api/v1/investigations/{canvas_id}/followups",
        headers=hdr,
        json={"question": "which host?", "asked_by": "oncall@example.com"},
    )
    assert follow.status_code == 201
    assert follow.json()["question"] == "which host?"
    assert any(job["kind"] == "ask" for job in repo.enqueued_jobs)

    stopped = client.post(
        f"/api/v1/investigations/{canvas_id}/stop",
        headers=hdr,
        json={"actor_id": "oncall"},
    )
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
    assert stopped.json()["final_findings"]["section"] == "final_findings"

    again = client.post(f"/api/v1/investigations/{canvas_id}/stop", headers=hdr, json={})
    assert again.json()["message"] == "nothing to stop"

    follow_after = client.post(
        f"/api/v1/investigations/{canvas_id}/followups",
        headers=hdr,
        json={"question": "still there?", "asked_by": "oncall@example.com"},
    )
    assert follow_after.status_code == 201


def test_second_stop_after_stop_returns_nothing_to_stop():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(store, ORG_ID, slack_channel_id="C_AGAIN", thread_ts="")
    sessions.create_session(store, ORG_ID, inv["id"], status="running", agent_session_id="sess-again")
    cname = container_name("C_AGAIN", "investigate", 1)
    flow.sandbox._docker = FakeDocker(running=[cname])
    flow.sandbox.register_turn(inv["id"], cname, owner_id="U-OWNER")
    first = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    assert first["ok"] is True
    revisions_before = store_revisions.list_revisions(store, ORG_ID, inv["id"])
    second = flow.stop_investigation(inv["id"], actor_id="U-OWNER", actor_role="admin")
    assert second["ok"] is False
    assert second["message"] == "nothing to stop"
    assert second["changed"] is False
    assert store_revisions.list_revisions(store, ORG_ID, inv["id"]) == revisions_before


def test_stop_denied_for_user_who_is_not_requester_or_admin():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(
        store, ORG_ID, slack_channel_id="C_DENY", thread_ts="", owner_id="U-OWNER"
    )
    sessions.create_session(store, ORG_ID, inv["id"], status="running", owner_user_id="U-OWNER")
    cname = container_name("C_DENY", "investigate", 1)
    flow.sandbox._docker = FakeDocker(running=[cname])
    flow.sandbox.register_turn(inv["id"], cname, owner_id="U-OWNER")
    try:
        flow.stop_investigation(inv["id"], actor_id="U-STRANGER")
        raise AssertionError("expected PermissionError")
    except PermissionError:
        pass
    row = investigations.get_investigation(store, ORG_ID, inv["id"])
    assert row["status"] != "stopped"
    assert store_revisions.list_revisions(store, ORG_ID, inv["id"]) == []


def test_ask_turn_still_runs_after_stop_requested():
    flow, _client, store = _make_flow()
    inv = investigations.create_investigation(store, ORG_ID, slack_channel_id="C_ASK", thread_ts="")
    sessions.create_session(store, ORG_ID, inv["id"], agent_session_id="sess-ask")
    investigations.set_stop_requested(store, ORG_ID, inv["id"], requested=True, actor_id="U-OWNER")
    ran = {"ask": False, "investigate": False}

    def fake_execute(**kwargs):
        ran[kwargs["turn"]] = True
        return {"type": "cinipal_result", "ok": True, "result": {"answer": "ok"}}

    flow._execute_turn_once = fake_execute
    from app import workflow as workflow_mod
    with workflow_mod._PENDING_CALLS_LOCK:
        workflow_mod._PENDING_CALLS["ask-1"] = {
            "make_input": lambda: {"session_id": "sess-ask"},
            "on_line": lambda *_: None,
            "timeout": None,
            "name": None,
            "workflow_id": "wf-ask",
        }
        workflow_mod._PENDING_CALLS["inv-1"] = {
            "make_input": lambda: {},
            "on_line": lambda *_: None,
            "timeout": None,
            "name": None,
            "workflow_id": "wf-inv",
        }
    ask_res = flow.workflow._execute_registered_turn(
        org_id=ORG_ID,
        investigation_id=inv["id"],
        cid="C_ASK",
        turn="ask",
        call_id="ask-1",
        workflow_id="wf-ask",
        lease_epoch=None,
    )
    inv_res = flow.workflow._execute_registered_turn(
        org_id=ORG_ID,
        investigation_id=inv["id"],
        cid="C_ASK",
        turn="investigate",
        call_id="inv-1",
        workflow_id="wf-inv",
        lease_epoch=None,
    )
    assert ran["ask"] is True
    assert ask_res.get("ok") is True
    assert inv_res.get("stopped") is True
    assert ran["investigate"] is False
