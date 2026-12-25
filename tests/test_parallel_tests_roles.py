"""Unit tests for M07-02: parallel hypothesis tests, data-source unavailability, and investigator roles."""

from __future__ import annotations

import json
import threading
import time
from unittest.mock import MagicMock

from app import parallel_tests
from app.eventlog import EventLog
from app.flow import Flow
from app.roles import (
    ALL_DATA_SOURCES,
    AVAILABLE_DATA_SOURCES,
    QUERY_HELPER_BINARIES,
    ROLES,
    UNAVAILABLE_DATA_SOURCES,
    Communicator,
    get_role,
    normalize_data_sources,
)
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    hypotheses as store_hypotheses,
    investigations as store_investigations,
    sessions as store_sessions,
    test_runs as store_test_runs,
    workflows as store_workflows,
)
from conftest import ROOT


def _seed_investigation_with_open_hypotheses(
    store: MemoryStore,
    components: list[str],
    *,
    channel: str = "C-PAR-1",
) -> tuple[str, list[dict]]:
    inv = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id=channel,
        thread_ts="",
        trigger_source="alert",
    )
    hyps = []
    for idx, comp in enumerate(components, start=1):
        h = store_hypotheses.create_hypothesis(
            store,
            DEFAULT_ORG_ID,
            inv["id"],
            candidate_component=comp,
            statement=f"Candidate {idx} on {comp}",
            status="open",
            status_reason="initial candidate",
        )
        hyps.append(h)
    return inv["id"], hyps


def test_parallel_runs_start_within_same_second_and_overlap():
    store = MemoryStore()
    evlog = EventLog("/tmp/test-parallel-overlap.jsonl", store=store)
    inv_id, hyps = _seed_investigation_with_open_hypotheses(
        store, ["price-cache", "database", "order-queue"]
    )

    timings: dict[str, tuple[float, float]] = {}
    lock = threading.Lock()

    def fake_runner(input_obj: dict, _cname: str, _child_run_id: str) -> dict:
        t0 = time.monotonic()
        time.sleep(0.15)
        t1 = time.monotonic()
        hid = input_obj["hypothesis_id"]
        with lock:
            timings[hid] = (t0, t1)
        return {
            "type": "cinipal_result",
            "ok": True,
            "result": {
                "hypothesis_id": hid,
                "status": "confirmed" if input_obj["candidate_component"] == "price-cache" else "ruled_out",
                "evidence": [
                    {
                        "kind": "metric",
                        "query": "orders_sync_stale_price_ratio",
                        "value": 0.9 if input_obj["candidate_component"] == "price-cache" else 0.0,
                        "ts": "2026-12-26T00:00:00Z",
                    }
                ],
                "reason": f"checked {input_obj['candidate_component']}",
                "data_sources": {
                    "metrics": "checked",
                    "logs": "checked",
                    "traces": "unavailable",
                    "deploys": "unavailable",
                    "code": "unavailable",
                },
            },
        }

    summary = parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-PAR-1",
        channel_name="inc-0001-alert",
        alert_text="Alert: test",
        runner=fake_runner,
        max_parallel=3,
        events=evlog,
    )

    assert summary["total"] == 3
    assert summary["succeeded"] == 3
    assert summary["failed"] == 0
    assert len(timings) == 3

    starts = [t[0] for t in timings.values()]
    ends = [t[1] for t in timings.values()]
    assert max(starts) - min(starts) < 1.0, "all N test runs must start within the same second"
    assert max(starts) < min(ends), "all N test runs must overlap concurrently"

    db_runs = store_test_runs.list_test_runs(
        store, DEFAULT_ORG_ID, parent_investigation_id=inv_id
    )
    assert len(db_runs) == 3
    assert len({r["child_run_id"] for r in db_runs}) == 3
    for r in db_runs:
        assert r["parent_investigation_id"] == inv_id
        assert r["status"] == "done"
        assert r["step_run_id"] is not None

    step_runs = store_workflows.list_step_runs(
        store, DEFAULT_ORG_ID, investigation_id=inv_id
    )
    assert len(step_runs) == 3


