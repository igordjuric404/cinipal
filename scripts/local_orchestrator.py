#!/usr/bin/env python3
"""Local Devin CLI orchestrator for Cinipal plan tickets.

Runs 2-3 parallel git-worktree workers using `devin -p` with free local SWE-2.1 models,
serializes rebase/tracker/verification/D6 commits to `main`, and escalates to cloud only
after 2 local failures (tracked against the 100 ACU weekly cap).

Standard library only. See docs/local-orchestrator.md for usage instructions.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# Allow running directly as `python3 scripts/local_orchestrator.py`
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from orchestrator.config import OrchestratorConfig  # noqa: E402
from orchestrator.integrator import generate_handover_report  # noqa: E402
from orchestrator.reviewer import run_review_pass  # noqa: E402
from orchestrator.scheduler import (  # noqa: E402
    compute_ready_tickets,
    select_batch,
)
from orchestrator.state import StateStore  # noqa: E402
from orchestrator.supervisor import Orchestrator  # noqa: E402


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _parse_epic_list(values: list[str] | None) -> tuple[str, ...]:
    """Parse repeatable, comma-separated epic args like `--exclude-epic M04,M07`."""
    out: list[str] = []
    for v in values or []:
        out.extend(e.strip() for e in v.split(",") if e.strip())
    return tuple(out)


def _build_config(args: argparse.Namespace) -> OrchestratorConfig:
    only = _parse_epic_list(getattr(args, "only_epic", None))
    fast = bool(getattr(args, "fast", False))
    standard_model = getattr(args, "standard_model", "swe-2-1-medium")
    large_model = "swe-2-1-medium" if fast else getattr(args, "large_model", "swe-2-1-high")
    risky_model = "swe-2-1-high" if fast else getattr(args, "risky_model", "swe-2-1-max")
    timeout_s = min(1800, getattr(args, "timeout", 3600)) if fast else getattr(args, "timeout", 3600)
    raw_idle_timeout = getattr(args, "idle_timeout", None)
    idle_timeout_s = 0 if raw_idle_timeout is None else raw_idle_timeout
    return OrchestratorConfig(
        exclude_epics=_parse_epic_list(getattr(args, "exclude_epic", None)),
        only_epics=only or None,
        allowed_checkpoints=_parse_epic_list(getattr(args, "allow_checkpoint", None)),
        repo_root=Path(args.repo).resolve(),
        max_workers=getattr(args, "workers", 3),
        devin_bin=getattr(args, "devin_bin", "devin"),
        standard_model=standard_model,
        large_model=large_model,
        risky_model=risky_model,
        max_attempts=getattr(args, "max_attempts", 2),
        attempt_timeout_s=timeout_s,
        idle_timeout_s=idle_timeout_s,
        max_transient_retries=getattr(args, "transient_retries", 2),
        heartbeat_interval_s=getattr(args, "heartbeat", 30),
        review_enabled=not getattr(args, "no_review", False),
        review_model=getattr(args, "review_model", "swe-2-1-max"),
        review_batch_size=getattr(args, "review_every", 3),
        review_timeout_s=getattr(args, "review_timeout", 1200),
        weekly_cloud_acu_cap=getattr(args, "cloud_acu_cap", 100.0),
        push_cadence=getattr(args, "push_cadence", "epic"),
        remote_name=getattr(args, "remote", "origin"),
        main_branch=getattr(args, "main_branch", "main"),
        enforce_shared_core=not bool(getattr(args, "allow_shared_core", False)),
        extra_devin_args=list(getattr(args, "devin_arg", None) or []),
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
    if summary.checkpoint:
        print(f"  Checkpoint: {summary.checkpoint} ({summary.checkpoint_ticket})")
    print(f"  Completed: {', '.join(summary.completed) or 'none'}")
    print(f"  Needs attention: {', '.join(summary.failed_needs_attention) or 'none'}")
    if summary.failed_attempts:
        print(f"  Failed attempts: {', '.join(summary.failed_attempts)}")
    if summary.reviews:
        rev_str = ", ".join(f"{r.outcome}({','.join(r.tickets)})" for r in summary.reviews)
        print(f"  Reviews: {rev_str}")
    if summary.report_path:
        print(f"  Report: {summary.report_path}")
    if args.once and summary.failed_attempts:
        return 1
    return 0


def _fmt_elapsed(iso_ts: str) -> str:
    if not iso_ts:
        return "—"
    try:
        started = dt.datetime.fromisoformat(iso_ts)
        delta = max(0, int((dt.datetime.now(dt.timezone.utc) - started).total_seconds()))
    except ValueError:
        return "—"
    mins, secs = divmod(delta, 60)
    hrs, mins = divmod(mins, 60)
    if hrs:
        return f"{hrs}h{mins:02d}m"
    return f"{mins}m{secs:02d}s"


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _render_status(config: OrchestratorConfig, state: StateStore) -> str:
    lines: list[str] = []
    _, tickets, ready_list, errors = compute_ready_tickets(config.repo_root)

    running_recs = [
        (tid, rec) for tid, rec in sorted(state.data["tickets"].items()) if rec.get("status") in ("running", "retrying-transient")
    ]
    active_ids = {tid for tid, rec in running_recs if _pid_alive(rec.get("pid")) or rec.get("status") == "retrying-transient"}

    batch, skipped = select_batch(
        tickets=tickets,
        ready_tickets=ready_list,
        state=state,
        active_ticket_ids=active_ids,
        config=config,
    )

    lines.append(f"Repository: {config.repo_root}")
    lines.append(f"State file: {config.state_file} (updated {state.data.get('updated_at', '—')})")
    if errors:
        lines.append(f"Plan errors: {len(errors)}")

    lines.append(f"\nActive workers ({len(running_recs)}/{config.max_workers}):")
    if running_recs:
        for tid, rec in running_recs:
            pid = rec.get("pid")
            alive = _pid_alive(pid)
            status_tag = "ALIVE" if alive else ("RETRYING" if rec.get("status") == "retrying-transient" else "DEAD-PID!")
            idle_s = int(rec.get("idle_s", 0))
            stall_tag = " [STALL WARNING]" if alive and idle_s >= 120 else ""
            elapsed = _fmt_elapsed(rec.get("started_at", ""))
            phase = rec.get("phase", "working")
            last_line = rec.get("last_log_line", "")
            lines.append(
                f"  RUN   {tid} [{rec.get('model', '?')} attempt={rec.get('attempts', 0)}/{config.max_attempts}] "
                f"phase={phase} pid={pid or '—'}({status_tag}) elapsed={elapsed} idle={idle_s}s{stall_tag}"
            )
            if last_line:
                lines.append(f"        last: {last_line[:120]}")
    else:
        lines.append("  (none currently running)")

    lines.append(f"\nReady tickets: {len(ready_list)} (next batch: {len(batch)})")
    for t, model, tclass in batch:
        lines.append(f"  NEXT  {t['id']} [{t['priority']}] ({tclass} -> {model}) {t['title']}")
    for tid, reason in sorted(skipped.items()):
        lines.append(f"  HOLD  {tid}: {reason}")

    acu = state.data["cloud_acu"]
    pending_rev = state.pending_review_tickets()
    rev_hist = state.data.get("review", {}).get("history", [])
    lines.append(
        f"\nLocal Review Queue (batch threshold: {config.review_batch_size}, model: {config.review_model}): "
        f"{len(pending_rev)} pending ({', '.join(p['ticket_id'] for p in pending_rev) or 'none'}), "
        f"{len(rev_hist)} completed"
    )
    lines.append(
        f"Weekly Cloud ACU Budget ({acu['week_key']}): "
        f"{acu['used_acus']} / {acu['cap_acus']} ACU "
        f"(escalations {'allowed' if state.can_escalate_to_cloud() else 'PAUSED - cap reached'})"
    )

    needs_attn = [
        (tid, rec) for tid, rec in sorted(state.data["tickets"].items()) if rec.get("status") == "needs-attention"
    ]
    if needs_attn:
        lines.append("\nNeeds attention (exhausted local attempts):")
        for tid, rec in needs_attn:
            err_line = (rec.get("last_error") or "").strip().splitlines()[0][:110] if rec.get("last_error") else "—"
            lines.append(
                f"  BLOCK {tid}: model={rec.get('model')} attempts={rec.get('attempts')} err={err_line}"
            )
            lines.append(f"        bundle={rec.get('escalation_bundle', '—')}")

    events = state.read_recent_events(limit=8)
    if events:
        lines.append("\nRecent events:")
        for ev in events:
            ts = str(ev.get("at", ""))[-9:-1]
            lines.append(f"  [{ts}] {ev.get('kind', ''):16s} {ev.get('ticket_id', ''):8s} {ev.get('message', '')[:100]}")

    return "\n".join(lines)


def cmd_status(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    print(_render_status(config, state))
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    config = _build_config(args)
    interval = max(1, int(getattr(args, "interval", 3)))
    try:
        while True:
            state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
            if sys.stdout.isatty():
                print("\033[2J\033[H", end="")
            print(f"=== Cinipal Local Orchestrator Live Dashboard (refresh {interval}s, Ctrl-C to exit) ===")
            print(_render_status(config, state))
            sys.stdout.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        return 0


def cmd_review(args: argparse.Namespace) -> int:
    import datetime as dt

    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    pending = state.pending_review_tickets()
    if not pending:
        print("No pending unreviewed tickets.")
        return 0
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = config.runs_dir / f"manual-review-{run_id}"
    res = run_review_pass(
        config=config,
        state=state,
        pending_tickets=pending,
        trigger_reason=f"manual CLI review ({len(pending)} pending)",
        run_dir=run_dir,
    )
    print(f"Review {res.review_id} finished: outcome={res.outcome} tickets={','.join(res.tickets)}")
    if res.fix_commit_sha:
        print(f"  Fix commit: {res.fix_commit_sha[:12]}")
    if res.error:
        print(f"  Error: {res.error}", file=sys.stderr)
    if res.report_path:
        print(f"  Report: {res.report_path}")
    return 0 if res.outcome != "failed" else 1


def cmd_reconcile_landed(args: argparse.Namespace) -> int:
    """Mark local-state tickets whose ids already have commits on main as completed."""
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    log = subprocess.run(
        ["git", "-C", str(config.repo_root), "log", "--format=%s", config.main_branch],
        capture_output=True,
        text=True,
        check=False,
    )
    landed: list[str] = []
    for line in log.stdout.splitlines():
        m = re.match(r"^(M\d{2}-\d{2})\b", line)
        if m:
            landed.append(m.group(1))
    flipped = state.mark_landed_tickets(sorted(set(landed)))
    print(f"Marked {len(flipped)} local-state tickets as completed (already on {config.main_branch}).")
    if flipped:
        print("  " + ", ".join(flipped))
    return 0


def cmd_reset_ticket(args: argparse.Namespace) -> int:
    config = _build_config(args)
    state = StateStore(config.state_file, weekly_cloud_acu_cap=config.weekly_cloud_acu_cap)
    if state.reset_ticket(args.ticket_id, reason=getattr(args, "reason", "")):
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
    p_run.add_argument("--standard-model", default="swe-2-1-medium", help="SWE-2.1 model slug for standard S/M tickets")
    p_run.add_argument("--large-model", default="swe-2-1-high", help="SWE-2.1 model slug for standard L/XL tickets")
    p_run.add_argument(
        "--risky-model",
        default="swe-2-1-max",
        help="SWE-2.1 model slug for risky core tickets (M01 queue/recovery, M06 redaction, M03 write gate)",
    )
    p_run.add_argument("--max-attempts", type=int, default=2, help="Hard retry cap per ticket (default: 2)")
    p_run.add_argument("--timeout", type=int, default=3600, help="Wall-clock timeout per attempt in seconds (default: 3600)")
    p_run.add_argument(
        "--idle-timeout",
        type=int,
        default=None,
        help=(
            "Kill stalled worker if log has no output for N seconds (opt-in; default disabled because "
            "devin -p often emits output only at completion)"
        ),
    )
    p_run.add_argument(
        "--transient-retries",
        type=int,
        default=2,
        help="Auto-retries on transient connection/rate-limit errors without burning attempts (default: 2)",
    )
    p_run.add_argument("--heartbeat", type=int, default=30, help="Live heartbeat log & status refresh interval in seconds (default: 30)")
    p_run.add_argument(
        "--fast",
        action="store_true",
        help="Speed profile: swe-2-1-medium for standard/large, swe-2-1-high for risky-core, 1800s timeout",
    )
    p_run.add_argument("--review-model", default="swe-2-1-max", help="SWE-2.1 model slug for automated local review passes")
    p_run.add_argument(
        "--review-every",
        type=int,
        default=3,
        help="Trigger a local review pass after every N smaller tickets (big/risky tickets trigger immediately; default: 3)",
    )
    p_run.add_argument("--review-timeout", type=int, default=1200, help="Wall-clock timeout per review pass in seconds (default: 1200)")
    p_run.add_argument("--no-review", action="store_true", help="Disable automated local review passes")
    p_run.add_argument(
        "--push-cadence",
        choices=("epic", "ticket", "never"),
        default="epic",
        help="When to git push origin main (default: epic)",
    )
    p_run.add_argument("--remote", default="origin", help="Git remote name (default: origin)")
    p_run.add_argument("--main-branch", default="main", help="Main branch name (default: main)")
    p_run.add_argument(
        "--exclude-epic",
        action="append",
        default=None,
        metavar="EPIC",
        help="Never schedule tickets of these epics (repeatable or comma-separated, e.g. --exclude-epic M04,M07)",
    )
    p_run.add_argument(
        "--only-epic",
        action="append",
        default=None,
        metavar="EPIC",
        help="Only schedule tickets of these epics (repeatable or comma-separated)",
    )
    p_run.add_argument(
        "--allow-checkpoint",
        action="append",
        default=None,
        metavar="NAME",
        help=(
            "Allow the run to pass a named checkpoint after human review "
            "(repeatable or comma-separated: external-writes, live-paging, m01-durable-recovery)"
        ),
    )
    p_run.add_argument(
        "--allow-shared-core",
        action="store_true",
        help="Allow parallel workers whose tickets mention the same connector/app, api, db, gateway, or control dirs",
    )
    p_run.add_argument(
        "--devin-arg",
        action="append",
        default=None,
        metavar="ARG",
        help="Extra argument forwarded to `devin -p` (repeatable)",
    )
    p_run.add_argument("--max-tickets", type=int, default=None, help="Stop after dispatching N tickets")
    p_run.add_argument("--once", action="store_true", help="Run one parallel batch and exit")
    p_run.add_argument("--dry-run", action="store_true", help="Show which tickets would be scheduled without running")
    p_run.set_defaults(func=cmd_run)

    p_status = sub.add_parser("status", help="Show ready tickets, ACU budget, and failed tickets")
    p_status.add_argument("--workers", type=int, default=3)
    p_status.add_argument("--standard-model", default="swe-2-1-medium")
    p_status.add_argument("--large-model", default="swe-2-1-high")
    p_status.add_argument("--risky-model", default="swe-2-1-max")
    p_status.add_argument("--review-model", default="swe-2-1-max")
    p_status.add_argument("--review-every", type=int, default=3)
    p_status.add_argument("--exclude-epic", action="append", default=None, metavar="EPIC")
    p_status.add_argument("--only-epic", action="append", default=None, metavar="EPIC")
    p_status.set_defaults(func=cmd_status)

    p_watch = sub.add_parser("watch", help="Live-refreshing terminal dashboard of active workers, stalls, blockers, and events")
    p_watch.add_argument("--interval", type=int, default=3, help="Refresh interval in seconds (default: 3)")
    p_watch.add_argument("--workers", type=int, default=3)
    p_watch.add_argument("--standard-model", default="swe-2-1-medium")
    p_watch.add_argument("--large-model", default="swe-2-1-high")
    p_watch.add_argument("--risky-model", default="swe-2-1-max")
    p_watch.add_argument("--review-model", default="swe-2-1-max")
    p_watch.add_argument("--review-every", type=int, default=3)
    p_watch.add_argument("--exclude-epic", action="append", default=None, metavar="EPIC")
    p_watch.add_argument("--only-epic", action="append", default=None, metavar="EPIC")
    p_watch.set_defaults(func=cmd_watch)

    p_rev = sub.add_parser("review", help="Run a local SWE-2.1 Max review pass on all pending unreviewed tickets")
    p_rev.add_argument("--review-model", default="swe-2-1-max", help="SWE-2.1 model slug for review pass")
    p_rev.add_argument("--review-timeout", type=int, default=1200, help="Wall-clock timeout in seconds (default: 1200)")
    p_rev.set_defaults(func=cmd_review)

    p_landed = sub.add_parser(
        "reconcile-landed",
        help="Mark tickets already committed on main as completed in local orchestrator state",
    )
    p_landed.set_defaults(func=cmd_reconcile_landed)

    p_reset = sub.add_parser("reset-ticket", help="Reset a needs-attention ticket so it can be retried")
    p_reset.add_argument("ticket_id", help="Ticket ID (e.g. M01-04)")
    p_reset.add_argument("--reason", default="", help="Why the ticket was reset; preserved in reports")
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
