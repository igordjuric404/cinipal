"""Automated local Devin CLI review pass on free SWE-2.1 Max.

Triggered after big/risky tickets (size L/XL or risky-core) or after every N smaller
tickets. Runs in an isolated git worktree so all diff guardrails and verification checks
protect `main` identically to regular worker integrations.
"""
from __future__ import annotations

import datetime as dt
import os
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .config import OrchestratorConfig
from .integrator import (
    IntegrationLock,
    _diff_raw_paths,
    _run_verification_gate,
    check_diff_guardrails,
)
from .state import StateStore
from .worker import _commit_dirty_worktree, _git, remove_worktree


@dataclass
class ReviewResult:
    review_id: str
    tickets: list[str] = field(default_factory=list)
    outcome: str = "clean"  # "clean" | "fixed" | "failed"
    model: str = ""
    trigger_reason: str = ""
    fix_commit_sha: str = ""
    log_path: Path | None = None
    export_path: Path | None = None
    report_path: Path | None = None
    error: str = ""


def _prepare_review_worktree(
    repo_root: Path,
    worktree_dir: Path,
    review_id: str,
    main_branch: str,
) -> tuple[Path, str]:
    worktree_dir.mkdir(parents=True, exist_ok=True)
    branch = f"review/{review_id}"
    worktree_path = worktree_dir / f"review-{review_id}"
    remove_worktree(repo_root, worktree_path, branch, delete_branch=True)
    res = _git(repo_root, "worktree", "add", "-b", branch, str(worktree_path), main_branch, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"git worktree add failed for review {review_id}: {res.stderr.strip() or res.stdout.strip()}")
    return worktree_path, branch


def build_review_prompt(
    *,
    repo_root: Path,
    pending_tickets: list[dict],
    trigger_reason: str,
    model: str,
    review_id: str,
) -> str:
    """Build the prompt passed to `devin -p` for the local SWE-2.1 Max review pass."""
    ticket_ids = [t["ticket_id"] for t in pending_tickets]
    claude_path = repo_root / "CLAUDE.md"
    claude_excerpt = ""
    if claude_path.exists():
        raw_claude = claude_path.read_text(encoding="utf-8")
        marker = "## Autonomous build rules"
        if marker in raw_claude:
            claude_excerpt = raw_claude[raw_claude.index(marker):]
        else:
            claude_excerpt = raw_claude[:3000]

    commit_summaries: list[str] = []
    for item in pending_tickets:
        sha = item.get("commit_sha", "")
        stat = ""
        if sha:
            show = _git(repo_root, "show", "--stat", "--format=short", sha, check=False)
            if show.returncode == 0:
                stat = show.stdout.strip()
        commit_summaries.append(
            f"### {item['ticket_id']} [{item.get('size', '?')} / {item.get('ticket_class', '')}] — {item.get('title', '')}\n"
            f"- Commit: `{sha[:12] if sha else 'unknown'}`\n"
            + (f"```text\n{stat[:2000]}\n```" if stat else "")
        )

    parts = [
        f"# Local Orchestrator Code Review Pass — {review_id}",
        "",
        f"- Review ID: `{review_id}`",
        f"- Reviewed Tickets: `{', '.join(ticket_ids)}`",
        f"- Trigger: {trigger_reason}",
        f"- Reviewer model: `{model}`",
        "",
        "## Review Instructions",
        "1. Review the recent commits listed below on `main` for correctness bugs, regressions, "
        "edge cases, security/credential leaks, missing tests, and adherence to `CLAUDE.md`.",
        "2. Inspect the actual diffs with `git show <sha>` as needed.",
        "3. If you find real bugs or missing tests, fix them directly in this worktree and verify "
        "with `env -u BASH_ENV make lint` and `env -u BASH_ENV make test` (or relevant pytest subset).",
        "4. If the commits look clean and need no changes, make NO file edits and exit 0 with a brief summary.",
        "5. Strict rules: do NOT edit `docs/plan/TRACKER.md`, do NOT touch `.env`/credentials/secrets, "
        "do NOT modify locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`), and do NOT run `git push`.",
        "",
        "## Commits Under Review",
        *commit_summaries,
        "",
    ]
    if claude_excerpt:
        parts += ["## Repository Rules (CLAUDE.md)", claude_excerpt.strip(), ""]
    return "\n".join(parts) + "\n"


def _write_review_report(
    *,
    report_path: Path,
    result: ReviewResult,
    log_tail: str,
) -> None:
    lines = [
        f"# Local Review Pass — {result.review_id}",
        "",
        f"- **Tickets reviewed:** {', '.join(result.tickets)}",
        f"- **Trigger:** {result.trigger_reason}",
        f"- **Model:** `{result.model}`",
        f"- **Outcome:** `{result.outcome}`",
    ]
    if result.fix_commit_sha:
        lines.append(f"- **Fix commit on main:** `{result.fix_commit_sha[:12]}`")
    if result.error:
        lines += ["", "## Error", "```text", result.error[:4000], "```"]
    if log_tail:
        lines += ["", "## Reviewer Output (tail)", "```text", log_tail[:4000], "```"]
    lines.append("")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")


