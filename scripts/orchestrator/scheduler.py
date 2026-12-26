"""Scheduler: plan.py ready() integration, epic & directory disjointness."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from .config import (
    SHARED_CORE_DIRS,
    OrchestratorConfig,
    select_model,
)
from .state import StateStore, _pid_alive


def load_plan_module(repo_root: Path) -> ModuleType:
    """Load scripts/plan.py bound to repo_root/docs/plan so it works on any checkout/worktree."""
    plan_py = repo_root / "scripts" / "plan.py"
    spec = importlib.util.spec_from_file_location(f"cinipal_plan_{id(repo_root)}", plan_py)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {plan_py}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    plan_dir = repo_root / "docs" / "plan"
    mod.PLAN = plan_dir
    mod.TICKETS = plan_dir / "tickets"
    mod.TRACKER = plan_dir / "TRACKER.md"
    mod.REQS = plan_dir / "requirements.csv"
    return mod


def load_plan_state(repo_root: Path) -> tuple[dict, dict, set[str], list[str]]:
    """Load epics, tickets, decided set, and validation errors via scripts/plan.py."""
    plan = load_plan_module(repo_root)
    epics, tickets, errors = plan.load()
    errors += plan.validate(epics, tickets)
    tracker_text = plan.TRACKER.read_text(encoding="utf-8") if plan.TRACKER.exists() else ""
    done_decisions = plan.decided(tracker_text)
    return epics, tickets, done_decisions, errors


def compute_ready_tickets(repo_root: Path) -> tuple[dict, dict, list[dict], list[str]]:
    """Return (epics, tickets, sorted_ready_tickets, errors) using plan.py's ready()."""
    plan = load_plan_module(repo_root)
    epics, tickets, errors = plan.load()
    errors += plan.validate(epics, tickets)
    tracker_text = plan.TRACKER.read_text(encoding="utf-8") if plan.TRACKER.exists() else ""
    done_decisions = plan.decided(tracker_text)
    ready_list = sorted(plan.ready(tickets, done_decisions), key=lambda t: (t["priority"], t["id"]))
    return epics, tickets, ready_list, errors


def extract_shared_core_dirs(ticket: dict) -> set[str]:
    """Extract shared core directories referenced in a ticket's Scope section for disjointness checks."""
    text = ticket.get("_text", "")
    # Prefer the ## Scope section so background mentions in ## Current state don't block parallel epics
    if "## Scope" in text:
        after = text.split("## Scope", 1)[1]
        text = after.split("\n## ", 1)[0]
    touched: set[str] = set()
    for d in SHARED_CORE_DIRS:
        if d in text:
            touched.add(d)
    return touched


def select_batch(
    *,
    tickets: dict[str, dict],
    ready_tickets: list[dict],
    state: StateStore,
    active_ticket_ids: set[str],
    config: OrchestratorConfig,
) -> tuple[list[tuple[dict, str, str]], dict[str, str]]:
    """Select the next parallel batch of tickets respecting caps and disjointness.

    Returns (selected_list, skipped_reasons) where selected_list has tuples of
    (ticket_dict, model_slug, ticket_class).
    """
    # A worker can outlive the supervisor that started it (for example when a manual
    # reconciliation stops scheduling but deliberately leaves workers detached). Never
    # duplicate those tickets. While their recorded process is alive, also count them
    # against the worker cap and the epic/directory disjointness rules.
    externally_running: set[str] = set()
    for tid in tickets:
        if tid in active_ticket_ids:
            continue
        rec = state.get_ticket(tid)
        if rec.get("status") in ("running", "retrying-transient") and _pid_alive(rec.get("pid")):
            externally_running.add(tid)

    slots = config.max_workers - len(active_ticket_ids) - len(externally_running)
    if slots <= 0:
        return [], {}

    active_epics: set[str] = set()
    active_dirs: set[str] = set()
    for aid in set(active_ticket_ids) | externally_running:
        if aid in tickets:
            active_epics.add(tickets[aid]["epic"])
            active_dirs |= extract_shared_core_dirs(tickets[aid])

    selected: list[tuple[dict, str, str]] = []
    skipped: dict[str, str] = {}

    for t in ready_tickets:
        tid = t["id"]
        if tid in active_ticket_ids:
            continue
        rec = state.get_ticket(tid)
        if rec.get("status") in ("running", "retrying-transient"):
            skipped[tid] = "worker is already running outside this supervisor"
            continue
        if rec.get("status") in ("needs-attention", "escalated", "completed"):
            skipped[tid] = f"local state is {rec.get('status')}"
            continue
        if int(rec.get("attempts", 0)) >= config.max_attempts:
            skipped[tid] = f"attempt cap reached ({rec.get('attempts')}/{config.max_attempts})"
            continue

        if config.exclude_epics and t["epic"] in config.exclude_epics:
            skipped[tid] = f"epic {t['epic']} excluded (--exclude-epic)"
            continue
        if config.only_epics and t["epic"] not in config.only_epics:
            skipped[tid] = f"epic {t['epic']} not in --only-epic scope"
            continue

        if t["epic"] in active_epics:
            skipped[tid] = f"epic {t['epic']} already has an active worker"
            continue

        t_dirs = extract_shared_core_dirs(t)
        overlap = t_dirs & active_dirs
        if config.enforce_shared_core and overlap:
            skipped[tid] = f"shared core directory overlap: {', '.join(sorted(overlap))}"
            continue

        model, ticket_class = select_model(t, config)
        selected.append((t, model, ticket_class))
        active_epics.add(t["epic"])
        if config.enforce_shared_core:
            active_dirs |= t_dirs
        if len(selected) >= slots:
            break

    return selected, skipped