def test_concurrency_never_exceeds_investigate_max_parallel(monkeypatch):
    monkeypatch.setenv("INVESTIGATE_MAX_PARALLEL", "2")
    assert parallel_tests.max_parallel_from_env() == 2

    store = MemoryStore()
    inv_id, hyps = _seed_investigation_with_open_hypotheses(
        store,
        [
            "price-cache",
            "price-import",
            "supplier-sync",
            "database",
            "order-queue",
            "payment-webhook",
        ],
    )

    lock = threading.Lock()
    active = 0
    peak_active = 0

    def fake_runner(input_obj: dict, _cname: str, _child_run_id: str) -> dict:
        nonlocal active, peak_active
        with lock:
            active += 1
            if active > peak_active:
                peak_active = active
        try:
            time.sleep(0.08)
            return {
                "hypothesis_id": input_obj["hypothesis_id"],
                "status": "open",
                "evidence": [],
                "reason": "inconclusive",
                "data_sources": {s: "checked" for s in AVAILABLE_DATA_SOURCES},
            }
        finally:
            with lock:
                active -= 1

    summary = parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-PAR-CAP",
        runner=fake_runner,
    )

    assert summary["total"] == 6
    assert summary["max_parallel"] == 2
    assert summary["succeeded"] == 6
    assert peak_active <= 2, f"concurrency exceeded INVESTIGATE_MAX_PARALLEL=2 (peak={peak_active})"
    assert peak_active == 2, f"expected concurrent execution up to cap 2 (peak={peak_active})"


def test_results_update_matching_hypotheses_rows_via_m07_01():
    store = MemoryStore()
    inv_id, hyps = _seed_investigation_with_open_hypotheses(
        store, ["price-cache", "payment-webhook", "orders-api"]
    )
    by_comp = {h["candidate_component"]: h for h in hyps}

    def fake_runner(input_obj: dict, _cname: str, _child_run_id: str) -> dict:
        comp = input_obj["candidate_component"]
        hid = input_obj["hypothesis_id"]
        if comp == "price-cache":
            return {
                "hypothesis_id": hid,
                "status": "confirmed",
                "evidence": [
                    {"kind": "metric", "query": "cache_entries", "value": 0, "ts": "2026-12-26T00:01:00Z"}
                ],
                "reason": "Cache entry count dropped to zero.",
            }
        if comp == "payment-webhook":
            return {
                "hypothesis_id": hid,
                "status": "ruled_out",
                "evidence": [
                    {
                        "kind": "log",
                        "query": '{service_name="orders-sync"}',
                        "excerpt": "webhook healthy",
                        "ts": "2026-12-26T00:01:00Z",
                    }
                ],
                "reason": "Webhook logs show normal 200 responses.",
            }
        return {
            "hypothesis_id": hid,
            "status": "traced_downstream",
            "evidence": [
                {"kind": "metric", "query": "api_errors", "value": 12, "ts": "2026-12-26T00:01:00Z"}
            ],
            "reason": "Downstream impact from price-cache.",
        }

    summary = parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-PAR-UPD",
        runner=fake_runner,
        max_parallel=3,
    )
    assert summary["succeeded"] == 3

    updated = {
        h["id"]: h
        for h in store_hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv_id)
    }
    assert updated[by_comp["price-cache"]["id"]]["status"] == "confirmed"
    assert updated[by_comp["price-cache"]["id"]]["status_reason"] == "Cache entry count dropped to zero."
    assert updated[by_comp["payment-webhook"]["id"]]["status"] == "ruled_out"
    assert updated[by_comp["payment-webhook"]["id"]]["status_reason"] == "Webhook logs show normal 200 responses."
    assert updated[by_comp["orders-api"]["id"]]["status"] == "traced_downstream"

    # Verify M07-01 status history recorded transitions from open -> new status.
    hist = store_hypotheses.list_status_history(
        store, DEFAULT_ORG_ID, by_comp["payment-webhook"]["id"]
    )
    assert [entry["to_status"] for entry in hist] == ["open", "ruled_out"]

    ev_links = store_hypotheses.list_hypothesis_evidence(
        store, DEFAULT_ORG_ID, by_comp["payment-webhook"]["id"]
    )
    assert any(link["role"] == "eliminates" for link in ev_links)


