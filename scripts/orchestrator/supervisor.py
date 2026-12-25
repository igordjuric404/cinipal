"""Main supervisor loop: parallel git worktree worker pool + serialized integrator."""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import (
    CHECKPOINT_AFTER_COMPLETION,
    CHECKPOINT_BEFORE_DISPATCH,
    OrchestratorConfig,
    apply_epic_filter_file,
)
from .integrator import (
    IntegrationLock,
    generate_handover_report,
    integrate_ticket,
    write_escalation_bundle,
)
from .reviewer import ReviewResult, run_review_pass
from .scheduler import compute_ready_tickets, select_batch
from .state import StateStore
from .worker import prepare_worktree, remove_worktree, run_worker_attempt

LOG = logging.getLogger("local_orchestrator")


@dataclass
class RunSummary:
    run_id: str
    completed: list[str] = field(default_factory=list)
    failed_needs_attention: list[str] = field(default_factory=list)
    failed_attempts: list[str] = field(default_factory=list)
    recovered_on_startup: list[str] = field(default_factory=list)
    reviews: list[ReviewResult] = field(default_factory=list)
    report_path: Path | None = None
    stopped_reason: str = ""
    checkpoint: str = ""
    checkpoint_ticket: str = ""


class Orchestrator:
    """Supervisor managing parallel Devin CLI worktree workers and one serialized integrator."""

    def __init__(self, config: OrchestratorConfig, state: StateStore | None = None) -> None:
        self.config = config
        self.state = state or StateStore(
            config.state_file,
            weekly_cloud_acu_cap=config.weekly_cloud_acu_cap,
        )

    def _execute_one(
        self,
        *,
        ticket: dict,
        epic: dict,
        model: str,
        ticket_class: str,
        run_dir: Path,
    ) -> tuple[str, bool, str]:
        """Run one worker attempt (with auto-retry on transient network errors) and pass to integrator."""
        tid = ticket["id"]
        transient_retries = 0

        while True:
            prev = self.state.get_ticket(tid)
            prev_error = prev.get("last_error", "")
            prev_diff = prev.get("last_diff_summary", "")

            # Serialize worktree creation briefly to avoid git worktree metadata races
            with IntegrationLock(self.config.integrate_lock_file):
                worktree_path, branch = prepare_worktree(
                    self.config.repo_root,
                    self.config.worktree_dir,
                    tid,
                    self.config.main_branch,
                )
                attempt = self.state.start_attempt(
                    tid,
                    model=model,
                    ticket_class=ticket_class,
                    worktree_path=worktree_path,
                    branch=branch,
                )

            LOG.info("Starting %s (%s, model=%s, attempt=%d/%d)", tid, ticket_class, model, attempt, self.config.max_attempts)
            self.state.record_event("start", tid, f"model={model} attempt={attempt}/{self.config.max_attempts}")
            wres = run_worker_attempt(
                config=self.config,
                state=self.state,
                ticket=ticket,
                epic=epic,
                model=model,
                ticket_class=ticket_class,
                attempt=attempt,
                worktree_path=worktree_path,
                branch=branch,
                run_dir=run_dir,
                previous_error=prev_error,
                previous_diff_summary=prev_diff,
            )

            if not wres.ok:
                if wres.transient_error and transient_retries < self.config.max_transient_retries:
                    transient_retries += 1
                    backoff = self.config.transient_backoff_s * transient_retries
                    LOG.warning(
                        "Ticket %s hit transient error (%d/%d); backing off %ds and retrying without burning attempt: %s",
                        tid,
                        transient_retries,
                        self.config.max_transient_retries,
                        backoff,
                        wres.error.splitlines()[0][:200],
                    )
                    self.state.record_event(
                        "transient_retry",
                        tid,
                        f"retry {transient_retries}/{self.config.max_transient_retries} in {backoff}s: {wres.error.splitlines()[0][:180]}",
                    )
                    with IntegrationLock(self.config.integrate_lock_file):
                        remove_worktree(self.config.repo_root, worktree_path, branch, delete_branch=True)
                    self.state.rollback_transient_attempt(tid, error=wres.error)
                    if backoff > 0:
                        time.sleep(backoff)
                    continue

                if wres.stalled:
                    self.state.record_event("stalled", tid, wres.error.splitlines()[0][:200])
                return self._handle_failure(
                    ticket=ticket,
                    model=model,
                    ticket_class=ticket_class,
                    attempt=attempt,
                    worktree_path=worktree_path,
                    branch=branch,
                    error=wres.error,
                    diff_summary_text=wres.diff_summary,
                    run_dir=run_dir,
                )

            self.state.update_worker_heartbeat(tid, phase="integrating", last_line="Rebasing & running verification checks", idle_s=0)
            self.state.record_event("integrating", tid, f"attempt={attempt}")
            ires = integrate_ticket(
                config=self.config,
                state=self.state,
                ticket=ticket,
                attempt=attempt,
                worktree_path=worktree_path,
                branch=branch,
                run_dir=run_dir,
            )
            if not ires.ok:
                return self._handle_failure(
                    ticket=ticket,
                    model=model,
                    ticket_class=ticket_class,
                    attempt=attempt,
                    worktree_path=worktree_path,
                    branch=branch,
                    error=ires.error,
                    diff_summary_text=ires.diff_summary,
                    run_dir=run_dir,
                )

            self.state.mark_completed(tid, commit_sha=ires.commit_sha, model=model)
            self.state.record_unreviewed_ticket(
                tid,
                commit_sha=ires.commit_sha,
                size=str(ticket.get("size", "")),
                ticket_class=ticket_class,
                title=ticket.get("title", ""),
            )
            self.state.record_event("completed", tid, f"commit={ires.commit_sha[:8]} pushed={ires.pushed}")
            LOG.info("Integrated %s -> %s (pushed=%s)", tid, ires.commit_sha[:8], ires.pushed)
            return tid, True, ires.commit_sha

    def _handle_failure(
        self,
        *,
        ticket: dict,
        model: str,
        ticket_class: str,
        attempt: int,
        worktree_path: Path,
        branch: str,
        error: str,
        diff_summary_text: str,
        run_dir: Path,
    ) -> tuple[str, bool, str]:
        tid = ticket["id"]
        exhausted = attempt >= self.config.max_attempts
        bundle: Path | None = None
        if exhausted:
            # Keep worktree on final failure for inspection and write cloud escalation bundle
            bundle = write_escalation_bundle(
                config=self.config,
                state=self.state,
                ticket=ticket,
                model=model,
                ticket_class=ticket_class,
                worktree_path=worktree_path,
                branch=branch,
                error=error,
                run_dir=run_dir,
            )
            LOG.warning("Ticket %s exhausted %d attempts -> needs-attention (bundle: %s)", tid, attempt, bundle)
        else:
            # Clean up failed attempt worktree before retry
            with IntegrationLock(self.config.integrate_lock_file):
                remove_worktree(self.config.repo_root, worktree_path, branch, delete_branch=True)
            LOG.warning("Ticket %s attempt %d/%d failed; will retry", tid, attempt, self.config.max_attempts)

        new_status = self.state.mark_attempt_failed(
            tid,
            error=error,
            diff_summary=diff_summary_text,
            max_attempts=self.config.max_attempts,
            escalation_bundle=bundle,
        )
        first_line = (error or "").strip().splitlines()[0][:200] if error else "unknown error"
        self.state.record_event(
            "needs_attention" if new_status == "needs-attention" else "attempt_failed",
            tid,
            f"attempt={attempt}/{self.config.max_attempts}: {first_line}",
        )
        return tid, False, new_status

    def run(self, *, max_tickets: int | None = None, once: bool = False) -> RunSummary:
        """Run the scheduling and worker pool loop until no schedulable tickets remain."""
        run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir = self.config.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        self.state.record_run(run_id)
        self.state.record_event("run_start", "orchestrator", f"run_id={run_id} workers={self.config.max_workers}")

        summary = RunSummary(run_id=run_id)
        summary.recovered_on_startup = self.state.reconcile_on_startup(self.config.max_attempts)
        if summary.recovered_on_startup:
            self.state.record_event("recovered", "orchestrator", f"recovered={','.join(summary.recovered_on_startup)}")

        dispatched_total = 0
        active: dict[concurrent.futures.Future, str] = {}
        last_skipped: dict[str, str] = {}
        last_logged_skip_sig = ""
        checkpoint_stop: tuple[str, str] | None = None

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
            while True:
                epics, tickets, ready_list, plan_errors = compute_ready_tickets(self.config.repo_root)
                if plan_errors:
                    summary.stopped_reason = f"Plan validation errors: {'; '.join(plan_errors)}"
                    LOG.error(summary.stopped_reason)
                    self.state.record_event("error", "orchestrator", summary.stopped_reason)
                    break

                apply_epic_filter_file(self.config)

                if checkpoint_stop is None:
                    for ready_ticket in ready_list:
                        checkpoint_name = CHECKPOINT_BEFORE_DISPATCH.get(ready_ticket["id"])
                        if checkpoint_name and checkpoint_name not in self.config.allowed_checkpoints:
                            checkpoint_stop = (checkpoint_name, ready_ticket["id"])
                            LOG.warning(
                                "Checkpoint %s reached before dispatching %s; no new tickets will be scheduled",
                                checkpoint_name,
                                ready_ticket["id"],
                            )
                            self.state.record_event(
                                "checkpoint",
                                ready_ticket["id"],
                                f"{checkpoint_name}: scheduling paused before dispatch",
                            )
                            break

                can_dispatch_more = checkpoint_stop is None and (max_tickets is None or dispatched_total < max_tickets)
                if can_dispatch_more and len(active) < self.config.max_workers:
                    batch, skipped = select_batch(
                        tickets=tickets,
                        ready_tickets=ready_list,
                        state=self.state,
                        active_ticket_ids=set(active.values()),
                        config=self.config,
                    )
                    last_skipped = skipped
                    if max_tickets is not None:
                        remaining = max_tickets - dispatched_total
                        batch = batch[:remaining]

                    for ticket, model, ticket_class in batch:
                        fut = pool.submit(
                            self._execute_one,
                            ticket=ticket,
                            epic=epics[ticket["epic"]],
                            model=model,
                            ticket_class=ticket_class,
                            run_dir=run_dir,
                        )
                        active[fut] = ticket["id"]
                        dispatched_total += 1

                    # If worker slots are still idle, explain why so Igor isn't left guessing
                    if active and len(active) < self.config.max_workers and skipped:
                        skip_summary = ", ".join(f"{k}({v})" for k, v in list(sorted(skipped.items()))[:4])
                        if skip_summary != last_logged_skip_sig:
                            LOG.info(
                                "Slots %d/%d active (%s); remaining ready tickets held: %s",
                                len(active),
                                self.config.max_workers,
                                ", ".join(active.values()),
                                skip_summary,
                            )
                            last_logged_skip_sig = skip_summary

                self.state.write_live_status(
                    run_id=run_id,
                    active_ticket_ids=list(active.values()),
                    skipped=last_skipped,
                    completed=summary.completed,
                    failed_needs_attention=summary.failed_needs_attention,
                    max_workers=self.config.max_workers,
                )

                if not active:
                    if checkpoint_stop is not None:
                        summary.checkpoint, summary.checkpoint_ticket = checkpoint_stop
                        summary.stopped_reason = (
                            f"checkpoint {checkpoint_stop[0]} reached at {checkpoint_stop[1]}; scheduling paused"
                        )
                        self.state.record_event(
                            "run_paused",
                            checkpoint_stop[1],
                            f"checkpoint={checkpoint_stop[0]} reason={summary.stopped_reason}",
                        )
                    else:
                        summary.stopped_reason = "no schedulable tickets remaining"
                    break

                # Wait with periodic heartbeat instead of blocking silently forever
                done_futs: set[concurrent.futures.Future] = set()
                while not done_futs:
                    done_futs, _ = concurrent.futures.wait(
                        active.keys(),
                        timeout=max(1, self.config.heartbeat_interval_s),
                        return_when=concurrent.futures.FIRST_COMPLETED,
                    )
                    self.state.write_live_status(
                        run_id=run_id,
                        active_ticket_ids=list(active.values()),
                        skipped=last_skipped,
                        completed=summary.completed,
                        failed_needs_attention=summary.failed_needs_attention,
                        max_workers=self.config.max_workers,
                    )
                    if not done_futs:
                        parts = []
                        for tid in active.values():
                            rec = self.state.get_ticket(tid)
                            idle_s = int(rec.get("idle_s", 0))
                            phase = rec.get("phase", "working")
                            flag = " STALL?" if idle_s >= 120 else ""
                            parts.append(f"{tid}[{phase} idle={idle_s}s{flag}]")
                        LOG.info(
                            "Heartbeat (%d/%d active, %d done, %d needs-attn): %s",
                            len(active),
                            self.config.max_workers,
                            len(summary.completed),
                            len(summary.failed_needs_attention),
                            ", ".join(parts),
                        )
                for fut in done_futs:
                    tid = active.pop(fut)
                    try:
                        _, ok, detail = fut.result()
                    except Exception as exc:
                        LOG.exception("Unhandled error in worker for %s", tid)
                        self.state.mark_attempt_failed(
                            tid,
                            error=f"Unhandled worker exception: {exc}",
                            diff_summary="",
                            max_attempts=self.config.max_attempts,
                        )
                        ok, detail = False, "exception"
                    if ok:
                        summary.completed.append(tid)
                        checkpoint_name = CHECKPOINT_AFTER_COMPLETION.get(tid)
                        if (
                            checkpoint_name
                            and checkpoint_name not in self.config.allowed_checkpoints
                            and checkpoint_stop is None
                        ):
                            checkpoint_stop = (checkpoint_name, tid)
                            LOG.warning(
                                "Checkpoint %s reached after completing %s; no new tickets will be scheduled",
                                checkpoint_name,
                                tid,
                            )
                            self.state.record_event(
                                "checkpoint",
                                tid,
                                f"{checkpoint_name}: scheduling paused after completion",
                            )
                    else:
                        summary.failed_attempts.append(tid)
                        if detail == "needs-attention":
                            summary.failed_needs_attention.append(tid)

                if self.config.review_enabled:
                    should_review, reason = self.state.should_trigger_review(self.config.review_batch_size)
                    if should_review:
                        pending = self.state.pending_review_tickets()
                        LOG.info("Starting local review pass (%s): %s", reason, ", ".join(p["ticket_id"] for p in pending))
                        rres = run_review_pass(
                            config=self.config,
                            state=self.state,
                            pending_tickets=pending,
                            trigger_reason=reason,
                            run_dir=run_dir,
                        )
                        summary.reviews.append(rres)
                        LOG.info(
                            "Local review pass %s finished: outcome=%s fix_commit=%s",
                            rres.review_id,
                            rres.outcome,
                            rres.fix_commit_sha[:8] if rres.fix_commit_sha else "none",
                        )

                if once and not active:
                    summary.stopped_reason = "completed single pass (--once)"
                    break

        today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        summary.report_path = generate_handover_report(
            config=self.config,
            state=self.state,
            output_path=run_dir / f"REPORT-{today}.md",
        )
        return summary
