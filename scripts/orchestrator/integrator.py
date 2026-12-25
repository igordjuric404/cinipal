"""Serialized integrator: mutex lock, diff guardrails, rebase, tracker update, checks, D6 commit, push."""
from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import LOCKED_PREFIXES, OrchestratorConfig, is_credential_path
from .scheduler import load_plan_state
from .state import StateStore
from .worker import diff_summary, remove_worktree


@dataclass
class IntegrationResult:
    ok: bool
    ticket_id: str
    commit_sha: str = ""
    pushed: bool = False
    error: str = ""
    diff_summary: str = ""
    checks_log: Path | None = None


class IntegrationLock:
    """Process- and thread-safe exclusive file lock (.local-orchestrator/integrate.lock)."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = Path(lock_path)
        self._fd: int | None = None

    def __enter__(self) -> IntegrationLock:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(self._fd, fcntl.LOCK_EX)
        os.ftruncate(self._fd, 0)
        os.write(self._fd, f"{os.getpid()}\n".encode("ascii"))
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None


def _git(repo_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=check,
    )


def ticket_allows_lock_update(ticket: dict) -> bool:
    """Return True only when the ticket text explicitly authorizes updating locked files."""
    text = ticket.get("_text", "")
    return bool(re.search(r"(make lock|LOCK\.sha256|renew.*lock|update.*locked file)", text, re.IGNORECASE))


def _diff_raw_paths(worktree_path: Path, main_branch: str, branch: str) -> tuple[bool, list[str], str]:
    """Return raw unquoted paths changed on branch since its merge-base with main_branch."""
    res = _git(
        worktree_path,
        "diff",
        "-z",
        "--no-renames",
        "--name-only",
        f"{main_branch}...{branch}",
        check=False,
    )
    if res.returncode != 0:
        return False, [], res.stderr.strip() or res.stdout.strip()
    paths = [p for p in res.stdout.split("\0") if p]
    return True, paths, ""


def check_diff_guardrails(
    *,
    worktree_path: Path,
    main_branch: str,
    branch: str,
    ticket: dict,
) -> list[str]:
    """Mitigate `--permission-mode bypass` by rejecting unsafe worker diffs before integration."""
    ok, changed, err = _diff_raw_paths(worktree_path, main_branch, branch)
    if not ok:
        return [f"Could not inspect diff: {err}"]

    if not changed:
        return ["Worker produced no changed files."]

    allow_locked = ticket_allows_lock_update(ticket)
    violations: list[str] = []
    wt_resolved = worktree_path.resolve()

    for rel in changed:
        norm = rel.replace("\\", "/")
        if norm.startswith("/") or ".." in Path(norm).parts:
            violations.append(f"Path outside repository: {rel}")
            continue
        if norm == "docs/plan/TRACKER.md":
            violations.append("Workers must not edit docs/plan/TRACKER.md (owned by integrator).")
            continue
        if is_credential_path(norm):
            violations.append(f"Forbidden secret/env file in diff: {rel}")
            continue
        if not allow_locked and any(norm.startswith(prefix) for prefix in LOCKED_PREFIXES):
            violations.append(f"Locked file modified without ticket authorization: {rel}")
            continue
        full = worktree_path / norm
        if full.is_symlink():
            target = full.resolve()
            try:
                target.relative_to(wt_resolved)
            except ValueError:
                violations.append(f"Symlink points outside repository: {rel} -> {target}")

    return violations


def verify_lock_sha256(worktree_path: Path) -> tuple[bool, str]:
    """Verify e2e/LOCK.sha256 using SHA-256 (cross-platform match for `shasum -a 256 -c`)."""
    lock_file = worktree_path / "e2e" / "LOCK.sha256"
    if not lock_file.exists():
        return True, "LOCK.sha256 not present; skipped."
    mismatches: list[str] = []
    checked = 0
    for lineno, raw in enumerate(lock_file.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+)$", line)
        if not m:
            mismatches.append(f"LOCK.sha256:{lineno}: malformed entry")
            continue
        expected, rel_path = m.group(1).lower(), m.group(2)
        target = worktree_path / rel_path
        if not target.exists():
            mismatches.append(f"{rel_path}: MISSING")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            mismatches.append(f"{rel_path}: FAILED")
        checked += 1
    if mismatches:
        return False, "LOCK.sha256 check failed:\n" + "\n".join(mismatches)
    return True, f"LOCK.sha256 OK ({checked} files verified)"


def update_ticket_status_done(ticket_file: Path) -> None:
    """Update `status: ...` to `status: done` in a ticket's YAML front matter."""
    text = ticket_file.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{ticket_file}: missing YAML front matter")
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        raise ValueError(f"{ticket_file}: malformed YAML front matter")
    fm, body = parts[1], parts[2]
    new_fm, count = re.subn(r"^(status:\s*)(\S+)(.*)$", r"\1done\3", fm, count=1, flags=re.M)
    if count == 0:
        raise ValueError(f"{ticket_file}: missing status field in front matter")
    ticket_file.write_text(f"---\n{new_fm}---\n{body}", encoding="utf-8")


