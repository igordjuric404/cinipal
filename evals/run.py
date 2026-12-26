#!/usr/bin/env python3
"""Repeated-run eval matrix runner (M13-03).

Wraps Promptfoo / recorded results, enforces the Codex verification-only guard,
scores each run with `evals/score.py`, computes 95% Wilson intervals via `evals/stats.py`,
and writes a structured JSON report under `evals/reports/<UTC>.json`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "connector") not in sys.path:
    sys.path.insert(0, str(ROOT / "connector"))

from evals.lib.cases import DEFAULT_CASES_DIR, load_cases  # noqa: E402
from evals.score import load_thresholds, score_run  # noqa: E402
from evals.stats import summarize_runs  # noqa: E402

REPORTS_DIR = ROOT / "evals" / "reports"


def _guard_backend() -> None:
    """Refuse multi-run evals on verification-only backends (Codex)."""
    backend = os.environ.get("AGENT_BACKEND", "claude").strip().lower()
    if backend == "codex":
        print("Codex is verification-only: no benchmarks", file=sys.stderr)
        raise SystemExit(3)


def run_eval_matrix(
    *,
    case_ids: list[str] | None = None,
    runs: int = 5,
    recorded_results: dict[str, list[dict[str, Any]]] | None = None,
    cases_dir: Path = DEFAULT_CASES_DIR,
    reports_dir: Path = REPORTS_DIR,
    judge_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], Path]:
    """Execute or replay `runs` per selected approved case and write `evals/reports/<UTC>.json`."""
    _guard_backend()
    if runs < 1:
        raise ValueError("runs must be >= 1")

    all_cases = load_cases(cases_dir, approved_only=True)
    if case_ids and case_ids != ["all"]:
        wanted = set(case_ids)
        selected = [c for c in all_cases if c["id"] in wanted]
        missing = wanted - {c["id"] for c in selected}
        if missing:
            raise ValueError(f"Unknown or unapproved case id(s): {', '.join(sorted(missing))}")
    else:
        selected = all_cases

    cfg = load_thresholds()
    records: list[dict[str, Any]] = []
    for case in selected:
        cid = case["id"]
        answers = (recorded_results or {}).get(cid) or []
        for run_idx in range(runs):
            ans = answers[run_idx] if run_idx < len(answers) else (answers[-1] if answers else {})
            scored = score_run(
                ans,
                case,
                judge_fn=judge_fn,
                pass_threshold=cfg["pass_threshold"],
                judge_model=cfg["judge_model"],
            )
            scored["run_index"] = run_idx + 1
            records.append(scored)

    stats = summarize_runs(records, case_count=len(selected), runs_per_case=runs)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report: dict[str, Any] = {
        "generated_at": ts,
        "mode": "recorded" if recorded_results is not None else "live",
        "judge_model": cfg["judge_model"],
        "pass_threshold": cfg["pass_threshold"],
        "calibrated": bool(cfg["calibrated"]),
        "calibration_status": "calibrated" if cfg["calibrated"] else "uncalibrated (default 0.8)",
        "runs_per_case": runs,
        "case_count": len(selected),
        "summary": stats,
        "runs": records,
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{ts}.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report, out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run or score Cinipal repeated-run evals (M13-03).")
    parser.add_argument("--cases", default="all", help="Comma-separated case ids or 'all'")
    parser.add_argument("--runs", type=int, default=5, help="Runs per case (default: 5)")
    parser.add_argument("--results", type=Path, help="Recorded results JSON file ({case_id: [answers...]})")
    args = parser.parse_args(argv)

    case_ids = ["all"] if args.cases.strip() == "all" else [c.strip() for c in args.cases.split(",") if c.strip()]
    recorded = json.loads(args.results.read_text(encoding="utf-8")) if args.results else {}
    report, path = run_eval_matrix(case_ids=case_ids, runs=args.runs, recorded_results=recorded)
    print(
        f"Wrote {path}: {report['summary']['passed_runs']}/{report['summary']['total_runs']} passed "
        f"(accuracy={report['summary']['accuracy']:.3f}, 95% CI=[{report['summary']['ci95_low']:.3f}, {report['summary']['ci95_high']:.3f}])"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
