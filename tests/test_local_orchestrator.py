"""Unit and integration tests for the local Devin CLI orchestrator.

Uses real temporary git repositories, real git worktrees, and an executable fake `devin`
CLI binary so the full scheduling, parallelism, serialized integration, guardrails,
retry/escalation, and epic-push paths run hermetically inside `make test`.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from conftest import ROOT

SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import local_orchestrator as cli  # noqa: E402
from orchestrator.config import (  # noqa: E402
    OrchestratorConfig,
    apply_epic_filter_file,
    is_big_or_risky_ticket,
    is_risky_core_ticket,
    select_model,
)
from orchestrator.integrator import (  # noqa: E402
    check_diff_guardrails,
    verify_lock_sha256,
    write_escalation_bundle,
)
from orchestrator.reviewer import run_review_pass  # noqa: E402
from orchestrator.scheduler import select_batch  # noqa: E402
from orchestrator.state import StateStore  # noqa: E402
from orchestrator.supervisor import Orchestrator  # noqa: E402

PLAN_SCRIPT_SRC = ROOT / "scripts" / "plan.py"


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


def _create_test_repo(
    tmp_path: Path,
    *,
    epics: list[dict],
    tickets: list[dict],
    with_remote: bool = True,
) -> tuple[Path, Path | None]:
    """Create a real git repo with scripts/plan.py, docs/plan/, and optional bare origin."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@cinipal.local")

    (repo / "scripts").mkdir()
    shutil.copy2(PLAN_SCRIPT_SRC, repo / "scripts" / "plan.py")

    (repo / "CLAUDE.md").write_text("# CLAUDE.md\n\n## Autonomous build rules\n- One ticket per commit.\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".local-orchestrator/\n.worktrees/\n", encoding="utf-8")

    # Minimal locked file + LOCK.sha256
    (repo / "e2e").mkdir()
    sample = repo / "e2e" / "sample.txt"
    sample.write_text("locked-v1\n", encoding="utf-8")
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()
    (repo / "e2e" / "LOCK.sha256").write_text(f"{digest}  e2e/sample.txt\n", encoding="utf-8")

    plan_dir = repo / "docs" / "plan"
    tickets_dir = plan_dir / "tickets"
    tickets_dir.mkdir(parents=True)

    # requirements.csv covering every req referenced by tickets
    req_rows = ["id,priority,master_epic,scope"]
    seen_reqs: set[str] = set()
    for t in tickets:
        for req_id in t.get("reqs", []):
            if req_id not in seen_reqs:
                seen_reqs.add(req_id)
                req_rows.append(f"{req_id},{t.get('priority', 'P0')},{t['epic']},core")
    (plan_dir / "requirements.csv").write_text("\n".join(req_rows) + "\n", encoding="utf-8")

    for e in epics:
        folder = tickets_dir / f"{e['id']}-{e['slug']}"
        folder.mkdir(parents=True, exist_ok=True)
        deps = ", ".join(e.get("depends_on", []))
        (folder / "EPIC.md").write_text(
            f"---\nid: {e['id']}\ntitle: {e['title']}\nphase: {e.get('phase', 1)}\n"
            f"priority: {e.get('priority', 'P0')}\nstatus: {e.get('status', 'todo')}\n"
            f"depends_on: [{deps}]\n---\n\n# {e['id']}\n",
            encoding="utf-8",
        )

    epic_folders = {e["id"]: f"{e['id']}-{e['slug']}" for e in epics}
    for t in tickets:
        folder = tickets_dir / epic_folders[t["epic"]]
        deps = ", ".join(t.get("depends_on", []))
        reqs = ", ".join(t.get("reqs", []))
        body = t.get("body", "## Goal\nImplement ticket.\n")
        (folder / f"{t['id']}-{t['slug']}.md").write_text(
            f"---\nid: {t['id']}\ntitle: {t['title']}\nepic: {t['epic']}\n"
            f"priority: {t.get('priority', 'P0')}\nstatus: {t.get('status', 'todo')}\n"
            f"size: {t.get('size', 'M')}\ndepends_on: [{deps}]\nreqs: [{reqs}]\n---\n\n{body}\n",
            encoding="utf-8",
        )

    tracker = plan_dir / "TRACKER.md"
    tracker.write_text(
        "# Tracker\n\n## Decided\n\n| # | Decision | Date |\n|---|---|---|\n| D6 | Direct commits | 2026-12-15 |\n\n"
        "<!-- BEGIN GENERATED: do not edit, run `make plan` -->\n<!-- END GENERATED -->\n\n"
        "## Activity log\n\n| Date | Who | Entry |\n|---|---|---|\n"
        "| 2026-12-15 | Init | Initialized |\n",
        encoding="utf-8",
    )

    subprocess.run([sys.executable, "-I", "scripts/plan.py", "--write"], cwd=str(repo), check=True)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "initial commit")

    remote: Path | None = None
    if with_remote:
        remote = tmp_path / "origin.git"
        _git(tmp_path, "init", "--bare", str(remote))
        _git(repo, "remote", "add", "origin", str(remote))
        _git(repo, "push", "-u", "origin", "main")

    return repo, remote