def test_failed_child_run_marks_hypothesis_open_and_isolates_failure():
    store = MemoryStore()
    evlog = EventLog("/tmp/test-parallel-fail.jsonl", store=store)
    inv_id, hyps = _seed_investigation_with_open_hypotheses(
        store, ["price-cache", "database", "order-queue"]
    )
    by_comp = {h["candidate_component"]: h for h in hyps}

    def fake_runner(input_obj: dict, _cname: str, _child_run_id: str) -> dict:
        comp = input_obj["candidate_component"]
        hid = input_obj["hypothesis_id"]
        if comp == "database":
            raise RuntimeError("container crashed unexpectedly")
        if comp == "order-queue":
            return {"type": "cinipal_result", "ok": False, "error": "timed out after 180s"}
        return {
            "type": "cinipal_result",
            "ok": True,
            "result": {
                "hypothesis_id": hid,
                "status": "confirmed",
                "evidence": [
                    {"kind": "metric", "query": "cache_entries", "value": 0, "ts": "2026-12-26T00:02:00Z"}
                ],
                "reason": "Confirmed by zero cache entries.",
            },
        }

    summary = parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-PAR-FAIL",
        runner=fake_runner,
        max_parallel=3,
        events=evlog,
    )

    assert summary["total"] == 3
    assert summary["succeeded"] == 1
    assert summary["failed"] == 2

    updated = {
        h["id"]: h
        for h in store_hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv_id)
    }
    assert updated[by_comp["price-cache"]["id"]]["status"] == "confirmed"
    for failed_comp in ("database", "order-queue"):
        h = updated[by_comp[failed_comp]["id"]]
        assert h["status"] == "open"
        assert h["status_reason"] == "test failed"

    runs = {
        r["hypothesis_id"]: r
        for r in store_test_runs.list_test_runs(
            store, DEFAULT_ORG_ID, parent_investigation_id=inv_id
        )
    }
    assert runs[by_comp["price-cache"]["id"]]["status"] == "done"
    assert runs[by_comp["database"]["id"]]["status"] == "failed"
    assert runs[by_comp["order-queue"]["id"]]["status"] == "failed"


def test_unconnected_data_sources_reported_as_unavailable_never_no_data():
    # Direct normalizer check: even if a model reports "no data", unconnected sources stay "unavailable".
    normalized = normalize_data_sources(
        {
            "metrics": "checked",
            "logs": "checked",
            "traces": "no data",
            "deploys": "no_data",
            "code": "empty",
        }
    )
    assert normalized["metrics"] == "checked"
    assert normalized["logs"] == "checked"
    for src in UNAVAILABLE_DATA_SOURCES:
        assert normalized[src] == "unavailable"
        assert normalized[src] != "no data"

    # End-to-end check through the parallel test runner when runner omits data_sources.
    store = MemoryStore()
    inv_id, _ = _seed_investigation_with_open_hypotheses(store, ["price-cache"])

    summary = parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-PAR-UNAVAIL",
        runner=lambda inp, _c, _cid: {
            "hypothesis_id": inp["hypothesis_id"],
            "status": "open",
            "evidence": [],
            "reason": "Checked metrics and logs only.",
            "data_sources": {"traces": "no data", "deploys": "no data", "code": "no data"},
        },
        max_parallel=2,
    )
    run_sources = summary["runs"][0]["data_sources"]
    assert set(run_sources.keys()) == set(ALL_DATA_SOURCES)
    assert run_sources["traces"] == "unavailable"
    assert run_sources["deploys"] == "unavailable"
    assert run_sources["code"] == "unavailable"

    # Schema check: agent/schema-test.json declares traces, deploys, code with "unavailable".
    schema = json.loads((ROOT / "agent" / "schema-test.json").read_text())
    ds_props = schema["properties"]["data_sources"]["properties"]
    for src in UNAVAILABLE_DATA_SOURCES:
        assert "unavailable" in ds_props[src]["enum"]
        assert "no data" not in ds_props[src]["enum"]


