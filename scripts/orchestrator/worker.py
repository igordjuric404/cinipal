"""Git worktree worker lifecycle, prompt generation, and Devin CLI execution."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .config import OrchestratorConfig, is_credential_path
from .state import StateStore

TRANSIENT_ERROR_RE = re.compile(
    r"(Error:\s*Agent error:\s*Connection error"
    r"|send a message to continue retrying"
    r"|429\s+Too Many Requests"
    r"|rate[ _-]?limit"
    r"|502\s+Bad Gateway"
    r"|503\s+Service Unavailable"
    r"|504\s+Gateway Timeout"
    r"|ECONNRESET|ETIMEDOUT|EAI_AGAIN|ConnectionResetError)",
    re.IGNORECASE,
)


def _ensure_isolated_devin_config(repo_root: Path) -> Path | None:
    """Write a Devin home/config with no extra MCP servers so workers stay on the ticket.

    Devin otherwise loads ~/.cursor/mcp.json and ~/.config/devin/mcp_config.json
    (Bambu Studio, Pocket, Notion, …) and can stall a worker with no repo work.
    """
    orch = repo_root / ".local-orchestrator"
    cfg_dir = orch / "devin"
    home = orch / "devin-home"
    try:
        cfg_dir.mkdir(parents=True, exist_ok=True)
        data_dir = home / ".local" / "share" / "devin"
        data_dir.mkdir(parents=True, exist_ok=True)
        (home / ".config" / "devin").mkdir(parents=True, exist_ok=True)
        cfg_path = cfg_dir / "config.json"
        mcp_path = cfg_dir / "mcp_config.json"
        payload = {
            "version": 1,
            "local_tools_approval_mode": "bypass",
            "mcpServers": {},
        }
        cfg_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        mcp_path.write_text(json.dumps({"mcpServers": {}}, indent=2) + "\n", encoding="utf-8")
        (home / ".config" / "devin" / "mcp_config.json").write_text(
            json.dumps({"mcpServers": {}}, indent=2) + "\n", encoding="utf-8"
        )
        src_creds = Path.home() / ".local" / "share" / "devin" / "credentials.toml"
        if src_creds.exists():
            shutil.copy2(src_creds, data_dir / "credentials.toml")
        return cfg_path
    except OSError:
        return None


def is_transient_error(text: str) -> str | None:
    """Return the matched transient network/API error snippet, or None."""
    if not text:
        return None
    m = TRANSIENT_ERROR_RE.search(text)
    return m.group(0) if m else None


def _tail_log_info(log_path: Path, max_bytes: int = 4096) -> tuple[int, str, str]:
    """Return (file_size, last_nonempty_line, tail_text) for a worker log file."""
    try:
        size = log_path.stat().st_size
        if size == 0:
            return 0, "", ""
        with log_path.open("rb") as fh:
            fh.seek(max(0, size - max_bytes))
            raw = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return 0, "", ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    last_line = lines[-1] if lines else ""
    return size, last_line, raw


def _kill_process_group(proc: subprocess.Popen[str]) -> None:
    """Terminate a worker's process group cleanly, escalating to SIGKILL if needed."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass


@dataclass
class WorkerResult:
    ticket_id: str
    attempt: int
    model: str
    ticket_class: str
    ok: bool
    returncode: int
    timed_out: bool
    worktree_path: Path
    branch: str
    log_path: Path
    export_path: Path
    prompt_path: Path
    error: str = ""
    diff_summary: str = ""
    transient_error: bool = False
    stalled: bool = False


def _git(repo_dir: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=check,
    )


def worktree_branch_name(ticket_id: str) -> str:
    return f"work/{ticket_id}"


def remove_worktree(repo_root: Path, worktree_path: Path, branch: str, *, delete_branch: bool = True) -> None:
    """Best-effort removal of a git worktree and optionally its branch."""
    if worktree_path.exists():
        _git(repo_root, "worktree", "remove", "--force", str(worktree_path), check=False)
        if worktree_path.exists():
            shutil.rmtree(worktree_path, ignore_errors=True)
    _git(repo_root, "worktree", "prune", check=False)
    if delete_branch:
        _git(repo_root, "branch", "-D", branch, check=False)


def prepare_worktree(
    repo_root: Path,
    worktree_dir: Path,
    ticket_id: str,
    main_branch: str,
) -> tuple[Path, str]:
    """Create a fresh git worktree on branch work/<ticket-id> based on main_branch."""
    worktree_dir.mkdir(parents=True, exist_ok=True)
    branch = worktree_branch_name(ticket_id)
    worktree_path = worktree_dir / ticket_id
    remove_worktree(repo_root, worktree_path, branch, delete_branch=True)
    res = _git(repo_root, "worktree", "add", "-b", branch, str(worktree_path), main_branch, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"git worktree add failed for {ticket_id}: {res.stderr.strip() or res.stdout.strip()}")
    return worktree_path, branch