def run_review_pass(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    pending_tickets: list[dict],
    trigger_reason: str,
    run_dir: Path,
) -> ReviewResult:
    """Run a serialized local SWE-2.1 Max review pass in an isolated git worktree."""
    review_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    ticket_ids = [t["ticket_id"] for t in pending_tickets]
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt_path = run_dir / f"review-{review_id}-prompt.md"
    log_path = run_dir / f"review-{review_id}.log"
    export_path = run_dir / f"review-{review_id}-atif.json"
    checks_log = run_dir / f"review-{review_id}-checks.log"
    report_path = run_dir / f"review-{review_id}.md"

    result = ReviewResult(
        review_id=review_id,
        tickets=ticket_ids,
        model=config.review_model,
        trigger_reason=trigger_reason,
        log_path=log_path,
        export_path=export_path,
        report_path=report_path,
    )

    with IntegrationLock(config.integrate_lock_file):
        worktree_path, branch = _prepare_review_worktree(
            config.repo_root,
            config.worktree_dir,
            review_id,
            config.main_branch,
        )
        try:
            prompt_text = build_review_prompt(
                repo_root=config.repo_root,
                pending_tickets=pending_tickets,
                trigger_reason=trigger_reason,
                model=config.review_model,
                review_id=review_id,
            )
            prompt_path.write_text(prompt_text, encoding="utf-8")

            cmd = [
                config.devin_bin,
                "-p",
                "--prompt-file",
                str(prompt_path),
                "--model",
                config.review_model,
                "--permission-mode",
                "bypass",
                "--respect-workspace-trust",
                "false",
                "--export",
                str(export_path),
                *config.extra_devin_args,
            ]

            timed_out = False
            returncode = -1
            with log_path.open("w", encoding="utf-8") as log_fh:
                try:
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(worktree_path),
                        stdout=log_fh,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                        text=True,
                    )
                except OSError as exc:
                    result.outcome = "failed"
                    result.error = f"Failed to start Devin CLI ({config.devin_bin}): {exc}"
                    log_fh.write(result.error + "\n")
                    _finalize_review(state, result, "")
                    return result

                try:
                    returncode = proc.wait(timeout=config.review_timeout_s)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    result.outcome = "failed"
                    result.error = f"Review pass exceeded timeout ({config.review_timeout_s}s); killed process group."
                    log_fh.write(f"\n[orchestrator] {result.error}\n")
                    log_fh.flush()
                    try:
                        os.killpg(proc.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(proc.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        proc.wait(timeout=5)

            log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]

            if timed_out or returncode != 0:
                result.outcome = "failed"
                if not result.error:
                    result.error = f"Reviewer CLI exited with code {returncode}."
                _finalize_review(state, result, log_tail)
                return result

            commit_err = _commit_dirty_worktree(worktree_path, f"review-{review_id}")
            if commit_err:
                result.outcome = "failed"
                result.error = commit_err
                _finalize_review(state, result, log_tail)
                return result

            ok_paths, changed_paths, diff_err = _diff_raw_paths(worktree_path, config.main_branch, branch)
            if not ok_paths:
                result.outcome = "failed"
                result.error = f"Could not inspect review diff: {diff_err}"
                _finalize_review(state, result, log_tail)
                return result

            if not changed_paths:
                result.outcome = "clean"
                _finalize_review(state, result, log_tail)
                return result

            # Reviewer made fixes: enforce full diff guardrails and verification gate before committing to main
            violations = check_diff_guardrails(
                worktree_path=worktree_path,
                main_branch=config.main_branch,
                branch=branch,
                ticket={"_text": ""},
            )
            if violations:
                result.outcome = "failed"
                result.error = "Review fix guardrail violation(s):\n- " + "\n- ".join(violations)
                _finalize_review(state, result, log_tail)
                return result

            ok_checks, check_err = _run_verification_gate(
                config=config,
                worktree_path=worktree_path,
                checks_log=checks_log,
            )
            if not ok_checks:
                result.outcome = "failed"
                result.error = f"Review fix verification gate failed:\n{check_err}"
                _finalize_review(state, result, log_tail)
                return result

            head_branch = _git(config.repo_root, "rev-parse", "--abbrev-ref", "HEAD", check=True).stdout.strip()
            if head_branch != config.main_branch:
                _git(config.repo_root, "checkout", config.main_branch, check=True)

            merge_res = _git(config.repo_root, "merge", "--squash", branch, check=False)
            if merge_res.returncode != 0:
                _git(config.repo_root, "reset", "--hard", "HEAD", check=False)
                result.outcome = "failed"
                result.error = f"Squash merge of review fix failed:\n{merge_res.stderr or merge_res.stdout}"
                _finalize_review(state, result, log_tail)
                return result

            commit_msg = f"review: fix findings for {', '.join(ticket_ids)}"
            commit_res = _git(config.repo_root, "commit", "-m", commit_msg, check=False)
            if commit_res.returncode != 0:
                _git(config.repo_root, "reset", "--hard", "HEAD", check=False)
                result.outcome = "failed"
                result.error = f"Commit of review fix failed:\n{commit_res.stderr or commit_res.stdout}"
                _finalize_review(state, result, log_tail)
                return result

            result.fix_commit_sha = _git(config.repo_root, "rev-parse", "HEAD", check=True).stdout.strip()
            result.outcome = "fixed"
            _finalize_review(state, result, log_tail)
            return result
        finally:
            remove_worktree(config.repo_root, worktree_path, branch, delete_branch=True)


def _finalize_review(state: StateStore, result: ReviewResult, log_tail: str) -> None:
    if result.report_path is not None:
        _write_review_report(report_path=result.report_path, result=result, log_tail=log_tail)
    state.record_review_result(
        review_id=result.review_id,
        tickets=result.tickets,
        outcome=result.outcome,
        model=result.model,
        report_path=result.report_path,
        fix_commit_sha=result.fix_commit_sha,
        error=result.error,
    )
