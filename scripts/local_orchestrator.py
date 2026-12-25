#!/usr/bin/env python3
"""Local Devin CLI orchestrator for Cinipal plan tickets.

Runs 2-3 parallel git-worktree workers using `devin -p` with free local SWE-2.1 models,
serializes rebase/tracker/verification/D6 commits to `main`, enforces Igor's 3 checkpoints,
and escalates to cloud only after 2 local failures (tracked against the 100 ACU weekly cap).

Standard library only. See docs/local-orchestrator.md for usage instructions.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

# Allow running directly as `python3 scripts/local_orchestrator.py`
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from orchestrator.config import (  # noqa: E402
    CHECKPOINTS,
    OrchestratorConfig,
    resolve_checkpoint_id,
)
from orchestrator.integrator import generate_handover_report  # noqa: E402
from orchestrator.scheduler import (  # noqa: E402
    compute_ready_tickets,
    evaluate_checkpoints,
    select_batch,
)
from orchestrator.state import StateStore  # noqa: E402
from orchestrator.supervisor import Orchestrator  # noqa: E402


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _build_config(args: argparse.Namespace) -> OrchestratorConfig:
    return OrchestratorConfig(
        repo_root=Path(args.repo).resolve(),
        max_workers=getattr(args, "workers", 3),
        devin_bin=getattr(args, "devin_bin", "devin"),
        standard_model=getattr(args, "standard_model", "swe-2.1-medium"),
        large_model=getattr(args, "large_model", "swe-2.1-high"),
        risky_model=getattr(args, "risky_model", "swe-2.1-max"),
        max_attempts=getattr(args, "max_attempts", 2),
        attempt_timeout_s=getattr(args, "timeout", 1500),
        weekly_cloud_acu_cap=getattr(args, "cloud_acu_cap", 100.0),
        push_cadence=getattr(args, "push_cadence", "epic"),
        remote_name=getattr(args, "remote", "origin"),
        main_branch=getattr(args, "main_branch", "main"),
    )


def cmd_run(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)

    if args.dry_run:
        _, tickets, ready_list, errors = compute_ready_tickets(config.repo_root)
        if errors:
            for err in errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        evaluate_checkpoints(tickets, state)
        batch, skipped = select_batch(
            tickets=tickets,
            ready_tickets=ready_list,
            state=state,
            active_ticket_ids=set(),
            config=config,
        )
        print(f"Dry run (max_workers={config.max_workers}, push_cadence={config.push_cadence}):")
        if batch:
            for t, model, tclass in batch:
                print(f"  WOULD RUN {t['id']} [{t['priority']} {t['size']}] ({tclass} -> {model}) — {t['title']}")
        else:
            print("  No tickets eligible to run.")
        if skipped:
            print("Skipped ready tickets:")
            for tid, reason in sorted(skipped.items()):
                print(f"  SKIP {tid}: {reason}")
        return 0

    orch = Orchestrator(config, state=state)
    summary = orch.run(max_tickets=args.max_tickets, once=args.once)
    print(f"Run {summary.run_id} finished: {summary.stopped_reason}")
    print(f"  Completed: {', '.join(summary.completed) or 'none'}")
    print(f"  Needs attention: {', '.join(summary.failed_needs_attention) or 'none'}")
    if summary.triggered_checkpoints:
        print(f"  Checkpoints waiting for approval: {', '.join(summary.triggered_checkpoints)}")
    if summary.report_path:
        print(f"  Report: {summary.report_path}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    _, tickets, ready_list, errors = compute_ready_tickets(config.repo_root)
    evaluate_checkpoints(tickets, state)

    batch, skipped = select_batch(
        tickets=tickets,
        ready_tickets=ready_list,
        state=state,
        active_ticket_ids=set(),
        config=config,
    )

    print(f"Repository: {config.repo_root}")
    print(f"State file: {config.state_file}")
    if errors:
        print(f"Plan errors: {len(errors)}")
    print(f"Ready tickets: {len(ready_list)} (next batch: {len(batch)})")
    for t, model, tclass in batch:
        print(f"  NEXT  {t['id']} [{t['priority']}] ({tclass} -> {model}) {t['title']}")
    for tid, reason in sorted(skipped.items()):
        print(f"  HOLD  {tid}: {reason}")

    print("\nCheckpoints:")
    for cp in CHECKPOINTS:
        rec = state.data["checkpoints"][cp.id]
        print(f"  {cp.id}: {rec['status']} ({cp.title})")

    acu = state.data["cloud_acu"]
    print(
        f"\nWeekly Cloud ACU Budget ({acu['week_key']}): "
        f"{acu['used_acus']} / {acu['cap_acus']} ACU "
        f"(escalations {'allowed' if state.can_escalate_to_cloud() else 'PAUSED - cap reached'})"
    )

    needs_attn = [
        (tid, rec) for tid, rec in sorted(state.data["tickets"].items()) if rec.get("status") == "needs-attention"
    ]
    if needs_attn:
        print("\nNeeds attention (exhausted local attempts):")
        for tid, rec in needs_attn:
            print(f"  {tid}: model={rec.get('model')} attempts={rec.get('attempts')} bundle={rec.get('escalation_bundle', '—')}")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    try:
        cp_id = resolve_checkpoint_id(args.checkpoint)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    state.approve_checkpoint(cp_id, note=args.note or "")
    print(f"Approved {cp_id}.")
    return 0


def cmd_reset_ticket(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    if state.reset_ticket(args.ticket_id):
        print(f"Reset local state for {args.ticket_id}.")
        return 0
    print(f"Ticket {args.ticket_id} not found in local state.", file=sys.stderr)
    return 1


def cmd_record_cloud_acu(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    acu = state.record_cloud_acu(args.ticket_id, args.acus, note=args.note or "")
    print(
        f"Recorded {args.acus} ACU for {args.ticket_id}. "
        f"Week {acu['week_key']}: {acu['used_acus']}/{acu['cap_acus']} ACU."
    )
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    out = Path(args.output).resolve() if args.output else None
    path = generate_handover_report(config=config, state=state, output_path=out)
    print(f"Wrote handover report: {path}")
    return 0


def cmd_discover_models(args: argparse.Namespace) -> int:
    res = subprocess.run(
        [args.devin_bin, "models", "list", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        print(f"ERROR running `{args.devin_bin} models list --format json`:\n{res.stderr or res.stdout}", file=sys.stderr)
        return res.returncode or 1
    try:
        parsed = json.loads(res.stdout)
        print(json.dumps(parsed, indent=2))
    except json.JSONDecodeError:
        print(res.stdout)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="local_orchestrator.py",
        description="Local Devin CLI orchestrator for Cinipal plan tickets.",
    )
    p.add_argument("--repo", default=str(_default_repo_root()), help="Path to the cinipal git repository")
    p.add_argument("--devin-bin", default="devin", help="Path or name of the Devin CLI binary")
    p.add_argument("--cloud-acu-cap", type=float, default=100.0, help="Weekly cloud escalation ACU cap (default: 100)")
    p.add_argument("--verbose", "-v", action="store_true", help="Enable verbose logging")

    sub = p.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run the parallel worktree worker pool and serialized integrator")
    p_run.add_argument("--workers", type=int, default=3, help="Number of parallel git worktree workers (default: 3)")
    p_run.add_argument("--standard-model", default="swe-2.1-medium", help="SWE-2.1 model slug for standard S/M tickets")
    p_run.add_argument("--large-model", default="swe-2.1-high", help="SWE-2.1 model slug for standard L/XL tickets")
    p_run.add_argument(
        "--risky-model",
        default="swe-2.1-max",
        help="SWE-2.1 model slug for risky core tickets (M01 queue/recovery, M06 redaction, M03 write gate)",
    )
    p_run.add_argument("--max-attempts", type=int, default=2, help="Hard retry cap per ticket (default: 2)")
    p_run.add_argument("--timeout", type=int, default=1500, help="Wall-clock timeout per attempt in seconds (default: 1500)")
    p_run.add_argument(
        "--push-cadence",
        choices=("epic", "ticket", "never"),
        default="epic",
        help="When to git push origin main (default: epic)",
    )
    p_run.add_argument("--remote", default="origin", help="Git remote name (default: origin)")
    p_run.add_argument("--main-branch", default="main", help="Main branch name (default: main)")
    p_run.add_argument("--max-tickets", type=int, default=None, help="Stop after dispatching N tickets")
    p_run.add_argument("--once", action="store_true", help="Run one parallel batch and exit")
    p_run.add_argument("--dry-run", action="store_true", help="Show which tickets would be scheduled without running")
    p_run.set_defaults(func=cmd_run)

    p_status = sub.add_parser("status", help="Show ready tickets, checkpoints, ACU budget, and failed tickets")
    p_status.add_argument("--workers", type=int, default=3)
    p_status.add_argument("--standard-model", default="swe-2.1-medium")
    p_status.add_argument("--large-model", default="swe-2.1-high")
    p_status.add_argument("--risky-model", default="swe-2.1-max")
    p_status.set_defaults(func=cmd_status)

    p_approve = sub.add_parser("approve", help="Approve one of the 3 human checkpoints (e.g. 1, 2, 3, or full id)")
    p_approve.add_argument("checkpoint", help="Checkpoint id or alias (1/m01, 2/m03, 3/m08)")
    p_approve.add_argument("--note", default="", help="Optional approval note")
    p_approve.set_defaults(func=cmd_approve)

    p_reset = sub.add_parser("reset-ticket", help="Reset a needs-attention ticket so it can be retried")
    p_reset.add_argument("ticket_id", help="Ticket ID (e.g. M01-04)")
    p_reset.set_defaults(func=cmd_reset_ticket)

    p_acu = sub.add_parser("record-cloud-acu", help="Record ACUs spent on a cloud escalation")
    p_acu.add_argument("ticket_id", help="Escalated ticket ID")
    p_acu.add_argument("acus", type=float, help="ACUs consumed")
    p_acu.add_argument("--note", default="", help="Optional note (e.g. session URL)")
    p_acu.set_defaults(func=cmd_record_cloud_acu)

    p_rep = sub.add_parser("report", help="Generate a REPORT-<date>.md handover summary")
    p_rep.add_argument("--output", default=None, help="Output file path (default: .local-orchestrator/REPORT-<date>.md)")
    p_rep.set_defaults(func=cmd_report)

    p_disc = sub.add_parser("discover-models", help="Run `devin models list --format json` to verify SWE-2.1 slugs")
    p_disc.set_defaults(func=cmd_discover_models)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
