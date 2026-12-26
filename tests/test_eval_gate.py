"""Unit tests for M13-04 change gate on quality, cost, latency, and candidate models."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from evals.gate import (
    DEFAULT_BASELINE,
    DEFAULT_CRITICAL,
    DEFAULT_MODELS,
    DEFAULT_RECORDED,
    DEFAULT_THRESHOLDS,
    evaluate_gate,
    load_yaml,
    main as gate_main,
    select_cases_for_changes,
    write_baseline,
)
from evals.latency import alert_to_root_cause_seconds, summarize_latencies


def _base_inputs():
    return (
        json.loads(DEFAULT_BASELINE.read_text(encoding="utf-8")),
        json.loads(DEFAULT_RECORDED.read_text(encoding="utf-8")),
        load_yaml(DEFAULT_THRESHOLDS),
        load_yaml(DEFAULT_MODELS),
        load_yaml(DEFAULT_CRITICAL),
    )


def test_committed_recorded_results_pass_offline_gate():
    assert gate_main(["--offline"]) == 0


def test_legacy_model_results_are_rejected_as_stale():
    assert gate_main(["--results", str(DEFAULT_RECORDED)]) == 1


def test_digest_and_manifest_change_with_replay_inputs(tmp_path):
    from shutil import copytree

    from evals.lib.offline import case_manifest, input_digest

    repo = DEFAULT_RECORDED.parents[2]
    copytree(repo / "evals/cases", tmp_path / "evals/cases")
    manifest = tmp_path / "evals/replay-manifest.json"
    manifest.write_bytes((repo / "evals/replay-manifest.json").read_bytes())
    original = input_digest(tmp_path)
    prompt = tmp_path / "agent/prompt-investigate.md"
    prompt.parent.mkdir()
    prompt.write_text("Check the affected deployment.", encoding="utf-8")
    assert input_digest(tmp_path) != original
    (tmp_path / "evals/cases/db-pool-exhausted.json").unlink()
    with pytest.raises(ValueError, match="db-pool-exhausted"):
        case_manifest(tmp_path)


def test_pass_rate_below_floor_fails_gate():
    base, cand, thresholds, models, _crit = _base_inputs()
    cand["cases"]["stale-prices"]["pass_rate"] = 0.60
    dec = evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models)
    assert dec.passed is False
    assert any("below floor" in r for r in dec.reasons)


def test_cost_increase_within_limit_passes_and_above_limit_fails():
    base, cand, thresholds, models, _crit = _base_inputs()
    # +10% cost (within 15% limit)
    cand["cases"]["stale-prices"]["mean_cost_usd"] = 0.044
    assert evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models).passed is True

    # +30% cost (above 15% limit)
    cand["cases"]["stale-prices"]["mean_cost_usd"] = 0.052
    dec = evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models)
    assert dec.passed is False
    assert any("cost increased" in r for r in dec.reasons)


def test_p90_latency_regression_fails_even_when_cost_drops():
    base, cand, thresholds, models, _crit = _base_inputs()
    # Cost drops by 50%, but p90 slows by 40% (> 20% limit) -> MUST fail (REQ-KNW-152)
    cand["cases"]["db-pool"]["mean_cost_usd"] = 0.025
    cand["cases"]["db-pool"]["p90_latency_s"] = 39.2
    dec = evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models)
    assert dec.passed is False
    assert any("p90 latency" in r for r in dec.reasons)


def test_runbook_change_selects_only_matching_case():
    base, _cand, _thresholds, _models, crit = _base_inputs()
    selected = select_cases_for_changes(
        ["kb/runbooks/db-pool.md"],
        base["cases"],
        critical_cfg=crit,
    )
    assert selected == ["db-pool"]

    # Critical-path file selects all cases
    selected_all = select_cases_for_changes(
        ["agent/prompt-investigate.md"],
        base["cases"],
        critical_cfg=crit,
    )
    assert selected_all == ["db-pool", "stale-prices"]


def test_gate_never_modifies_baseline_only_write_baseline_does(tmp_path: Path):
    base_file = tmp_path / "baseline.json"
    res_file = tmp_path / "recorded.json"
    base, cand, _t, _m, _c = _base_inputs()
    base_file.write_text(json.dumps(base), encoding="utf-8")
    cand2 = copy.deepcopy(cand)
    cand2["cases"]["stale-prices"]["mean_cost_usd"] = 0.041
    res_file.write_text(json.dumps(cand2), encoding="utf-8")

    before = base_file.read_text(encoding="utf-8")
    assert gate_main(["--historical", "--baseline", str(base_file), "--results", str(res_file)]) == 0
    assert base_file.read_text(encoding="utf-8") == before

    write_baseline(res_file, base_file)
    updated = json.loads(base_file.read_text(encoding="utf-8"))
    assert updated["cases"]["stale-prices"]["mean_cost_usd"] == 0.041


def test_ignored_better_model_and_codex_backend_refused(monkeypatch):
    base, cand, thresholds, models, _crit = _base_inputs()
    # Make grok cheaper at equal 1.0 pass_rate -> fails REQ-ENG-181
    cand["evaluated_models"]["cursor/grok-code-fast-1"]["pass_rate"] = 1.0
    dec = evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models)
    assert dec.passed is False
    assert any("lower cost" in r for r in dec.reasons)

    monkeypatch.setenv("AGENT_BACKEND", "codex")
    with pytest.raises(RuntimeError, match="Codex"):
        evaluate_gate(base, cand, thresholds=thresholds, models_cfg=models)


def test_alert_to_root_cause_latency_helpers():
    dt = alert_to_root_cause_seconds(
        "2026-12-25T12:00:00Z",
        {"type": "agent_finished", "ts": "2026-12-25T12:00:22.500Z"},
    )
    assert dt == 22.5
    summary = summarize_latencies([10.0, 20.0, 30.0, 40.0, 50.0])
    assert summary["p50_latency_s"] == 30.0
    assert summary["p90_latency_s"] == 50.0