def build_worker_prompt(
    *,
    repo_root: Path,
    ticket: dict,
    epic: dict,
    attempt: int,
    model: str,
    ticket_class: str,
    previous_error: str = "",
    previous_diff_summary: str = "",
) -> str:
    """Build the self-contained prompt file passed to `devin -p --prompt-file`."""
    plan_dir = repo_root / "docs" / "plan"
    ticket_path = plan_dir / ticket["_path"]
    epic_path = plan_dir / "tickets" / epic["_folder"] / "EPIC.md"
    claude_path = repo_root / "CLAUDE.md"

    ticket_text = ticket_path.read_text(encoding="utf-8") if ticket_path.exists() else ticket.get("_text", "")
    epic_text = epic_path.read_text(encoding="utf-8") if epic_path.exists() else ""
    claude_excerpt = ""
    if claude_path.exists():
        raw_claude = claude_path.read_text(encoding="utf-8")
        marker = "## Autonomous build rules"
        if marker in raw_claude:
            claude_excerpt = raw_claude[raw_claude.index(marker):]
        else:
            claude_excerpt = raw_claude[:3000]

    parts = [
        f"# Local Orchestrator Worker Prompt — {ticket['id']}: {ticket['title']}",
        "",
        f"- Ticket ID: `{ticket['id']}`",
        f"- Epic: `{ticket['epic']}`",
        f"- Routing class: `{ticket_class}` (model: `{model}`)",
        f"- Attempt: {attempt}",
        "",
        "## Strict Orchestrator Rules",
        "1. Implement ONLY this ticket in this git worktree on branch `work/" + ticket["id"] + "`.",
        "2. Do NOT edit `docs/plan/TRACKER.md` and do NOT change `status:` to `done` in the ticket front matter. "
        "The serialized integrator owns tracker updates and the final commit to `main`.",
        "3. Do NOT checkout or commit directly to `main`, and do NOT run `git push`.",
        "4. Do NOT touch `.env`, secrets, credentials, or any file outside this repository.",
        "5. Do NOT modify locked files (`e2e/`, `agent/fixtures/`, `deploy/sim/`) unless this ticket explicitly "
        "authorizes a lock update.",
        "6. Write focused unit tests in `tests/` covering the ticket's acceptance criteria.",
        "7. Keep verification fast: run ONLY targeted unit tests for the files you changed (e.g. `pytest tests/test_<relevant>.py` "
        "or targeted vitest) and lint on changed files — do NOT run full `make test` across the entire repo, because the "
        "serialized integrator runs the full check suite before committing to `main`. Commit your changes cleanly on `work/"
        + ticket["id"]
        + "`.",
        "",
    ]

    if attempt > 1 and (previous_error or previous_diff_summary):
        parts += [
            f"## Previous Attempt Failure (Attempt {attempt - 1})",
            "Fix the issues from the previous attempt before finishing.",
            "",
        ]
        if previous_error:
            parts += ["### Failure Output", "```text", previous_error[:6000], "```", ""]
        if previous_diff_summary:
            parts += ["### Previous Diff Summary", "```text", previous_diff_summary[:3000], "```", ""]

    parts += [
        "## Ticket Specification",
        ticket_text.strip(),
        "",
    ]
    if epic_text:
        parts += ["## Parent Epic Context", epic_text.strip(), ""]
    if claude_excerpt:
        parts += ["## Repository Rules (CLAUDE.md)", claude_excerpt.strip(), ""]

    return "\n".join(parts) + "\n"


def _dirty_worktree_paths(worktree_path: Path) -> list[str]:
    """Return raw unquoted paths from `git status -z --porcelain -uall`."""
    status = _git(worktree_path, "status", "-z", "--porcelain", "-uall", check=False)
    if status.returncode != 0 or not status.stdout:
        return []
    tokens = status.stdout.split("\0")
    paths: list[str] = []
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        if not entry:
            i += 1
            continue
        code = entry[:2]
        path = entry[3:]
        if path:
            paths.append(path)
        if code[0] in ("R", "C") or code[1] in ("R", "C"):
            i += 1
            if i < len(tokens) and tokens[i]:
                paths.append(tokens[i])
        i += 1
    return paths


