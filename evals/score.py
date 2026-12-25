"""Deterministic + LLM-judge causal-chain scorer for Cinipal evals (M13-03)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

EVALS_ROOT = Path(__file__).resolve().parent
THRESHOLDS_PATH = EVALS_ROOT / "thresholds.yaml"
JUDGE_PROMPT_PATH = EVALS_ROOT / "prompts" / "judge-chain.md"
JUDGE_SCHEMA_PATH = EVALS_ROOT / "schema" / "judge-chain.schema.json"


def load_thresholds(path: Path = THRESHOLDS_PATH) -> dict[str, Any]:
    """Parse simple key: value YAML settings from `evals/thresholds.yaml` without external deps."""
    cfg: dict[str, Any] = {
        "pass_threshold": 0.8,
        "judge_model": "claude-sonnet-4-5",
        "calibrated": False,
        "calibration_note": "Uncalibrated default (0.8)",
    }
    if not path.exists():
        return cfg
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        k, v = [p.strip() for p in stripped.split(":", 1)]
        v = v.strip('"').strip("'")
        if k == "pass_threshold":
            cfg[k] = float(v)
        elif k == "calibrated":
            cfg[k] = v.lower() in ("true", "1", "yes")
        else:
            cfg[k] = v
    if os.environ.get("EVAL_JUDGE_MODEL"):
        cfg["judge_model"] = os.environ["EVAL_JUDGE_MODEL"].strip()
    return cfg


def deterministic_check(answer: dict[str, Any], case: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify component, trigger, and fix action match the eval case reference (re-implemented, no e2e import)."""
    reasons: list[str] = []
    ref_rc = case["reference"]["root_cause"]
    ans_rc = answer.get("root_cause") or {}

    if (ans_rc.get("component") or "").strip() != ref_rc["component"]:
        reasons.append(f"component mismatch: got {ans_rc.get('component')!r}, want {ref_rc['component']!r}")

    ans_trigger = ans_rc.get("trigger_component")
    if ans_trigger is None:
        ans_trigger = ans_rc.get("trigger")
    ref_trigger = ref_rc.get("trigger")
    if ref_trigger is not None and ans_trigger != ref_trigger:
        reasons.append(f"trigger mismatch: got {ans_trigger!r}, want {ref_trigger!r}")

    ref_fix = case.get("fix")
    ans_fix = answer.get("fix") or {}
    if ref_fix is not None:
        if ans_fix.get("action") != ref_fix["action"]:
            reasons.append(f"fix.action mismatch: got {ans_fix.get('action')!r}, want {ref_fix['action']!r}")

    return (len(reasons) == 0), reasons


def build_judge_request(
    answer_chain: list[dict[str, Any]],
    reference_chain: list[dict[str, Any]],
    *,
    judge_model: str | None = None,
) -> dict[str, Any]:
    """Build the isolated LLM-judge payload: ONLY reference_chain and answer_chain, NO alert data, NO tools."""
    cfg = load_thresholds()
    model = judge_model or cfg["judge_model"]
    prompt = JUDGE_PROMPT_PATH.read_text(encoding="utf-8")
    schema = json.loads(JUDGE_SCHEMA_PATH.read_text(encoding="utf-8"))
    return {
        "model": model,
        "system_prompt": prompt,
        "tools": [],
        "output_schema": schema,
        "input": {
            "reference_chain": [
                {"claim": str(link.get("claim", "")), "evidence_ref": str(link.get("evidence_ref", ""))}
                for link in reference_chain
            ],
            "answer_chain": [
                {"claim": str(link.get("claim", "")), "evidence_ref": str(link.get("evidence_ref", ""))}
                for link in answer_chain
            ],
        },
    }


def _weighted_mean(link_scores: list[dict[str, Any]]) -> float:
    total_w = sum(float(item.get("weight", 1.0)) for item in link_scores)
    if total_w <= 0:
        return 0.0
    weighted = sum(
        max(0.0, min(1.0, float(item.get("score", 0.0)))) * float(item.get("weight", 1.0))
        for item in link_scores
    )
    return round(weighted / total_w, 6)


def default_deterministic_judge(request: dict[str, Any]) -> dict[str, Any]:
    """Fallback lexical judge used when no external LLM judge function is supplied (unit tests / offline)."""
    ref_links = request["input"]["reference_chain"]
    ans_links = request["input"]["answer_chain"]
    ans_texts = [f"{link['claim']} {link['evidence_ref']}".lower() for link in ans_links]

    scores: list[dict[str, Any]] = []
    for idx, rlink in enumerate(ref_links):
        rclaim = rlink["claim"].lower().strip()
        rev = rlink["evidence_ref"].lower().strip()
        best = 0.0
        for atext in ans_texts:
            if rclaim and rclaim in atext and (not rev or rev in atext):
                best = 1.0
                break
            rtokens = {w for w in rclaim.split() if len(w) > 3}
            if rtokens:
                overlap = sum(1 for w in rtokens if w in atext) / len(rtokens)
                best = max(best, round(overlap, 4))
        scores.append({"index": idx, "score": best, "weight": 1.0})
    return {"link_scores": scores, "rationale": "offline token overlap judge"}


def chain_score(
    answer_chain: list[dict[str, Any]],
    reference_chain: list[dict[str, Any]],
    *,
    judge_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    judge_model: str | None = None,
) -> tuple[float, dict[str, Any]]:
    """Score `answer_chain` against `reference_chain` in [0.0, 1.0] via the judge request."""
    if not reference_chain:
        return 1.0, {"link_scores": [], "rationale": "empty reference chain"}
    if not answer_chain:
        return 0.0, {"link_scores": [], "rationale": "empty answer chain"}

    req = build_judge_request(answer_chain, reference_chain, judge_model=judge_model)
    fn = judge_fn or default_deterministic_judge
    resp = fn(req)
    score = _weighted_mean(resp.get("link_scores") or [])
    return score, resp


def score_run(
    answer: dict[str, Any],
    case: dict[str, Any],
    *,
    judge_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    pass_threshold: float | None = None,
    judge_model: str | None = None,
) -> dict[str, Any]:
    """Score a single investigation run against an eval case."""
    cfg = load_thresholds()
    threshold = float(pass_threshold if pass_threshold is not None else cfg["pass_threshold"])
    model = judge_model or cfg["judge_model"]

    det_ok, det_reasons = deterministic_check(answer, case)
    ans_chain = answer.get("chain") or []
    ref_chain = case["reference"]["chain"]
    c_score, judge_resp = chain_score(ans_chain, ref_chain, judge_fn=judge_fn, judge_model=model)

    passed = bool(det_ok and c_score >= threshold)
    return {
        "case_id": case["id"],
        "deterministic_ok": det_ok,
        "deterministic_reasons": det_reasons,
        "chain_score": c_score,
        "pass_threshold": threshold,
        "judge_model": model,
        "passed": passed,
        "judge_rationale": judge_resp.get("rationale", ""),
    }