def test_roles_prompt_files_and_communicator_cannot_call_query_helpers():
    assert set(ROLES.keys()) == {"investigator", "verifier", "communicator"}

    # Each role has its own distinct prompt file on disk.
    prompt_paths = set()
    for name in ("investigator", "verifier", "communicator"):
        role = get_role(name)
        path = ROOT / role.prompt_file
        assert path.is_file(), f"missing prompt file for role {name}: {path}"
        prompt_paths.add(role.prompt_file)
    assert len(prompt_paths) == 3

    # Investigator also owns the parallel test turn prompt.
    inv_role = get_role("investigator")
    assert inv_role.test_prompt_file is not None
    assert (ROOT / inv_role.test_prompt_file).is_file()

    # Investigator and verifier can call query helpers.
    for query_role_name in ("investigator", "verifier"):
        role = get_role(query_role_name)
        assert role.can_query is True
        for helper in QUERY_HELPER_BINARIES:
            assert role.allows_query_helper(helper), f"{query_role_name} should allow {helper}"

    # Communicator MUST NOT be able to call any query helper or Bash.
    comm = get_role("communicator")
    assert comm.can_query is False
    assert comm.allowed_tools == ()
    assert comm.file_tools == ()
    assert comm.allows_query_helper() is False
    for helper in QUERY_HELPER_BINARIES:
        assert comm.allows_query_helper(helper) is False
        assert any(helper in rule for rule in comm.disallowed_tools)
    assert "Bash(*)" in comm.disallowed_tools

    # Verify cinipal-agent script accepts `test` and restricts `communicator`.
    script = (ROOT / "agent" / "bin" / "cinipal-agent").read_text()
    assert "test|verifier)" in script
    assert "communicator)" in script
    assert '--tools ""' in script


def test_communicator_posts_status_lines_using_status_message():
    posted: list[tuple[str, str, tuple[str, list]]] = []
    comm = Communicator(update_fn=lambda ch, ts, msg: posted.append((ch, ts, msg)))

    store = MemoryStore()
    inv_id, _ = _seed_investigation_with_open_hypotheses(store, ["price-cache", "database"])

    parallel_tests.run_parallel_hypothesis_tests(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        incident_id="C-COMM",
        runner=lambda inp, _c, _cid: {
            "hypothesis_id": inp["hypothesis_id"],
            "status": "open",
            "evidence": [],
            "reason": "still open",
        },
        max_parallel=2,
        communicator=comm,
        status_ts="1700000001.000100",
    )

    assert len(posted) >= 3  # start + per-hypothesis progress + done
    assert "parallel" in posted[0][2][0].lower()
    assert "finished testing 2 hypotheses" in posted[-1][2][0].lower()


def test_single_investigate_path_unchanged_when_max_parallel_is_1(monkeypatch):
    monkeypatch.setenv("INVESTIGATE_MAX_PARALLEL", "1")
    store = MemoryStore()
    evlog = EventLog("/tmp/test-parallel-single.jsonl", store=store)
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000009.000100"}
    flow = Flow(client, "U-BOT", "B-BOT", evlog, store=store)

    inv = store_investigations.create_investigation(
        store,
        DEFAULT_ORG_ID,
        slack_channel_id="C-SINGLE",
        thread_ts="",
        trigger_source="alert",
    )
    sess = store_sessions.create_session(
        store,
        DEFAULT_ORG_ID,
        inv["id"],
    )

    called_parallel = False

    def _fail_if_called(*_args, **_kwargs):
        nonlocal called_parallel
        called_parallel = True
        raise AssertionError("parallel tests must not run when INVESTIGATE_MAX_PARALLEL=1")

    monkeypatch.setattr(flow, "run_hypothesis_tests", _fail_if_called)

    body = {
        "root_cause": {
            "summary": "Cache emptied.",
            "component": "price-cache",
            "trigger_component": "price-cache",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "metric",
                "query": "orders_sync_stale_price_ratio",
                "value": 0.9,
                "ts": "2026-12-26T00:00:00Z",
            }
        ],
        "ruled_out": [],
        "hypotheses": [
            {
                "component": "price-cache",
                "statement": "Price cache emptied.",
                "status": "confirmed",
                "reason": "Stale ratio spiked.",
                "evidence_refs": ["ev-1"],
            },
            {
                "component": "database",
                "statement": "Database latency elevated.",
                "status": "open",
                "reason": "Not yet checked.",
                "evidence_refs": [],
            },
        ],
        "seen_before": {"count": 1, "source": "runbooks/stale-prices.md"},
        "fix": {
            "action": "rebuild_price_cache",
            "target": "price-cache",
            "params": {},
            "reason": "Rebuild cache.",
        },
        "confidence": "high",
    }

    res = flow._run_post_root_cause_step("C-SINGLE", inv["id"], body, sess["id"], {})
    assert res["ok"] is True
    assert called_parallel is False
    assert store_test_runs.list_test_runs(store, DEFAULT_ORG_ID, parent_investigation_id=inv["id"]) == []