def append_tracker_activity_log(
    tracker_file: Path,
    ticket_id: str,
    title: str = "",
    date_str: str | None = None,
) -> None:
    """Append one row to docs/plan/TRACKER.md under `## Activity log`."""
    date_str = date_str or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    entry = f"{ticket_id} done" + (f" ({title})" if title else "")
    row = f"| {date_str} | local-orchestrator | {entry} |"
    text = tracker_file.read_text(encoding="utf-8")
    if not text.endswith("\n"):
        text += "\n"
    text += row + "\n"
    tracker_file.write_text(text, encoding="utf-8")


def _run_verification_gate(
    *,
    config: OrchestratorConfig,
    worktree_path: Path,
    checks_log: Path,
) -> tuple[bool, str]:
    """Run plan check, LOCK.sha256 check, lint, and unit tests in the rebased worktree."""
    outputs: list[str] = []

    def _run_cmd(label: str, cmd: list[str]) -> tuple[bool, str]:
        env = os.environ.copy()
        env.pop("BASH_ENV", None)
        res = subprocess.run(
            cmd,
            cwd=str(worktree_path),
            capture_output=True,
            text=True,
            env=env,
        )
        block = f"=== {label}: {' '.join(cmd)} (rc={res.returncode}) ===\n{res.stdout}{res.stderr}\n"
        outputs.append(block)
        return res.returncode == 0, block

    ok_all = True
    first_error = ""

    if config.run_plan_check:
        ok, block = _run_cmd("plan", [sys.executable, "-I", "scripts/plan.py"])
        if not ok:
            ok_all = False
            first_error = first_error or block

    if ok_all and config.run_lock_check:
        ok, msg = verify_lock_sha256(worktree_path)
        block = f"=== lock: e2e/LOCK.sha256 ===\n{msg}\n"
        outputs.append(block)
        if not ok:
            ok_all = False
            first_error = first_error or block

    commands = (
        config.check_commands
        if config.check_commands is not None
        else [
            ["make", "lint"],
            ["make", "test"],
        ]
    )
    if ok_all:
        for idx, cmd in enumerate(commands, start=1):
            ok, block = _run_cmd(f"check-{idx}", cmd)
            if not ok:
                ok_all = False
                first_error = first_error or block
                break

    checks_log.parent.mkdir(parents=True, exist_ok=True)
    checks_log.write_text("\n".join(outputs), encoding="utf-8")
    return ok_all, first_error


def _epic_is_complete(repo_root: Path, epic_id: str) -> bool:
    _, tickets, _, errors = load_plan_state(repo_root)
    if errors:
        return False
    epic_tickets = [t for t in tickets.values() if t["epic"] == epic_id and t["status"] != "dropped"]
    return bool(epic_tickets) and all(t["status"] == "done" for t in epic_tickets)


def _maybe_push(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    epic_id: str,
) -> tuple[bool, str]:
    if config.push_cadence == "never":
        return False, ""
    should_push = False
    if config.push_cadence == "ticket":
        should_push = True
    elif config.push_cadence == "epic":
        if epic_id not in state.data.get("pushed_epics", []) and _epic_is_complete(config.repo_root, epic_id):
            should_push = True
    if not should_push:
        return False, ""
    res = _git(config.repo_root, "push", config.remote_name, config.main_branch, check=False)
    if res.returncode != 0:
        return False, res.stderr.strip() or res.stdout.strip()
    if config.push_cadence == "epic":
        state.mark_epic_pushed(epic_id)
    return True, ""