def _commit_dirty_worktree(worktree_path: Path, ticket_id: str) -> str | None:
    """If the worker left uncommitted changes in the worktree, commit them onto its branch.

    Checks for forbidden credential/env files BEFORE staging so secrets are never written
    into Git's object store. Returns an error string on violation, or None on success.
    """
    dirty_paths = _dirty_worktree_paths(worktree_path)
    if not dirty_paths:
        return None
    forbidden = [p for p in dirty_paths if is_credential_path(p)]
    if forbidden:
        return f"Refusing to commit forbidden secret/env file(s): {', '.join(forbidden)}"
    _git(worktree_path, "add", "-A", check=False)
    # Never accidentally stage local orchestrator metadata
    _git(worktree_path, "reset", "-q", "--", ".local-orchestrator", ".worktrees", check=False)
    staged = _git(worktree_path, "diff", "--cached", "--name-only", check=False)
    if not staged.stdout.strip():
        return None
    _git(
        worktree_path,
        "-c", "user.name=Cinipal Local Orchestrator",
        "-c", "user.email=local-orchestrator@cinipal.local",
        "commit", "-m", f"wip({ticket_id}): worker output",
        check=False,
    )
    return None


def diff_summary(repo_dir: Path, base_branch: str, head_branch: str) -> str:
    res = _git(repo_dir, "diff", "--stat", f"{base_branch}...{head_branch}", check=False)
    return res.stdout.strip()