def _create_fake_devin(tmp_path: Path, scenario_path: Path, calls_log: Path) -> Path:
    """Create an executable fake `devin` CLI script that records invocations and simulates behaviors."""
    script = tmp_path / "fake-devin"
    script.write_text(
        f"""#!{sys.executable}
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

SCENARIO = Path({str(scenario_path)!r})
CALLS_LOG = Path({str(calls_log)!r})

p = argparse.ArgumentParser()
p.add_argument("-p", "--print", action="store_true", dest="print_mode")
p.add_argument("--prompt-file", required=True)
p.add_argument("--model", required=True)
p.add_argument("--permission-mode", required=True)
p.add_argument("--respect-workspace-trust", required=True)
p.add_argument("--export", required=True)
args, extra = p.parse_known_args()

prompt_text = Path(args.prompt_file).read_text(encoding="utf-8")
m_tid = re.search(r"Ticket ID: `([^`]+)`", prompt_text)
m_att = re.search(r"Attempt: (\\d+)", prompt_text)
m_rev = re.search(r"Review ID: `([^`]+)`", prompt_text)
m_rev_tids = re.search(r"Reviewed Tickets: `([^`]+)`", prompt_text)
is_review = m_rev is not None
tid = "REVIEW" if is_review else (m_tid.group(1) if m_tid else "UNKNOWN")
attempt = int(m_att.group(1)) if m_att else 1

# Always write an ATIF export file
Path(args.export).parent.mkdir(parents=True, exist_ok=True)
Path(args.export).write_text(json.dumps({{"ticket": tid, "attempt": attempt, "model": args.model, "is_review": is_review}}), encoding="utf-8")

record = {{
    "ticket": tid,
    "attempt": attempt,
    "model": args.model,
    "is_review": is_review,
    "reviewed_tickets": [x.strip() for x in m_rev_tids.group(1).split(",")] if m_rev_tids else [],
    "permission_mode": args.permission_mode,
    "respect_workspace_trust": args.respect_workspace_trust,
    "cwd": os.getcwd(),
    "has_prev_failure": "Previous Attempt Failure" in prompt_text,
}}
with CALLS_LOG.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(record) + "\\n")

scenarios = json.loads(SCENARIO.read_text(encoding="utf-8")) if SCENARIO.exists() else {{}}
if is_review:
    # Count how many review calls have been logged so far for indexed review scenarios
    rev_count = sum(1 for line in CALLS_LOG.read_text(encoding="utf-8").splitlines() if json.loads(line).get("is_review"))
    cfg = scenarios.get(f"REVIEW#{{rev_count}}") or scenarios.get("REVIEW") or {{"action": "clean"}}
else:
    cfg = scenarios.get(f"{{tid}}#{{attempt}}") or scenarios.get(tid) or {{"action": "succeed"}}
action = cfg.get("action", "succeed")

if cfg.get("sleep"):
    time.sleep(float(cfg["sleep"]))

if action == "clean":
    print(cfg.get("message", "Review clean: no issues found."))
    sys.exit(0)
elif action == "fail":
    print(cfg.get("message", f"Simulated failure on {{tid}} attempt {{attempt}}"), file=sys.stderr)
    sys.exit(1)
elif action == "noop":
    sys.exit(0)
elif action == "touch_env":
    Path(".env").write_text("SECRET=bad\\n", encoding="utf-8")
    sys.exit(0)
elif action == "touch_tracker":
    p_tr = Path("docs/plan/TRACKER.md")
    p_tr.write_text(p_tr.read_text(encoding="utf-8") + "\\n# bad edit\\n", encoding="utf-8")
    sys.exit(0)
elif action == "touch_locked":
    Path("e2e/sample.txt").write_text("tampered\\n", encoding="utf-8")
    sys.exit(0)
elif action == "succeed":
    out_file = Path(cfg.get("file", f"src/{{tid.lower()}}.txt"))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(cfg.get("content", f"implemented {{tid}} attempt {{attempt}}\\n"), encoding="utf-8")
    print(f"Implemented {{tid}} in {{out_file}}")
    sys.exit(0)
else:
    print(f"Unknown action {{action}}", file=sys.stderr)
    sys.exit(2)
""",
        encoding="utf-8",
    )
    script.chmod(script.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return script


# ---------------------------------------------------------------------------
# Unit tests: routing, checkpoints, state, guardrails, disjointness
# ---------------------------------------------------------------------------


def test_default_worker_timeout_is_one_hour(tmp_path):
    assert OrchestratorConfig(repo_root=tmp_path).attempt_timeout_s == 3600


def test_model_routing_risky_core_uses_local_swe21_max(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path)
    for tid, epic in [
        ("M01-02", "M01"),
        ("M01-04", "M01"),
        ("M01-06", "M01"),
        ("M06-01", "M06"),
        ("M06-02", "M06"),
        ("M03-03", "M03"),
        ("M03-08", "M03"),
    ]:
        t = {"id": tid, "epic": epic, "size": "M"}
        assert is_risky_core_ticket(t)
        model, tclass = select_model(t, cfg)
        assert model == "swe-2-1-max"
        assert tclass == "risky-core"

    # Standard S/M -> medium; standard L/XL -> high
    assert select_model({"id": "M02-01", "epic": "M02", "size": "M"}, cfg) == ("swe-2-1-medium", "standard")
    assert select_model({"id": "M04-01", "epic": "M04", "size": "L"}, cfg) == ("swe-2-1-high", "standard-large")


def test_scheduler_enforces_epic_and_directory_disjointness(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3)
    state = StateStore(tmp_path / "state.json")
    t1 = {"id": "M02-01", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches connector/app/tools.py"}
    t2 = {"id": "M02-02", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches db/secrets.sql"}
    t3 = {"id": "M04-01", "epic": "M04", "priority": "P0", "size": "M", "depends_on": [], "_text": "Also touches connector/app/auth.py"}
    t4 = {"id": "M10-01", "epic": "M10", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches kb/store.py"}
    tickets = {t["id"]: t for t in (t1, t2, t3, t4)}

    batch, skipped = select_batch(
        tickets=tickets,
        ready_tickets=[t1, t2, t3, t4],
        state=state,
        active_ticket_ids=set(),
        config=cfg,
    )
    selected_ids = [t["id"] for t, _, _ in batch]
    assert selected_ids == ["M02-01", "M10-01"]
    assert "M02-02" in skipped and "epic" in skipped["M02-02"]
    assert "M04-01" in skipped and "connector/app/" in skipped["M04-01"]


def test_scheduler_allow_shared_core_keeps_epic_cap(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3, enforce_shared_core=False)
    state = StateStore(tmp_path / "state.json")
    t1 = {"id": "M02-01", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches connector/app/tools.py"}
    t2 = {"id": "M02-02", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches db/secrets.sql"}
    t3 = {"id": "M04-01", "epic": "M04", "priority": "P0", "size": "M", "depends_on": [], "_text": "Also touches connector/app/auth.py"}
    t4 = {"id": "M10-01", "epic": "M10", "priority": "P0", "size": "M", "depends_on": [], "_text": "Touches kb/store.py"}
    tickets = {t["id"]: t for t in (t1, t2, t3, t4)}
    batch, skipped = select_batch(
        tickets=tickets,
        ready_tickets=[t1, t2, t3, t4],
        state=state,
        active_ticket_ids=set(),
        config=cfg,
    )
    selected_ids = [t["id"] for t, _, _ in batch]
    assert selected_ids == ["M02-01", "M04-01", "M10-01"]
    assert "M02-02" in skipped and "epic" in skipped["M02-02"]


def _sched_tickets():
    t1 = {"id": "M02-01", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "_text": "connector/app/x.py"}
    t2 = {"id": "M04-01", "epic": "M04", "priority": "P0", "size": "M", "depends_on": [], "_text": "kb/y.py"}
    t3 = {"id": "M10-01", "epic": "M10", "priority": "P0", "size": "M", "depends_on": [], "_text": "kb/z.py"}
    tickets = {t["id"]: t for t in (t1, t2, t3)}
    return tickets, [t1, t2, t3]


def test_scheduler_counts_detached_live_worker_without_duplicating_it(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3)
    state = StateStore(tmp_path / "state.json")
    tickets, ready = _sched_tickets()
    extra = {"id": "M11-01", "epic": "M11", "priority": "P0", "size": "M", "depends_on": [], "_text": "docs/runbook.md"}
    tickets[extra["id"]] = extra
    ready = [tickets["M04-01"], *ready, extra]
    proc = subprocess.Popen(["sleep", "30"])
    try:
        state.start_attempt(
            "M04-01",
            model="swe-2-1-medium",
            ticket_class="standard",
            worktree_path=tmp_path / "detached",
            branch="work/M04-01",
            pid=proc.pid,
        )
        batch, skipped = select_batch(
            tickets=tickets, ready_tickets=ready, state=state, active_ticket_ids=set(), config=cfg,
        )
        selected_ids = [t["id"] for t, _, _ in batch]
        assert selected_ids == ["M02-01", "M10-01"]
        assert skipped["M04-01"] == "worker is already running outside this supervisor"
        assert "M11-01" not in selected_ids
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_scheduler_never_duplicates_running_ticket_after_dead_detached_worker(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=2)
    state = StateStore(tmp_path / "state.json")
    tickets, ready = _sched_tickets()
    proc = subprocess.Popen(["sleep", "30"])
    pid = proc.pid
    proc.terminate()
    proc.wait(timeout=5)
    state.start_attempt(
        "M04-01",
        model="swe-2-1-medium",
        ticket_class="standard",
        worktree_path=tmp_path / "detached",
        branch="work/M04-01",
        pid=pid,
    )
    batch, skipped = select_batch(
        tickets=tickets, ready_tickets=ready, state=state, active_ticket_ids=set(), config=cfg,
    )
    selected_ids = [t["id"] for t, _, _ in batch]
    assert "M04-01" not in selected_ids
    assert skipped["M04-01"] == "worker is already running outside this supervisor"
    assert len(batch) == 2


def test_scheduler_exclude_epic(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3, exclude_epics=("M04",))
    state = StateStore(tmp_path / "state.json")
    tickets, ready = _sched_tickets()
    batch, skipped = select_batch(
        tickets=tickets, ready_tickets=ready, state=state, active_ticket_ids=set(), config=cfg,
    )
    selected_ids = [t["id"] for t, _, _ in batch]
    assert "M04-01" not in selected_ids
    assert "M04-01" in skipped and "excluded" in skipped["M04-01"]
    assert "M02-01" in selected_ids


def test_scheduler_only_epic(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3, only_epics=("M10",))
    state = StateStore(tmp_path / "state.json")
    tickets, ready = _sched_tickets()
    batch, skipped = select_batch(
        tickets=tickets, ready_tickets=ready, state=state, active_ticket_ids=set(), config=cfg,
    )
    selected_ids = [t["id"] for t, _, _ in batch]
    assert selected_ids == ["M10-01"]
    assert "M02-01" in skipped and "only-epic" in skipped["M02-01"]


def test_scheduler_epic_filter_conflict_rejected(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="both"):
        OrchestratorConfig(repo_root=tmp_path, only_epics=("M04",), exclude_epics=("M04",))


def test_epic_filter_file_overrides_config(tmp_path):
    cfg = OrchestratorConfig(repo_root=tmp_path, max_workers=3, exclude_epics=("M04",))
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    assert not apply_epic_filter_file(cfg)
    assert cfg.exclude_epics == ("M04",)

    (cfg.state_dir / "epic-filter.json").write_text('{"exclude_epics": ["M07"], "only_epics": null}', encoding="utf-8")
    assert apply_epic_filter_file(cfg)
    assert cfg.exclude_epics == ("M07",)
    assert cfg.only_epics is None

    (cfg.state_dir / "epic-filter.json").write_text('{"only_epics": ["M02", "M10"]}', encoding="utf-8")
    assert apply_epic_filter_file(cfg)
    assert cfg.only_epics == ("M02", "M10")
    assert cfg.exclude_epics == ()

    (cfg.state_dir / "epic-filter.json").write_text("not json", encoding="utf-8")
    assert not apply_epic_filter_file(cfg)
    assert cfg.only_epics == ("M02", "M10")


def test_cli_parses_epic_filter_args():
    parser = cli.build_parser()
    args = parser.parse_args([
        "run", "--dry-run", "--exclude-epic", "M04,M07", "--exclude-epic", "M08", "--only-epic", "M10",
        "--allow-checkpoint", "external-writes,live-paging",
    ])
    cfg = cli._build_config(args)
    assert cfg.exclude_epics == ("M04", "M07", "M08")
    assert cfg.only_epics == ("M10",)
    assert cfg.allowed_checkpoints == ("external-writes", "live-paging")
    assert cfg.idle_timeout_s == 0


def test_state_crash_recovery_and_weekly_acu_cap(tmp_path):
    state_file = tmp_path / "state.json"
    st = StateStore(state_file, weekly_cloud_acu_cap=100.0)
    st.start_attempt("M01-02", model="swe-2-1-max", ticket_class="risky-core", worktree_path=tmp_path / "wt1", branch="work/M01-02", pid=999999)
    st.start_attempt("M06-01", model="swe-2-1-max", ticket_class="risky-core", worktree_path=tmp_path / "wt2", branch="work/M06-01", pid=999998)
    st.start_attempt("M06-01", model="swe-2-1-max", ticket_class="risky-core", worktree_path=tmp_path / "wt2", branch="work/M06-01", pid=999998)

    # Reload in a fresh StateStore simulating restart after crash
    st2 = StateStore(state_file, weekly_cloud_acu_cap=100.0)
    recovered = st2.reconcile_on_startup(max_attempts=2)
    assert set(recovered) == {"M01-02", "M06-01"}
    assert st2.get_ticket("M01-02")["status"] == "interrupted"
    assert st2.get_ticket("M01-02")["attempts"] == 1
    assert st2.get_ticket("M06-01")["status"] == "needs-attention"
    assert st2.get_ticket("M06-01")["attempts"] == 2

    # Weekly cloud ACU cap enforcement
    assert st2.can_escalate_to_cloud() is True
    st2.record_cloud_acu("M06-01", 60.0)
    assert st2.can_escalate_to_cloud() is True
    st2.record_cloud_acu("M03-03", 40.0)
    assert st2.can_escalate_to_cloud() is False

    # Simulate week rollover
    st2.data["cloud_acu"]["week_key"] = "1999-W01"
    st2.save()
    st3 = StateStore(state_file, weekly_cloud_acu_cap=100.0)
    assert st3.can_escalate_to_cloud() is True
    assert st3.data["cloud_acu"]["used_acus"] == 0.0


def test_lock_sha256_verification(tmp_path):
    (tmp_path / "e2e").mkdir()
    f = tmp_path / "e2e" / "file.py"
    f.write_text("print('ok')\n", encoding="utf-8")
    h = hashlib.sha256(f.read_bytes()).hexdigest()
    (tmp_path / "e2e" / "LOCK.sha256").write_text(f"{h}  e2e/file.py\n", encoding="utf-8")

    ok, msg = verify_lock_sha256(tmp_path)
    assert ok, msg

    f.write_text("print('tampered')\n", encoding="utf-8")
    ok2, msg2 = verify_lock_sha256(tmp_path)
    assert not ok2 and "FAILED" in msg2


# ---------------------------------------------------------------------------
# Full integration tests with fake `devin` CLI + real git worktrees
# ---------------------------------------------------------------------------


def test_integration_parallel_workers_serialized_integrator_and_epic_push(tmp_path):
    epics = [
        {"id": "M01", "slug": "state-store", "title": "State store"},
        {"id": "M02", "slug": "tool-layer", "title": "Tool layer"},
    ]
    tickets = [
        {"id": "M01-02", "slug": "workflow", "title": "Durable workflow steps", "epic": "M01", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-1"], "body": "Touches db/"},
        {"id": "M01-03", "slug": "retries", "title": "Per-call retry", "epic": "M01", "priority": "P0", "size": "S", "depends_on": ["M01-02"], "reqs": ["REQ-2"], "body": "Touches db/"},
        {"id": "M02-01", "slug": "registry", "title": "Tool registry", "epic": "M02", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-3"], "body": "Touches tools/"},
    ]
    repo, remote = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=True)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M01-02": {"action": "succeed", "file": "db/workflow.py"},
        "M01-03": {"action": "succeed", "file": "db/retry.py"},
        "M02-01": {"action": "succeed", "file": "tools/registry.py", "sleep": 0.25},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=2,
        devin_bin=str(fake_devin),
        push_cadence="epic",
        check_commands=[[sys.executable, "-c", "print('checks ok')"]],
    )
    orch = Orchestrator(cfg)
    summary = orch.run()

    assert set(summary.completed) == {"M01-02", "M01-03", "M02-01"}
    assert summary.failed_needs_attention == []
    assert summary.report_path and summary.report_path.exists()

    # Verify CLI flags and model routing
    calls = [json.loads(line) for line in calls_log.read_text(encoding="utf-8").splitlines()]
    worker_calls = [c for c in calls if not c.get("is_review")]
    by_tid = {c["ticket"]: c for c in worker_calls}
    assert by_tid["M01-02"]["model"] == "swe-2-1-max"
    assert by_tid["M01-03"]["model"] == "swe-2-1-max"
    assert by_tid["M02-01"]["model"] == "swe-2-1-medium"
    for c in calls:
        assert c["permission_mode"] == "bypass"
        assert c["respect_workspace_trust"] == "false"

    # Verify D6 commit messages on main (one commit per ticket)
    log_out = _git(repo, "log", "--format=%s", "-n", "4").stdout.splitlines()
    assert set(log_out[:3]) == {
        "M01-02: Durable workflow steps",
        "M01-03: Per-call retry",
        "M02-01: Tool registry",
    }

    # Verify TRACKER.md activity log and plan.py clean
    tracker_text = (repo / "docs" / "plan" / "TRACKER.md").read_text(encoding="utf-8")
    assert "M01-02 done" in tracker_text
    assert "M01-03 done" in tracker_text
    assert "M02-01 done" in tracker_text
    plan_check = subprocess.run([sys.executable, "-I", "scripts/plan.py"], cwd=str(repo), capture_output=True, text=True)
    assert plan_check.returncode == 0, plan_check.stdout + plan_check.stderr

    # Verify worktrees and work/* branches were cleaned up
    branches = _git(repo, "branch", "--list", "work/*").stdout.strip()
    assert branches == ""

    # Verify both completed epics were pushed to origin/main
    local_head = _git(repo, "rev-parse", "main").stdout.strip()
    remote_head = _git(remote, "rev-parse", "main").stdout.strip()
    assert local_head == remote_head
    assert set(orch.state.data["pushed_epics"]) == {"M01", "M02"}


def test_integration_retry_then_succeed_and_escalation_after_two_failures(tmp_path):
    epics = [
        {"id": "M01", "slug": "state-store", "title": "State store"},
        {"id": "M06", "slug": "audit-redaction", "title": "Redaction"},
    ]
    tickets = [
        {"id": "M01-02", "slug": "workflow", "title": "Durable workflow", "epic": "M01", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-1"], "body": "Touches db/"},
        {"id": "M06-01", "slug": "audit", "title": "Audit model", "epic": "M06", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-2"], "body": "Touches audit/"},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M01-02#1": {"action": "fail", "message": "boom on attempt 1"},
        "M01-02#2": {"action": "succeed", "file": "db/workflow.py"},
        "M06-01#1": {"action": "fail", "message": "redaction error 1"},
        "M06-01#2": {"action": "fail", "message": "redaction error 2"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=2,
        max_attempts=2,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[[sys.executable, "-c", "print('ok')"]],
    )
    orch = Orchestrator(cfg)
    summary = orch.run()

    assert summary.completed == ["M01-02"]
    assert summary.failed_needs_attention == ["M06-01"]

    calls = [json.loads(line) for line in calls_log.read_text(encoding="utf-8").splitlines()]
    m01_calls = [c for c in calls if c["ticket"] == "M01-02"]
    m06_calls = [c for c in calls if c["ticket"] == "M06-01"]
    assert len(m01_calls) == 2 and m01_calls[1]["has_prev_failure"] is True
    assert len(m06_calls) == 2 and all(c["model"] == "swe-2-1-max" for c in m06_calls)

    # Escalation bundle & preserved worktree exist for M06-01
    m06_rec = orch.state.get_ticket("M06-01")
    assert m06_rec["status"] == "needs-attention"
    bundle = Path(m06_rec["escalation_bundle"])
    assert (bundle / "escalation.md").exists()
    assert (bundle / "last-error.log").exists()
    assert (bundle / "diff.patch").exists()
    assert Path(m06_rec["worktree_path"]).exists()


def test_integration_diff_guardrails_reject_env_tracker_and_locked_files(tmp_path):
    epics = [{"id": "M02", "slug": "tool-layer", "title": "Tool layer"}]
    tickets = [
        {"id": "M02-01", "slug": "env-leak", "title": "Bad env edit", "epic": "M02", "priority": "P0", "size": "S", "depends_on": [], "reqs": ["REQ-1"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M02-01#1": {"action": "touch_env"},
        "M02-01#2": {"action": "touch_tracker"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=1,
        max_attempts=2,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
    )
    orch = Orchestrator(cfg)
    head_before = _git(repo, "rev-parse", "main").stdout.strip()
    summary = orch.run()
    head_after = _git(repo, "rev-parse", "main").stdout.strip()

    assert summary.completed == []
    assert summary.failed_needs_attention == ["M02-01"]
    assert head_before == head_after
    assert "TRACKER.md" in orch.state.get_ticket("M02-01")["last_error"]
    # Attempt 1 created .env; verify it was rejected BEFORE auto-commit (never written to git history)
    hist = orch.state.get_ticket("M02-01")["history"]
    assert "Refusing to commit forbidden secret/env" in hist[0]["error"]
    git_log_all = _git(repo, "log", "--all", "--stat").stdout
    assert ".env" not in git_log_all

    # Also verify locked file guardrail directly
    _git(repo, "checkout", "-b", "work/locked-test")
    (repo / "e2e" / "sample.txt").write_text("changed\n", encoding="utf-8")
    _git(repo, "add", "e2e/sample.txt")
    _git(repo, "commit", "-m", "touch locked")
    violations = check_diff_guardrails(
        worktree_path=repo,
        main_branch="main",
        branch="work/locked-test",
        ticket={"_text": "Regular ticket without lock auth"},
    )
    assert any("Locked file" in v for v in violations)
    allowed = check_diff_guardrails(
        worktree_path=repo,
        main_branch="main",
        branch="work/locked-test",
        ticket={"_text": "Run make lock to update e2e/LOCK.sha256"},
    )
    assert allowed == []

    # Verify non-ASCII / quoted paths under locked prefixes are caught via raw -z diff output
    _git(repo, "checkout", "main")
    _git(repo, "checkout", "-b", "work/locked-unicode-test")
    (repo / "e2e" / "café.txt").write_text("tampered\n", encoding="utf-8")
    _git(repo, "add", "e2e/café.txt")
    _git(repo, "commit", "-m", "add non-ascii locked file")
    unicode_violations = check_diff_guardrails(
        worktree_path=repo,
        main_branch="main",
        branch="work/locked-unicode-test",
        ticket={"_text": "Regular ticket without lock auth"},
    )
    assert any("Locked file" in v and "e2e/café.txt" in v for v in unicode_violations)

    # Verify escalation bundle omits committed credential files from diff.patch
    _git(repo, "checkout", "main")
    _git(repo, "checkout", "-b", "work/cred-bundle-test")
    (repo / "secret.pem").write_text("TOP_SECRET_KEY_MATERIAL\n", encoding="utf-8")
    (repo / "safe.txt").write_text("safe change\n", encoding="utf-8")
    _git(repo, "add", "secret.pem", "safe.txt")
    _git(repo, "commit", "-m", "worker committed secret and safe file")
    bundle_dir = write_escalation_bundle(
        config=cfg,
        state=orch.state,
        ticket={"id": "M02-01", "title": "Bad env edit", "epic": "M02", "_path": "M02-tool-layer/M02-01-env-leak.md"},
        model="swe-2-1-medium",
        ticket_class="standard",
        worktree_path=repo,
        branch="work/cred-bundle-test",
        error="Forbidden secret/env file in diff: secret.pem",
        run_dir=tmp_path / "run-cred",
    )
    patch_text = (bundle_dir / "diff.patch").read_text(encoding="utf-8")
    assert "TOP_SECRET_KEY_MATERIAL" not in patch_text
    assert "Omitted forbidden credential/env file(s)" in patch_text
    assert "safe change" in patch_text


def test_integration_worker_timeout_kills_process_group(tmp_path):
    epics = [{"id": "M02", "slug": "tool-layer", "title": "Tool layer"}]
    tickets = [
        {"id": "M02-01", "slug": "slow", "title": "Slow worker", "epic": "M02", "priority": "P0", "size": "S", "depends_on": [], "reqs": ["REQ-1"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M02-01": {"action": "succeed", "sleep": 10},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=1,
        max_attempts=1,
        attempt_timeout_s=1,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
    )
    orch = Orchestrator(cfg)
    summary = orch.run()
    assert summary.failed_attempts == ["M02-01"]
    assert summary.failed_needs_attention == ["M02-01"]
    assert "timeout" in orch.state.get_ticket("M02-01")["last_error"].lower()


def test_cli_once_returns_nonzero_on_failed_attempt(tmp_path, capsys):
    epics = [{"id": "M02", "slug": "tool-layer", "title": "Tool layer"}]
    tickets = [
        {"id": "M02-01", "slug": "failing", "title": "Failing worker", "epic": "M02", "priority": "P0", "size": "S", "depends_on": [], "reqs": ["REQ-1"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M02-01": {"action": "fail", "message": "simulated worker failure"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    rc = cli.main([
        "--repo", str(repo),
        "--devin-bin", str(fake_devin),
        "run",
        "--workers", "1",
        "--max-tickets", "1",
        "--once",
        "--no-review",
    ])

    assert rc == 1
    out = capsys.readouterr().out
    assert "Completed: none" in out
    assert "Failed attempts: M02-01" in out


def test_integration_m01_checkpoint_pauses_then_resume_continues(tmp_path):
    epics = [
        {"id": "M01", "slug": "state-store", "title": "State store"},
        {"id": "M05", "slug": "alert-ingestion", "title": "Alerts"},
    ]
    tickets = [
        {"id": "M01-04", "slug": "durable-tasks", "title": "Durable background tasks", "epic": "M01", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-1"]},
        {"id": "M05-01", "slug": "alerts", "title": "Alert intake", "epic": "M05", "priority": "P0", "size": "M", "depends_on": ["M01-04"], "reqs": ["REQ-2"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M01-04": {"action": "succeed", "file": "src/m01_04.py"},
        "M05-01": {"action": "succeed", "file": "src/m05_01.py"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=2,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
    )
    summary = Orchestrator(cfg).run()

    assert summary.completed == ["M01-04"]
    assert summary.checkpoint == "m01-durable-recovery"
    assert summary.checkpoint_ticket == "M01-04"
    assert "checkpoint m01-durable-recovery" in summary.stopped_reason

    # After the human checkpoint report, a fresh run sees M01-04 done on main and continues.
    resumed = Orchestrator(cfg, state=StateStore(cfg.state_file)).run()
    assert resumed.completed == ["M05-01"]
    assert resumed.checkpoint == ""


def test_integration_before_dispatch_checkpoint_blocks_until_allowed(tmp_path):
    epics = [
        {"id": "M03", "slug": "policy-engine", "title": "Policy"},
        {"id": "M05", "slug": "alert-ingestion", "title": "Alerts"},
    ]
    tickets = [
        {"id": "M03-08", "slug": "outcomes", "title": "Execution outcomes", "epic": "M03", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-1"]},
        {"id": "M05-01", "slug": "alerts", "title": "Alert intake", "epic": "M05", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-2"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M03-08": {"action": "succeed", "file": "src/m03_08.py"},
        "M05-01": {"action": "succeed", "file": "src/m05_01.py"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=2,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
    )
    blocked = Orchestrator(cfg).run()
    assert blocked.completed == []
    assert blocked.checkpoint == "external-writes"
    assert blocked.checkpoint_ticket == "M03-08"
    assert not calls_log.exists()

    allowed_cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=2,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
        allowed_checkpoints=("external-writes",),
    )
    allowed = Orchestrator(allowed_cfg, state=StateStore(cfg.state_file)).run()
    assert set(allowed.completed) == {"M03-08", "M05-01"}
    assert allowed.checkpoint == ""


def test_cli_status_dry_run_and_report(tmp_path, capsys):
    epics = [{"id": "M01", "slug": "state-store", "title": "State store"}]
    tickets = [
        {"id": "M01-02", "slug": "workflow", "title": "Durable workflow", "epic": "M01", "priority": "P0", "size": "M", "depends_on": [], "reqs": ["REQ-1"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)

    assert cli.main(["--repo", str(repo), "status"]) == 0
    out = capsys.readouterr().out
    assert "M01-02" in out and "swe-2-1-max" in out

    assert cli.main(["--repo", str(repo), "run", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "WOULD RUN M01-02" in out

    assert cli.main(["--repo", str(repo), "record-cloud-acu", "M01-02", "5.5"]) == 0

    state = StateStore(repo / ".local-orchestrator" / "state.json")
    state.start_attempt("M01-02", model="swe-2-1-max", ticket_class="risky-core", worktree_path=tmp_path / "wt", branch="work/M01-02")
    state.mark_attempt_failed("M01-02", error="old queue spec failed", diff_summary="", max_attempts=2)
    assert cli.main([
        "--repo", str(repo), "reset-ticket", "M01-02", "--reason", "D25 replaced the hand-rolled queue spec with DBOS"
    ]) == 0

    out_report = tmp_path / "custom-report.md"
    assert cli.main(["--repo", str(repo), "report", "--output", str(out_report)]) == 0
    assert out_report.exists()
    report_text = out_report.read_text(encoding="utf-8")
    assert "5.5" in report_text
    assert "## Reset Tickets" in report_text
    assert "D25 replaced the hand-rolled queue spec with DBOS" in report_text
    assert "old queue spec failed" in report_text
    assert cli.main(["--repo", str(repo), "review"]) == 0
    assert "No pending unreviewed tickets." in capsys.readouterr().out


def test_review_trigger_policy_big_risky_vs_small_batch(tmp_path):
    assert is_big_or_risky_ticket({"id": "M01-02", "epic": "M01", "size": "S"}) is True
    assert is_big_or_risky_ticket({"id": "M04-01", "epic": "M04", "size": "L"}) is True
    assert is_big_or_risky_ticket({"id": "M04-02", "epic": "M04", "size": "XL"}) is True
    assert is_big_or_risky_ticket({"id": "M04-03", "epic": "M04", "size": "S"}) is False

    st = StateStore(tmp_path / "state.json")
    assert st.should_trigger_review(batch_size=3)[0] is False

    st.record_unreviewed_ticket("M02-01", commit_sha="aaa", size="S", ticket_class="standard", title="Small 1")
    st.record_unreviewed_ticket("M04-01", commit_sha="bbb", size="M", ticket_class="standard", title="Small 2")
    assert st.should_trigger_review(batch_size=3)[0] is False
    assert st.should_trigger_review(batch_size=3, flush=True)[0] is True

    # 3rd small ticket reaches batch threshold
    st.record_unreviewed_ticket("M05-01", commit_sha="ccc", size="S", ticket_class="standard", title="Small 3")
    ok, reason = st.should_trigger_review(batch_size=3)
    assert ok is True and "batch threshold" in reason

    # Clear and verify a single big (L) or risky-core ticket triggers immediately
    st.record_review_result(
        review_id="r1",
        tickets=["M02-01", "M04-01", "M05-01"],
        outcome="clean",
        model="swe-2-1-max",
        report_path=None,
    )
    assert st.pending_review_tickets() == []

    st.record_unreviewed_ticket("M07-01", commit_sha="ddd", size="L", ticket_class="standard-large", title="Big L")
    ok2, reason2 = st.should_trigger_review(batch_size=3)
    assert ok2 is True and "big/risky" in reason2


def test_integration_review_pass_batches_small_and_triggers_immediately_on_big(tmp_path):
    epics = [
        {"id": "M02", "slug": "tool-layer", "title": "Tool layer"},
        {"id": "M04", "slug": "auth", "title": "Auth"},
    ]
    tickets = [
        {"id": "M02-01", "slug": "s1", "title": "Small one", "epic": "M02", "priority": "P0", "size": "S", "depends_on": [], "reqs": ["REQ-1"]},
        {"id": "M02-02", "slug": "s2", "title": "Small two", "epic": "M02", "priority": "P0", "size": "M", "depends_on": ["M02-01"], "reqs": ["REQ-2"]},
        {"id": "M02-03", "slug": "s3", "title": "Small three", "epic": "M02", "priority": "P0", "size": "S", "depends_on": ["M02-02"], "reqs": ["REQ-3"]},
        {"id": "M04-01", "slug": "big1", "title": "Big feature", "epic": "M04", "priority": "P1", "size": "L", "depends_on": ["M02-03"], "reqs": ["REQ-4"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "M02-01": {"action": "succeed", "file": "src/s1.py"},
        "M02-02": {"action": "succeed", "file": "src/s2.py"},
        "M02-03": {"action": "succeed", "file": "src/s3.py"},
        "M04-01": {"action": "succeed", "file": "src/big1.py"},
        # 1st review (batch of 3 small tickets) applies a fix; 2nd review (big L ticket) is clean
        "REVIEW#1": {"action": "succeed", "file": "src/review_fix.py", "content": "fixed = True\n"},
        "REVIEW#2": {"action": "clean"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        max_workers=1,
        devin_bin=str(fake_devin),
        review_enabled=True,
        review_model="swe-2-1-max",
        review_batch_size=3,
        push_cadence="never",
        check_commands=[[sys.executable, "-c", "print('checks ok')"]],
    )
    orch = Orchestrator(cfg)
    summary = orch.run()

    assert summary.completed == ["M02-01", "M02-02", "M02-03", "M04-01"]
    assert len(summary.reviews) == 2

    # First review covered the 3 small tickets and committed a fix to main
    r1, r2 = summary.reviews
    assert r1.tickets == ["M02-01", "M02-02", "M02-03"]
    assert r1.outcome == "fixed"
    assert r1.fix_commit_sha
    assert (repo / "src" / "review_fix.py").exists()

    # Second review ran immediately after big L ticket M04-01 and was clean
    assert r2.tickets == ["M04-01"]
    assert r2.outcome == "clean"
    assert r2.fix_commit_sha == ""

    # Both reviews ran on swe-2-1-max
    calls = [json.loads(line) for line in calls_log.read_text(encoding="utf-8").splitlines()]
    rev_calls = [c for c in calls if c.get("is_review")]
    assert len(rev_calls) == 2
    assert all(c["model"] == "swe-2-1-max" for c in rev_calls)

    # Review fix commit message is on main and report includes Local Review Passes
    log_out = _git(repo, "log", "--format=%s", "-n", "6").stdout.splitlines()
    assert "review: fix findings for M02-01, M02-02, M02-03" in log_out
    assert summary.report_path and "Local Review Passes" in summary.report_path.read_text(encoding="utf-8")

    # No leftover review branches
    assert _git(repo, "branch", "--list", "review/*").stdout.strip() == ""


def test_integration_review_pass_rejects_unsafe_diff_without_touching_main(tmp_path):
    epics = [{"id": "M04", "slug": "auth", "title": "Auth"}]
    tickets = [
        {"id": "M04-01", "slug": "big1", "title": "Big feature", "epic": "M04", "priority": "P0", "size": "L", "depends_on": [], "reqs": ["REQ-1"]},
    ]
    repo, _ = _create_test_repo(tmp_path, epics=epics, tickets=tickets, with_remote=False)
    scenario_path = tmp_path / "scenario.json"
    calls_log = tmp_path / "calls.jsonl"
    scenario_path.write_text(json.dumps({
        "REVIEW": {"action": "touch_env"},
    }), encoding="utf-8")
    fake_devin = _create_fake_devin(tmp_path, scenario_path, calls_log)

    cfg = OrchestratorConfig(
        repo_root=repo,
        devin_bin=str(fake_devin),
        push_cadence="never",
        check_commands=[],
    )
    st = StateStore(cfg.state_file)
    head_before = _git(repo, "rev-parse", "main").stdout.strip()
    st.record_unreviewed_ticket("M04-01", commit_sha=head_before, size="L", ticket_class="standard-large", title="Big feature")

    res = run_review_pass(
        config=cfg,
        state=st,
        pending_tickets=st.pending_review_tickets(),
        trigger_reason="test unsafe review fix",
        run_dir=tmp_path / "rev-run",
    )
    head_after = _git(repo, "rev-parse", "main").stdout.strip()
    assert res.outcome == "failed"
    assert "Refusing to commit forbidden secret/env" in res.error
    assert head_before == head_after
    assert _git(repo, "branch", "--list", "review/*").stdout.strip() == ""