def integrate_ticket(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    ticket: dict,
    attempt: int,
    worktree_path: Path,
    branch: str,
    run_dir: Path,
) -> IntegrationResult:
    """Serialized integration: guardrails -> rebase -> tracker update -> checks -> D6 commit -> push."""
    tid = ticket["id"]
    checks_log = run_dir / f"{tid}-attempt-{attempt}-checks.log"

    with IntegrationLock(config.integrate_lock_file):
        summary = diff_summary(worktree_path, config.main_branch, branch)

        # 1. Diff guardrails before touching main or running checks
        violations = check_diff_guardrails(
            worktree_path=worktree_path,
            main_branch=config.main_branch,
            branch=branch,
            ticket=ticket,
        )
        if violations:
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error="Diff guardrail violation(s):\n- " + "\n- ".join(violations),
                diff_summary=summary,
                checks_log=checks_log,
            )

        # 2. Rebase work/<ticket-id> onto latest main
        rebase = _git(worktree_path, "rebase", config.main_branch, check=False)
        if rebase.returncode != 0:
            _git(worktree_path, "rebase", "--abort", check=False)
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error=f"Rebase onto {config.main_branch} failed (conflicts):\n{rebase.stdout}\n{rebase.stderr}".strip(),
                diff_summary=summary,
                checks_log=checks_log,
            )

        # 3. Update ticket front matter to status: done & append TRACKER.md Activity log
        ticket_file = worktree_path / "docs" / "plan" / ticket["_path"]
        tracker_file = worktree_path / "docs" / "plan" / "TRACKER.md"
        try:
            update_ticket_status_done(ticket_file)
            append_tracker_activity_log(tracker_file, tid, ticket.get("title", ""))
        except Exception as exc:
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error=f"Failed updating ticket/tracker metadata: {exc}",
                diff_summary=summary,
                checks_log=checks_log,
            )

        # 4. Regenerate TRACKER.md via scripts/plan.py --write and verify exit code 0
        if config.run_plan_check:
            plan_write = subprocess.run(
                [sys.executable, "-I", "scripts/plan.py", "--write"],
                cwd=str(worktree_path),
                capture_output=True,
                text=True,
            )
            if plan_write.returncode != 0:
                return IntegrationResult(
                    ok=False,
                    ticket_id=tid,
                    error=f"scripts/plan.py --write failed:\n{plan_write.stdout}\n{plan_write.stderr}".strip(),
                    diff_summary=summary,
                    checks_log=checks_log,
                )

        # 5. Run full verification gate on the rebased, tracker-updated tree
        ok_checks, check_err = _run_verification_gate(
            config=config,
            worktree_path=worktree_path,
            checks_log=checks_log,
        )
        if not ok_checks:
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error=f"Verification gate failed:\n{check_err}",
                diff_summary=summary,
                checks_log=checks_log,
            )

        # 6. Commit tracker updates on the worktree branch, then squash into one D6 commit on main
        _git(worktree_path, "add", "-A", check=True)
        wt_status = _git(worktree_path, "status", "--porcelain", check=True)
        if wt_status.stdout.strip():
            _git(
                worktree_path,
                "-c", "user.name=Cinipal Local Orchestrator",
                "-c", "user.email=local-orchestrator@cinipal.local",
                "commit", "-m", f"chore({tid}): mark done and rebuild tracker",
                check=True,
            )

        # Ensure main checkout is on main_branch and clean
        head_branch = _git(config.repo_root, "rev-parse", "--abbrev-ref", "HEAD", check=True).stdout.strip()
        if head_branch != config.main_branch:
            _git(config.repo_root, "checkout", config.main_branch, check=True)

        merge_res = _git(config.repo_root, "merge", "--squash", branch, check=False)
        if merge_res.returncode != 0:
            _git(config.repo_root, "reset", "--hard", "HEAD", check=False)
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error=f"Squash merge onto {config.main_branch} failed:\n{merge_res.stderr or merge_res.stdout}",
                diff_summary=summary,
                checks_log=checks_log,
            )

        commit_msg = f"{tid}: {ticket['title']}"
        commit_res = _git(config.repo_root, "commit", "-m", commit_msg, check=False)
        if commit_res.returncode != 0:
            _git(config.repo_root, "reset", "--hard", "HEAD", check=False)
            return IntegrationResult(
                ok=False,
                ticket_id=tid,
                error=f"Commit to {config.main_branch} failed:\n{commit_res.stderr or commit_res.stdout}",
                diff_summary=summary,
                checks_log=checks_log,
            )
        commit_sha = _git(config.repo_root, "rev-parse", "HEAD", check=True).stdout.strip()

        # 7. Clean up worktree and branch after successful integration
        remove_worktree(config.repo_root, worktree_path, branch, delete_branch=True)

        # 8. Push per epic (or per ticket) if configured
        pushed, push_err = _maybe_push(config=config, state=state, epic_id=ticket["epic"])
        if push_err:
            # Commit is already safely on local main; note push failure without rolling back
            return IntegrationResult(
                ok=True,
                ticket_id=tid,
                commit_sha=commit_sha,
                pushed=False,
                error=f"Committed {commit_sha[:8]} locally, but git push failed: {push_err}",
                diff_summary=summary,
                checks_log=checks_log,
            )

        return IntegrationResult(
            ok=True,
            ticket_id=tid,
            commit_sha=commit_sha,
            pushed=pushed,
            diff_summary=summary,
            checks_log=checks_log,
        )