def run_worker_attempt(
    *,
    config: OrchestratorConfig,
    state: StateStore,
    ticket: dict,
    epic: dict,
    model: str,
    ticket_class: str,
    attempt: int,
    worktree_path: Path,
    branch: str,
    run_dir: Path,
    previous_error: str = "",
    previous_diff_summary: str = "",
) -> WorkerResult:
    """Invoke Devin CLI headless (`devin -p`) in the ticket's worktree with wall-clock timeout."""
    tid = ticket["id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    prompt_path = run_dir / f"{tid}-attempt-{attempt}-prompt.md"
    log_path = run_dir / f"{tid}-attempt-{attempt}.log"
    export_path = run_dir / f"{tid}-attempt-{attempt}-atif.json"

    prompt_text = build_worker_prompt(
        repo_root=config.repo_root,
        ticket=ticket,
        epic=epic,
        attempt=attempt,
        model=model,
        ticket_class=ticket_class,
        previous_error=previous_error,
        previous_diff_summary=previous_diff_summary,
    )
    prompt_path.write_text(prompt_text, encoding="utf-8")

    isolated_cfg = _ensure_isolated_devin_config(config.repo_root)
    cmd = [
        config.devin_bin,
        "-p",
        "--prompt-file",
        str(prompt_path),
        "--model",
        model,
        "--permission-mode",
        "bypass",
        "--respect-workspace-trust",
        "false",
        "--verbosity",
        "2",
        "--process-model",
        "in-process",
        "--export",
        str(export_path),
    ]
    if isolated_cfg is not None:
        cmd.extend(["--config", str(isolated_cfg)])
    cmd.extend(config.extra_devin_args)

    timed_out = False
    stalled = False
    transient_err = False
    returncode = -1
    error_msg = ""

    with log_path.open("w", encoding="utf-8") as log_fh:
        try:
            env = {
                key: value
                for key, value in os.environ.items()
                if not key.startswith("CURSOR_")
                and not key.startswith("MCP_")
                and key not in {"CURSOR_AGENT", "AGENT_TRANSCRIPTS"}
            }
            env["PYTHONUNBUFFERED"] = "1"
            env.pop("CURSOR_AGENT", None)
            isolated_home = config.repo_root / ".local-orchestrator" / "devin-home"
            if isolated_home.exists():
                env["HOME"] = str(isolated_home)
                env["XDG_CONFIG_HOME"] = str(isolated_home / ".config")
                env["XDG_DATA_HOME"] = str(isolated_home / ".local" / "share")
            proc = subprocess.Popen(
                cmd,
                cwd=str(worktree_path),
                stdout=log_fh,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                text=True,
                bufsize=1,
                env=env,
            )
        except OSError as exc:
            log_fh.write(f"Failed to start {config.devin_bin}: {exc}\n")
            return WorkerResult(
                ticket_id=tid,
                attempt=attempt,
                model=model,
                ticket_class=ticket_class,
                ok=False,
                returncode=127,
                timed_out=False,
                worktree_path=worktree_path,
                branch=branch,
                log_path=log_path,
                export_path=export_path,
                prompt_path=prompt_path,
                error=f"Failed to start Devin CLI ({config.devin_bin}): {exc}",
            )

        state.set_worker_pid(tid, proc.pid)
        state.update_worker_heartbeat(tid, phase="working", last_line="Started worker", idle_s=0, log_path=log_path)
        start_ts = time.monotonic()
        last_growth_ts = start_ts
        last_hb_ts = start_ts
        last_size = 0
        transient_seen_ts: float | None = None
        transient_match = ""
        poll_interval = min(1.0, max(0.05, config.attempt_timeout_s / 10.0))

        try:
            while True:
                rc = proc.poll()
                if rc is not None:
                    returncode = rc
                    break

                now = time.monotonic()
                elapsed = now - start_ts

                if elapsed >= config.attempt_timeout_s:
                    timed_out = True
                    error_msg = f"Worker exceeded wall-clock timeout ({config.attempt_timeout_s}s); killed process group."
                    log_fh.write(f"\n[orchestrator] {error_msg}\n")
                    log_fh.flush()
                    _kill_process_group(proc)
                    returncode = -15
                    break

                size, last_line, tail_text = _tail_log_info(log_path)
                if size > last_size:
                    last_size = size
                    last_growth_ts = now
                    transient_seen_ts = None
                    transient_match = ""

                idle_s = now - last_growth_ts

                # Fast detection of hung transient/connection errors (e.g. "Connection error, send a message to continue retrying")
                matched = is_transient_error(tail_text)
                if matched:
                    if transient_seen_ts is None:
                        transient_seen_ts = now
                        transient_match = matched
                    elif (now - transient_seen_ts) >= config.transient_error_grace_s:
                        transient_err = True
                        error_msg = (
                            f"Detected hung transient error ({transient_match}) idle for "
                            f"{int(now - transient_seen_ts)}s; killed process group for auto-retry."
                        )
                        log_fh.write(f"\n[orchestrator] {error_msg}\n")
                        log_fh.flush()
                        _kill_process_group(proc)
                        returncode = -15
                        break

                # Idle / silent stall watchdog
                if config.idle_timeout_s > 0 and idle_s >= config.idle_timeout_s:
                    stalled = True
                    error_msg = (
                        f"Worker stalled with no output for {int(idle_s)}s "
                        f"(idle_timeout={config.idle_timeout_s}s); killed process group."
                    )
                    log_fh.write(f"\n[orchestrator] {error_msg}\n")
                    log_fh.flush()
                    _kill_process_group(proc)
                    returncode = -15
                    break

                if (now - last_hb_ts) >= max(2.0, min(10.0, float(config.heartbeat_interval_s))):
                    state.update_worker_heartbeat(
                        tid,
                        phase="working",
                        last_line=last_line,
                        idle_s=int(idle_s),
                        log_path=log_path,
                    )
                    last_hb_ts = now

                time.sleep(poll_interval)
        finally:
            state.set_worker_pid(tid, None)

    if not timed_out and not stalled and not transient_err and returncode == 0:
        commit_err = _commit_dirty_worktree(worktree_path, tid)
        if commit_err:
            return WorkerResult(
                ticket_id=tid,
                attempt=attempt,
                model=model,
                ticket_class=ticket_class,
                ok=False,
                returncode=0,
                timed_out=False,
                worktree_path=worktree_path,
                branch=branch,
                log_path=log_path,
                export_path=export_path,
                prompt_path=prompt_path,
                error=commit_err,
                diff_summary="",
            )
        changed = _git(worktree_path, "diff", "--name-only", f"{config.main_branch}...{branch}", check=False)
        summary = diff_summary(worktree_path, config.main_branch, branch)
        if not changed.stdout.strip():
            return WorkerResult(
                ticket_id=tid,
                attempt=attempt,
                model=model,
                ticket_class=ticket_class,
                ok=False,
                returncode=0,
                timed_out=False,
                worktree_path=worktree_path,
                branch=branch,
                log_path=log_path,
                export_path=export_path,
                prompt_path=prompt_path,
                error="Worker exited 0 but produced no git diff relative to main.",
                diff_summary="",
            )
        return WorkerResult(
            ticket_id=tid,
            attempt=attempt,
            model=model,
            ticket_class=ticket_class,
            ok=True,
            returncode=0,
            timed_out=False,
            worktree_path=worktree_path,
            branch=branch,
            log_path=log_path,
            export_path=export_path,
            prompt_path=prompt_path,
            diff_summary=summary,
        )

    tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
    if not transient_err and is_transient_error(tail):
        transient_err = True
    if not error_msg:
        error_msg = f"Devin CLI exited with code {returncode}.\n{tail}"
    summary = diff_summary(worktree_path, config.main_branch, branch)
    return WorkerResult(
        ticket_id=tid,
        attempt=attempt,
        model=model,
        ticket_class=ticket_class,
        ok=False,
        returncode=returncode,
        timed_out=timed_out,
        worktree_path=worktree_path,
        branch=branch,
        log_path=log_path,
        export_path=export_path,
        prompt_path=prompt_path,
        error=error_msg,
        diff_summary=summary,
        transient_error=transient_err,
        stalled=stalled,
    )
