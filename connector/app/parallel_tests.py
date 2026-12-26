"""M07-02: Parallel hypothesis test scheduler, child run tracking, and M07-01 ledger updates."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from common.requester import auto_requester, validate_requester

from . import agent as agent_mod
from . import messages as M
from .verify import redact_result
from .roles import (
    ALL_DATA_SOURCES,
    AVAILABLE_DATA_SOURCES,
    Communicator,
    normalize_data_scope,
    normalize_data_sources,
)
from .store import hypotheses as store_hypotheses
from .store import investigations as store_investigations
from .store import ledger as store_ledger
from .store import test_runs as store_test_runs
from .store.hypotheses import HYPOTHESIS_STATUSES, HypothesisValidationError
from .workflow import default_worker_id, run_durable_step, workflow_container_name

DEFAULT_MAX_PARALLEL = 3
FAILED_TEST_REASON = "test failed"


def max_parallel_from_env(default: int = DEFAULT_MAX_PARALLEL) -> int:
    """Read `INVESTIGATE_MAX_PARALLEL` from env (default 3, minimum 1)."""
    raw = os.environ.get("INVESTIGATE_MAX_PARALLEL", "").strip()
    if not raw:
        return max(1, int(default))
    try:
        val = int(raw)
    except ValueError:
        return max(1, int(default))
    return max(1, val)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sha256_json(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_test_input(
    hypothesis: dict,
    *,
    incident_id: str,
    channel_name: str,
    alert_text: str,
    parent_investigation_id: str,
    child_run_id: str,
    data_scope: list[str],
    available_sources: tuple[str, ...],
    started_at: str,
    requester: dict | None = None,
) -> dict:
    """Construct the JSON input payload for a single `test` turn container."""
    avail_set = set(available_sources)
    return {
        "incident_id": incident_id,
        "channel_name": channel_name,
        "alert_text": alert_text,
        "parent_investigation_id": parent_investigation_id,
        "child_run_id": child_run_id,
        "hypothesis_id": hypothesis["id"],
        "candidate_component": hypothesis["candidate_component"],
        "statement": hypothesis["statement"],
        "data_scope": list(data_scope),
        "available_sources": list(available_sources),
        "unavailable_sources": [s for s in data_scope if s not in avail_set],
        "started_at": started_at,
        "requester": validate_requester(requester) if requester is not None else auto_requester(),
    }


def _extract_test_payload(raw: Any) -> dict:
    """Accept either a `cinipal_result` envelope or a direct test result dict."""
    if not isinstance(raw, dict):
        raise ValueError("test runner did not return a dict")
    if raw.get("type") == "cinipal_result" or "ok" in raw:
        if not raw.get("ok"):
            raise RuntimeError(str(raw.get("error") or "child test run failed"))
        inner = raw.get("result")
        if not isinstance(inner, dict):
            raise ValueError("cinipal_result missing result object")
        return inner
    return raw


def normalize_test_result(
    raw: Any,
    *,
    hypothesis_id: str,
    available_sources: Iterable[str] = AVAILABLE_DATA_SOURCES,
) -> dict:
    """Validate and normalize one hypothesis test result.

    Guarantees that any source without a connector (`traces`, `deploys`, `code`) is
    reported as `"unavailable"`, never as `"no data"`.
    """
    payload = _extract_test_payload(raw)
    status = payload.get("status")
    if not isinstance(status, str) or status not in HYPOTHESIS_STATUSES:
        raise ValueError(f"invalid hypothesis test status: {status!r}")

    reason = payload.get("reason")
    if reason is None:
        reason = ""
    if not isinstance(reason, str):
        raise ValueError("hypothesis test reason must be a string")

    raw_evidence = payload.get("evidence")
    if raw_evidence is None:
        raw_evidence = []
    if not isinstance(raw_evidence, list):
        raise ValueError("hypothesis test evidence must be a list")
    evidence = [item for item in raw_evidence if isinstance(item, dict)]

    data_sources = normalize_data_sources(
        payload.get("data_sources"),
        available_sources=available_sources,
    )

    return redact_result({
        "hypothesis_id": str(payload.get("hypothesis_id") or hypothesis_id),
        "status": status,
        "evidence": evidence,
        "reason": reason.strip(),
        "data_sources": data_sources,
    })


def _record_test_evidence(
    store,
    org_id: str,
    investigation_id: str,
    evidence_items: list[dict],
    *,
    step_run_id: str | None = None,
) -> list[str]:
    """Persist evidence items from a test child run into the shared evidence table."""
    ids: list[str] = []
    for item in evidence_items:
        kind = str(item.get("kind") or "test").strip().lower()
        source = {"log": "loki", "metric": "prometheus"}.get(kind, kind or "test")
        query_text = str(item.get("query") or "")
        row = store_ledger.add_evidence(
            store,
            org_id,
            investigation_id,
            source=source,
            query_text=query_text,
            result_hash=_sha256_json(item),
            result=item,
            step_run_id=step_run_id,
        )
        ids.append(row["id"])
    return ids


def run_parallel_hypothesis_tests(
    store,
    org_id: str,
    parent_investigation_id: str,
    *,
    incident_id: str,
    channel_name: str = "",
    alert_text: str = "",
    hypotheses: list[dict] | None = None,
    runner: Callable[[dict, str, str], dict] | None = None,
    max_parallel: int | None = None,
    round_num: int = 1,
    data_scope: Iterable[str] | None = None,
    available_sources: Iterable[str] = AVAILABLE_DATA_SOURCES,
    events=None,
    communicator: Communicator | None = None,
    status_ts: str | None = None,
    timeout: int = agent_mod.TIMEOUT,
    worker_id: str | None = None,
    requester: dict | None = None,
) -> dict:
    """Run one parallel `test` child run per open hypothesis, bounded by `max_parallel`.

    - Runs on its own parallel lane (never waiting behind the per-channel queue, D4).
    - Every child run is recorded in `hypothesis_test_runs` (`parent_investigation_id`,
      `child_run_id`) and wrapped in an M01 durable `step_runs` record.
    - Updates the matching `hypotheses` row through M07-01 (`update_hypothesis_status`).
    - A failed child run marks its hypothesis `open` with reason `"test failed"` and
      never fails sibling runs or the parent investigation.
    - Collects all children of the round before returning to the parent's decision point.
    """
    limit = max(1, int(max_parallel)) if max_parallel is not None else max_parallel_from_env()
    avail_tuple = tuple(available_sources)
    scope_list = normalize_data_scope(data_scope, available_sources=avail_tuple)
    base_sources = normalize_data_sources(None, available_sources=avail_tuple)
    wid = worker_id or default_worker_id()

    if hypotheses is None:
        open_hyps = store_hypotheses.list_hypotheses(
            store, org_id, parent_investigation_id, status="open"
        )
    else:
        open_hyps = [h for h in hypotheses if h.get("status", "open") == "open"]

    if not open_hyps:
        return {
            "parent_investigation_id": parent_investigation_id,
            "round": round_num,
            "max_parallel": limit,
            "total": 0,
            "succeeded": 0,
            "failed": 0,
            "runs": [],
        }

    if communicator is not None:
        communicator.post_status(
            incident_id,
            status_ts,
            communicator.format_parallel_start(len(open_hyps), limit),
        )

    sem = threading.Semaphore(limit)
    progress_lock = threading.Lock()
    completed_count = 0

    def _default_runner(input_obj: dict, cname: str, _child_run_id: str) -> dict:
        return agent_mod.run_turn(
            incident_id,
            "test",
            input_obj,
            lambda _obj: None,
            cname,
            timeout=timeout,
            role="investigator",
            org_id=org_id,
            investigation_id=parent_investigation_id,
        )

    exec_runner = runner or _default_runner

    def _run_one(hyp: dict) -> dict:
        nonlocal completed_count
        hyp_id = str(hyp["id"])
        component = str(hyp.get("candidate_component") or "")
        child_run_id = str(uuid.uuid4())
        wf_id = f"hyptest-{parent_investigation_id[:8]}-r{round_num}-{child_run_id[:8]}"
        step_name = f"test_{hyp_id[:8]}_r{round_num}"
        cname = workflow_container_name(wf_id, "test", 1)

        with sem:
            started_iso = _now_iso()
            started_dt = datetime.now(timezone.utc)
            if events is not None:
                events.add(
                    incident_id,
                    "hypothesis_test_started",
                    {
                        "parent_investigation_id": parent_investigation_id,
                        "child_run_id": child_run_id,
                        "hypothesis_id": hyp_id,
                        "candidate_component": component,
                        "round": round_num,
                        "container": cname,
                        "data_scope": scope_list,
                        "started_at": started_iso,
                    },
                    investigation_id=parent_investigation_id,
                )

            def _durable_body(step_run: dict) -> dict:
                step_run_id = step_run["id"]
                store_test_runs.create_test_run(
                    store,
                    org_id,
                    parent_investigation_id=parent_investigation_id,
                    hypothesis_id=hyp_id,
                    workflow_id=wf_id,
                    role="investigator",
                    round_num=round_num,
                    data_scope=scope_list,
                    data_sources=base_sources,
                    step_run_id=step_run_id,
                    child_run_id=child_run_id,
                    started_at=started_dt,
                )
                input_obj = build_test_input(
                    hyp,
                    incident_id=incident_id,
                    channel_name=channel_name,
                    alert_text=alert_text,
                    parent_investigation_id=parent_investigation_id,
                    child_run_id=child_run_id,
                    data_scope=scope_list,
                    available_sources=avail_tuple,
                    started_at=started_iso,
                    requester=requester,
                )
                try:
                    raw_out = None
                    if not store_investigations.is_stop_requested(store, org_id, parent_investigation_id):
                        raw_out = exec_runner(input_obj, cname, child_run_id)
                    if store_investigations.is_stop_requested(store, org_id, parent_investigation_id):
                        store_test_runs.finish_test_run(store, org_id, child_run_id, status="cancelled", error="stopped")
                        return {"ok": False, "child_run_id": child_run_id, "hypothesis_id": hyp_id,
                                "status": "cancelled", "reason": "stopped"}
                    norm = normalize_test_result(
                        raw_out,
                        hypothesis_id=hyp_id,
                        available_sources=avail_tuple,
                    )
                    ev_ids = _record_test_evidence(
                        store,
                        org_id,
                        parent_investigation_id,
                        norm["evidence"],
                        step_run_id=step_run_id,
                    )
                    ev_role = "eliminates" if norm["status"] == "ruled_out" else "supports"
                    ev_links = [(eid, ev_role) for eid in ev_ids]
                    updated_hyp = store_hypotheses.update_hypothesis_status(
                        store,
                        org_id,
                        hyp_id,
                        status=norm["status"],
                        reason=norm["reason"],
                        evidence_links=ev_links,
                    )
                    finished_dt = datetime.now(timezone.utc)
                    finished_iso = _now_iso()
                    store_test_runs.finish_test_run(
                        store,
                        org_id,
                        child_run_id,
                        status="done",
                        result=norm,
                        data_sources=norm["data_sources"],
                        finished_at=finished_dt,
                    )
                    if events is not None:
                        events.add(
                            incident_id,
                            "hypothesis_test_finished",
                            {
                                "parent_investigation_id": parent_investigation_id,
                                "child_run_id": child_run_id,
                                "hypothesis_id": hyp_id,
                                "candidate_component": component,
                                "round": round_num,
                                "status": norm["status"],
                                "reason": norm["reason"],
                                "data_sources": norm["data_sources"],
                                "started_at": started_iso,
                                "finished_at": finished_iso,
                            },
                            investigation_id=parent_investigation_id,
                        )
                    return {
                        "ok": True,
                        "child_run_id": child_run_id,
                        "parent_investigation_id": parent_investigation_id,
                        "step_run_id": step_run_id,
                        "hypothesis_id": hyp_id,
                        "candidate_component": component,
                        "status": updated_hyp["status"],
                        "reason": updated_hyp["status_reason"],
                        "evidence": norm["evidence"],
                        "evidence_ids": ev_ids,
                        "data_sources": norm["data_sources"],
                        "result": norm,
                        "error": None,
                        "started_at": started_iso,
                        "finished_at": finished_iso,
                    }
                except (Exception, HypothesisValidationError) as exc:
                    err_text = M.redact(str(exc))[:300]
                    finished_dt = datetime.now(timezone.utc)
                    finished_iso = _now_iso()
                    store_hypotheses.update_hypothesis_status(
                        store,
                        org_id,
                        hyp_id,
                        status="open",
                        reason=FAILED_TEST_REASON,
                    )
                    store_test_runs.finish_test_run(
                        store,
                        org_id,
                        child_run_id,
                        status="failed",
                        data_sources=base_sources,
                        error=err_text,
                        finished_at=finished_dt,
                    )
                    if events is not None:
                        events.add(
                            incident_id,
                            "hypothesis_test_failed",
                            {
                                "parent_investigation_id": parent_investigation_id,
                                "child_run_id": child_run_id,
                                "hypothesis_id": hyp_id,
                                "candidate_component": component,
                                "round": round_num,
                                "status": "open",
                                "reason": FAILED_TEST_REASON,
                                "error": err_text,
                                "data_sources": base_sources,
                                "started_at": started_iso,
                                "finished_at": finished_iso,
                            },
                            investigation_id=parent_investigation_id,
                        )
                    return {
                        "ok": False,
                        "child_run_id": child_run_id,
                        "parent_investigation_id": parent_investigation_id,
                        "step_run_id": step_run_id,
                        "hypothesis_id": hyp_id,
                        "candidate_component": component,
                        "status": "open",
                        "reason": FAILED_TEST_REASON,
                        "evidence": [],
                        "evidence_ids": [],
                        "data_sources": base_sources,
                        "result": None,
                        "error": err_text,
                        "started_at": started_iso,
                        "finished_at": finished_iso,
                    }

            outcome = run_durable_step(
                store,
                org_id,
                investigation_id=parent_investigation_id,
                workflow_id=wf_id,
                step_name=step_name,
                fn=_durable_body,
                worker_id=wid,
                container_name=cname,
                is_safe=True,
            )

            with progress_lock:
                completed_count += 1
                done_so_far = completed_count
            if communicator is not None:
                communicator.post_status(
                    incident_id,
                    status_ts,
                    communicator.format_parallel_progress(
                        done_so_far,
                        len(open_hyps),
                        component=component,
                        status=outcome["status"],
                    ),
                )
            return outcome

    # Submit all open hypotheses at the same time on the parallel lane; the pool and semaphore
    # bound concurrency strictly to `limit`, and we collect every child before returning.
    with ThreadPoolExecutor(max_workers=limit, thread_name_prefix="hyp-test") as pool:
        futures = [pool.submit(_run_one, hyp) for hyp in open_hyps]
        runs = [f.result() for f in futures]

    succeeded = sum(1 for r in runs if r["ok"])
    failed = len(runs) - succeeded

    if communicator is not None:
        communicator.post_status(
            incident_id,
            status_ts,
            communicator.format_parallel_done(len(runs), failed=failed),
        )

    if events is not None:
        events.add(
            incident_id,
            "hypothesis_test_round_done",
            {
                "parent_investigation_id": parent_investigation_id,
                "round": round_num,
                "max_parallel": limit,
                "total": len(runs),
                "succeeded": succeeded,
                "failed": failed,
                "child_run_ids": [r["child_run_id"] for r in runs],
            },
            investigation_id=parent_investigation_id,
        )

    return {
        "parent_investigation_id": parent_investigation_id,
        "round": round_num,
        "max_parallel": limit,
        "total": len(runs),
        "succeeded": succeeded,
        "failed": failed,
        "runs": runs,
    }


__all__ = [
    "ALL_DATA_SOURCES",
    "AVAILABLE_DATA_SOURCES",
    "DEFAULT_MAX_PARALLEL",
    "FAILED_TEST_REASON",
    "build_test_input",
    "max_parallel_from_env",
    "normalize_test_result",
    "run_parallel_hypothesis_tests",
]