def write_escalation_bundle(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    ticket: dict,
    model: str,
    ticket_class: str,
    worktree_path: Path,
    branch: str,
    error: str,
    run_dir: Path,
) -> Path:
    """Create a self-contained escalation bundle for cloud Normal handoff after 2 local failures."""
    tid = ticket["id"]
    bundle_dir = run_dir / "escalations" / tid
    bundle_dir.mkdir(parents=True, exist_ok=True)

    ok_paths, changed_paths, _ = _diff_raw_paths(worktree_path, config.main_branch, branch)
    safe_paths = [p for p in changed_paths if not is_credential_path(p)] if ok_paths else []
    omitted_cred_paths = [p for p in changed_paths if is_credential_path(p)] if ok_paths else []
    if safe_paths:
        patch_res = _git(worktree_path, "diff", f"{config.main_branch}...{branch}", "--", *safe_paths, check=False)
        patch_text = patch_res.stdout
    else:
        patch_text = ""
    if omitted_cred_paths:
        header = (
            "# Omitted forbidden credential/env file(s) from escalation diff: "
            + ", ".join(omitted_cred_paths)
            + "\n"
        )
        patch_text = header + patch_text
    (bundle_dir / "diff.patch").write_text(patch_text, encoding="utf-8")
    (bundle_dir / "last-error.log").write_text(error, encoding="utf-8")

    can_cloud = state.can_escalate_to_cloud()
    acu = state.data["cloud_acu"]
    cloud_note = (
        f"Eligible for cloud Normal escalation (weekly ACU budget: {acu['used_acus']}/{acu['cap_acus']} ACU)."
        if can_cloud
        else f"Cloud escalation PAUSED: weekly ACU cap reached ({acu['used_acus']}/{acu['cap_acus']} ACU)."
    )

    summary = "\n".join([
        f"# Escalation Bundle: {tid} — {ticket['title']}",
        "",
        f"- **Ticket path:** `docs/plan/{ticket['_path']}`",
        f"- **Epic:** `{ticket['epic']}`",
        f"- **Routing class:** `{ticket_class}`",
        f"- **Local model used:** `{model}` (exhausted {config.max_attempts} local attempts)",
        f"- **Preserved worktree:** `{worktree_path}` (branch `{branch}`)",
        f"- **Cloud escalation status:** {cloud_note}",
        "",
        "## Last Failure Output",
        "```text",
        error[:8000],
        "```",
        "",
        "## Diff Patch",
        "See `diff.patch` in this folder.",
        "",
    ])
    (bundle_dir / "escalation.md").write_text(summary, encoding="utf-8")
    return bundle_dir


