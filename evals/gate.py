"""Change gate on quality, cost, latency, and candidate models (M13-04).

Covers:
- REQ-ENG-180: Run eval set against agent/knowledge changes before shipping.
- REQ-ENG-181: Reject critical-path regressions in quality, cost, latency, or ignored better model.
- REQ-KNW-146: Gate agent/model/architecture changes on eval results.
- REQ-KNW-152: Reject a cost cut that slows p90 latency past the latency limit.
- REQ-KNW-098: Validate environment knowledge (`kb/runbooks/<id>.md`) through the same gate.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_THRESHOLDS = REPO_ROOT / "evals" / "thresholds.yaml"
DEFAULT_CRITICAL = REPO_ROOT / "evals" / "critical.yaml"
DEFAULT_MODELS = REPO_ROOT / "evals" / "models.yaml"
DEFAULT_BASELINE = REPO_ROOT / "evals" / "baseline.json"
DEFAULT_RECORDED = REPO_ROOT / "evals" / "results" / "recorded.json"

_RUNBOOK_PATH_RE = re.compile(r"^kb/runbooks/([^/]+)\.md$")


@dataclass(frozen=True)
class GateDecision:
    passed: bool
    reasons: list[str]
    selected_cases: list[str]


def _enforce_no_codex(models_cfg: dict[str, Any]) -> None:
    if (os.environ.get("AGENT_BACKEND") or "").strip().lower() == "codex":
        raise RuntimeError("Codex backend is verification-only and forbidden in eval gates (D23/D24)")
    for entry in models_cfg.get("models") or []:
        if str(entry.get("backend") or "").strip().lower() == "codex":
            raise RuntimeError("Codex backend is forbidden in evals/models.yaml (D23/D24)")


def load_yaml(path: Path) -> dict[str, Any]:
    return dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def select_cases_for_changes(
    changed_files: Iterable[str],
    available_cases: dict[str, dict[str, Any]],
    *,
    critical_cfg: dict[str, Any],
) -> list[str]:
    """Select eval cases covering `changed_files`.

    - Critical-path files select all cases.
    - `kb/runbooks/<id>.md` selects only cases whose `runbook` matches `<id>`.
    """
    files = [str(f).replace("\\", "/").lstrip("./") for f in changed_files if str(f).strip()]
    if not files:
        return sorted(available_cases.keys())

    patterns = [str(item["pattern"]) for item in (critical_cfg.get("critical_files") or []) if item.get("pattern")]
    for f in files:
        if any(fnmatch.fnmatch(f, pat) for pat in patterns):
            return sorted(available_cases.keys())

    runbook_ids: set[str] = set()
    for f in files:
        m = _RUNBOOK_PATH_RE.match(f)
        if m:
            runbook_ids.add(m.group(1))

    if runbook_ids:
        return sorted(
            cid for cid, meta in available_cases.items()
            if str(meta.get("runbook") or "") in runbook_ids
        )

    return []


def evaluate_gate(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    thresholds: dict[str, Any],
    models_cfg: dict[str, Any],
    selected_cases: list[str] | None = None,
) -> GateDecision:
    """Compare candidate eval results against baseline and thresholds. Never writes baseline.json."""
    _enforce_no_codex(models_cfg)
    reasons: list[str] = []

    base_cases = baseline.get("cases") or {}
    cand_cases = candidate.get("cases") or {}
    case_ids = list(selected_cases) if selected_cases is not None else sorted(base_cases.keys())

    q_cfg = thresholds.get("quality") or {}
    min_pass_rate = float(q_cfg.get("min_pass_rate", 0.80))
    max_drop = float(q_cfg.get("max_pass_rate_drop", 0.05))
    max_cost_pct = float((thresholds.get("cost") or {}).get("max_increase_pct", 15.0))
    lat_cfg = thresholds.get("latency") or {}
    max_p50_pct = float(lat_cfg.get("max_p50_increase_pct", 20.0))
    max_p90_pct = float(lat_cfg.get("max_p90_increase_pct", 20.0))

    for cid in case_ids:
        if cid not in cand_cases:
            reasons.append(f"case {cid!r}: missing from candidate results")
            continue
        b = base_cases.get(cid) or {}
        c = cand_cases[cid]

        c_pass = float(c.get("pass_rate", 0.0))
        b_pass = float(b.get("pass_rate", c_pass))
        if c_pass < min_pass_rate:
            reasons.append(f"case {cid!r}: pass_rate {c_pass:.3f} below floor {min_pass_rate:.3f}")
        if (b_pass - c_pass) > max_drop + 1e-9:
            reasons.append(
                f"case {cid!r}: pass_rate dropped by {b_pass - c_pass:.3f} (limit {max_drop:.3f})"
            )

        b_cost = float(b.get("mean_cost_usd", 0.0))
        c_cost = float(c.get("mean_cost_usd", 0.0))
        if b_cost > 0:
            cost_pct = ((c_cost - b_cost) / b_cost) * 100.0
            if cost_pct > max_cost_pct + 1e-9:
                reasons.append(
                    f"case {cid!r}: cost increased by {cost_pct:.1f}% (limit {max_cost_pct:.1f}%)"
                )

        b_p50 = float(b.get("p50_latency_s", 0.0))
        c_p50 = float(c.get("p50_latency_s", 0.0))
        if b_p50 > 0:
            p50_pct = ((c_p50 - b_p50) / b_p50) * 100.0
            if p50_pct > max_p50_pct + 1e-9:
                reasons.append(
                    f"case {cid!r}: p50 latency increased by {p50_pct:.1f}% (limit {max_p50_pct:.1f}%)"
                )

        b_p90 = float(b.get("p90_latency_s", 0.0))
        c_p90 = float(c.get("p90_latency_s", 0.0))
        if b_p90 > 0:
            p90_pct = ((c_p90 - b_p90) / b_p90) * 100.0
            if p90_pct > max_p90_pct + 1e-9:
                reasons.append(
                    f"case {cid!r}: p90 latency increased by {p90_pct:.1f}% (limit {max_p90_pct:.1f}%)"
                )

    # REQ-ENG-181: Candidate model comparison
    listed_ids = [str(m["id"]) for m in (models_cfg.get("models") or []) if m.get("id")]
    evaluated = candidate.get("evaluated_models") or {}
    selected_model = str(candidate.get("selected_model") or "")
    for mid in listed_ids:
        if mid not in evaluated:
            reasons.append(f"model {mid!r} from models.yaml was not evaluated in this run (REQ-ENG-181)")
    if selected_model and selected_model in evaluated:
        sel = evaluated[selected_model]
        sel_score = float(sel.get("pass_rate", 0.0))
        sel_cost = float(sel.get("mean_cost_usd", 0.0))
        for mid, metrics in evaluated.items():
            if mid == selected_model:
                continue
            m_score = float(metrics.get("pass_rate", 0.0))
            m_cost = float(metrics.get("mean_cost_usd", 0.0))
            if m_score > sel_score + 1e-9:
                reasons.append(
                    f"model {mid!r} has higher pass_rate ({m_score:.3f} > {sel_score:.3f}) than selected {selected_model!r}"
                )
            elif abs(m_score - sel_score) <= 1e-9 and m_cost < sel_cost - 1e-9:
                reasons.append(
                    f"model {mid!r} has lower cost (${m_cost:.4f} < ${sel_cost:.4f}) at equal pass_rate"
                )

    return GateDecision(passed=len(reasons) == 0, reasons=reasons, selected_cases=case_ids)


def write_baseline(candidate_path: Path, baseline_path: Path = DEFAULT_BASELINE) -> None:
    """Only writer of `evals/baseline.json` (invoked by `make eval-baseline`)."""
    data = json.loads(candidate_path.read_text(encoding="utf-8"))
    out = {
        "schema_version": 1,
        "selected_model": data.get("selected_model"),
        "cases": data.get("cases") or {},
    }
    baseline_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


def _git_changed_files(base_ref: str, cwd: Path = REPO_ROOT) -> list[str]:
    proc = subprocess.run(
        ["git", "diff", "--name-only", f"{base_ref}...HEAD"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cinipal M13-04 eval change gate")
    parser.add_argument("--offline", action="store_true", help="Run current deterministic replays without model calls")
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--results", type=Path, help="A model-backed report bound to the current inputs")
    parser.add_argument("--input-digest", action="store_true", help="Print the current model-evaluation input digest")
    parser.add_argument("--historical", action="store_true", help="Compare archived scores for diagnostics")
    parser.add_argument("--thresholds", type=Path, default=DEFAULT_THRESHOLDS)
    parser.add_argument("--critical", type=Path, default=DEFAULT_CRITICAL)
    parser.add_argument("--models", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--base", default=None, help="Git base ref for changed-file selection")
    parser.add_argument("--write-baseline", action="store_true", help="Update baseline.json (make eval-baseline only)")
    args = parser.parse_args(argv)

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    if str(REPO_ROOT / "connector") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "connector"))
    from evals.lib.offline import case_manifest, input_digest, replay_cases

    if args.input_digest:
        print(input_digest(REPO_ROOT))
        return 0
    if args.offline:
        try:
            _enforce_no_codex(load_yaml(args.models))
            cases = replay_cases(REPO_ROOT)
        except (ValueError, RuntimeError) as exc:
            print(f"eval-replay FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"eval-replay PASS ({cases} cases checked; inputs {input_digest(REPO_ROOT)})")
        if args.results is None and not args.write_baseline:
            return 0
    if args.write_baseline:
        write_baseline(args.results or DEFAULT_RECORDED, args.baseline)
        print(f"updated {args.baseline}")
        return 0

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    candidate = json.loads((args.results or DEFAULT_RECORDED).read_text(encoding="utf-8"))
    thresholds = load_yaml(args.thresholds)
    critical = load_yaml(args.critical)
    models_cfg = load_yaml(args.models)

    if not args.historical:
        cases, manifest = case_manifest(REPO_ROOT)
        if candidate.get("input_digest") != input_digest(REPO_ROOT):
            print("eval-gate FAIL: model results do not match the current inputs.", file=sys.stderr)
            return 1
        coverage = candidate.get("case_manifest") or {}
        required = {case_id for case_id, item in manifest.items() if not item.get("model_exclusion")}
        if set(coverage) - set(cases) or not required <= set(coverage) or any(
            score_id not in candidate["cases"] for score_id in coverage.values()
        ):
            print("eval-gate FAIL: model results do not cover the current case manifest.", file=sys.stderr)
            return 1

    selected: list[str] | None = None
    if args.base:
        changed = _git_changed_files(args.base)
        selected = select_cases_for_changes(changed, baseline.get("cases") or {}, critical_cfg=critical)

    decision = evaluate_gate(
        baseline,
        candidate,
        thresholds=thresholds,
        models_cfg=models_cfg,
        selected_cases=selected,
    )
    if decision.passed:
        print(f"eval-gate PASS ({len(decision.selected_cases)} cases checked)")
        return 0
    for reason in decision.reasons:
        print(f"eval-gate FAIL: {reason}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
