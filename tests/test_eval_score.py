"""Unit tests for M13-03 causal-chain scorer, isolated judge payload, and repeat-run runner."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.lib.cases import DEFAULT_CASES_DIR, load_cases  # noqa: E402
from evals.run import run_eval_matrix  # noqa: E402
from evals.score import build_judge_request, chain_score, score_run  # noqa: E402


def _get_case(cid: str) -> dict:
    for c in load_cases(DEFAULT_CASES_DIR):
        if c["id"] == cid:
            return c
    raise AssertionError(f"Case {cid} not found")


def test_chain_score_identical_vs_missing_trigger_link() -> None:
    case = _get_case("stale-price-import")
    ref_chain = case["reference"]["chain"]

    # Identical chains score 1.0.
    score_same, _ = chain_score(ref_chain, ref_chain)
    assert score_same == 1.0

    # Missing the causal trigger link drops below 0.8.
    partial_chain = [ref_chain[0]]
    score_missing, _ = chain_score(partial_chain, ref_chain)
    assert score_missing < 0.8


def test_judge_request_has_no_alert_data_and_no_tools() -> None:
    case = _get_case("db-pool-exhausted")
    req = build_judge_request(case["reference"]["chain"], case["reference"]["chain"])
    assert req["tools"] == []
    assert set(req["input"].keys()) == {"reference_chain", "answer_chain"}
    assert "alert" not in req["input"]
    assert "window" not in req["input"]


def test_score_run_requires_both_deterministic_and_chain_pass() -> None:
    case = _get_case("stale-price-import")
    good_answer = {
        "root_cause": {"component": "price-cache", "trigger_component": "price-import"},
        "fix": {"action": "rebuild_price_cache"},
        "chain": case["reference"]["chain"],
    }
    res_pass = score_run(good_answer, case)
    assert res_pass["passed"] is True
    assert res_pass["deterministic_ok"] is True
    assert res_pass["chain_score"] == 1.0

    # Wrong component fails even with a perfect chain score (1.0).
    wrong_comp = {
        "root_cause": {"component": "database", "trigger_component": "price-import"},
        "fix": {"action": "rebuild_price_cache"},
        "chain": case["reference"]["chain"],
    }
    res_fail_det = score_run(wrong_comp, case)
    assert res_fail_det["deterministic_ok"] is False
    assert res_fail_det["chain_score"] == 1.0
    assert res_fail_det["passed"] is False

    # Right deterministic fields but low judge score fails.
    res_fail_chain = score_run(
        good_answer,
        case,
        judge_fn=lambda _req: {"link_scores": [{"index": 0, "score": 0.4, "weight": 1.0}], "rationale": "low"},
    )
    assert res_fail_chain["deterministic_ok"] is True
    assert res_fail_chain["chain_score"] == 0.4
    assert res_fail_chain["passed"] is False


def test_run_eval_matrix_writes_report_and_respects_codex_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    c1 = _get_case("stale-price-import")
    c2 = _get_case("db-pool-exhausted")
    recorded = {
        "stale-price-import": [
            {
                "root_cause": {"component": "price-cache", "trigger_component": "price-import"},
                "fix": {"action": "rebuild_price_cache"},
                "chain": c1["reference"]["chain"],
            }
        ],
        "db-pool-exhausted": [
            {
                "root_cause": {"component": "database"},
                "fix": {"action": "restart_worker_pool"},
                "chain": c2["reference"]["chain"],
            }
        ],
    }

    monkeypatch.setenv("AGENT_BACKEND", "claude")
    report, out_path = run_eval_matrix(
        case_ids=["stale-price-import", "db-pool-exhausted"],
        runs=5,
        recorded_results=recorded,
        reports_dir=tmp_path,
    )
    assert out_path.exists()
    assert report["runs_per_case"] == 5
    assert report["case_count"] == 2
    assert len(report["runs"]) == 10
    assert report["summary"]["passed_runs"] == 10
    assert report["pass_threshold"] == 0.8
    assert report["calibrated"] is False
    assert "judge_model" in report

    # Codex backend is refused with exit code 3.
    monkeypatch.setenv("AGENT_BACKEND", "codex")
    with pytest.raises(SystemExit) as exc:
        run_eval_matrix(case_ids=["db-pool-exhausted"], runs=1, recorded_results=recorded, reports_dir=tmp_path)
    assert exc.value.code == 3