def generate_handover_report(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    output_path: Path | None = None,
) -> Path:
    """Generate REPORT-<date>.md matching HANDOVER.md conventions."""
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    if output_path is None:
        config.state_dir.mkdir(parents=True, exist_ok=True)
        output_path = config.state_dir / f"REPORT-{today}.md"

    _, tickets, done_decisions, errors = load_plan_state(config.repo_root)
    completed = sorted(
        [(tid, rec) for tid, rec in state.data["tickets"].items() if rec.get("status") == "completed"],
        key=lambda x: x[0],
    )
    needs_attention = sorted(
        [(tid, rec) for tid, rec in state.data["tickets"].items() if rec.get("status") == "needs-attention"],
        key=lambda x: x[0],
    )
    reset_entries: list[tuple[str, dict]] = []
    for tid, rec in state.data["tickets"].items():
        history = rec.get("reset_history", [])
        for entry in history:
            reset_entries.append((tid, entry))
        if not history and (rec.get("status") == "reset" or rec.get("reset_reason")):
            reset_entries.append((tid, {
                "at": rec.get("reset_at") or rec.get("updated_at", ""),
                "reason": rec.get("reset_reason", ""),
                "cleared_error": "",
            }))
    reset_entries.sort(key=lambda item: (item[1].get("at", ""), item[0]))
    acu = state.data["cloud_acu"]

    lines = [
        f"# Cinipal Local Orchestrator Report — {today}",
        "",
        "## Completed Tickets",
    ]
    if completed:
        lines += ["| Ticket | Commit | Model | Attempts |", "|---|---|---|---|"]
        for tid, rec in completed:
            lines.append(
                f"| {tid} | `{rec.get('commit_sha', '')[:8]}` | `{rec.get('model', '')}` | {rec.get('attempts', 1)} |"
            )
    else:
        lines.append("- None")

    lines += ["", "## Reset Tickets"]
    if reset_entries:
        for tid, entry in reset_entries:
            reason = entry.get("reason") or "manual reset (no reason recorded)"
            lines.append(f"- **{tid}** at `{entry.get('at', '')}`: {reason}")
            cleared = (entry.get("cleared_error") or "").strip().splitlines()
            if cleared:
                lines.append(f"  - Cleared error: {cleared[0]}")
    else:
        lines.append("- None")

    lines += ["", "## Needs Attention / Escalated (After 2 Local Failures)"]
    if needs_attention:
        for tid, rec in needs_attention:
            bundle = rec.get("escalation_bundle", "")
            err = (rec.get("last_error", "") or "").splitlines()[0] if rec.get("last_error") else ""
            lines.append(f"- **{tid}** (`{rec.get('model', '')}`, {rec.get('attempts', 0)} attempts): {err}")
            if bundle:
                lines.append(f"  - Escalation bundle: `{bundle}`")
    else:
        lines.append("- None")

    rev = state.data.get("review", {})
    rev_history = rev.get("history", [])
    rev_pending = rev.get("pending", [])
    lines += ["", "## Local Review Passes"]
    if rev_history:
        lines += ["| Review ID | Tickets | Outcome | Fix Commit | Model |", "|---|---|---|---|---|"]
        for r in rev_history:
            sha = f"`{r['fix_commit_sha'][:8]}`" if r.get("fix_commit_sha") else "—"
            lines.append(
                f"| `{r.get('review_id', '')}` | {', '.join(r.get('tickets', []))} | "
                f"{r.get('outcome', '')} | {sha} | `{r.get('model', '')}` |"
            )
    else:
        lines.append("- None")
    if rev_pending:
        lines.append(f"- Pending unreviewed tickets: {', '.join(p['ticket_id'] for p in rev_pending)}")

    lines += [
        "",
        "## Cloud ACU Budget",
        f"- Week: `{acu.get('week_key')}`",
        f"- Used: `{acu.get('used_acus', 0.0)}` / `{acu.get('cap_acus', config.weekly_cloud_acu_cap)}` ACU",
        f"- Cloud escalations allowed: `{'yes' if state.can_escalate_to_cloud() else 'no (cap reached)'}`",
        "",
        "## Pushed Epics",
        ", ".join(state.data.get("pushed_epics", [])) or "None",
        "",
        "## Plan Status",
        f"- Decided entries: {len(done_decisions)}",
        f"- Plan validation errors: {len(errors)}",
        "",
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path
