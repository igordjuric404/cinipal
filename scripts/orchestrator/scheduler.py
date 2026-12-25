"""Scheduler: plan.py ready() integration, checkpoint gates, epic & directory disjointness."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from .config import (
    CHECKPOINTS,
    SHARED_CORE_DIRS,
    OrchestratorConfig,
    select_model,
)
from .state import StateStore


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


def transitive_dependencies(ticket_id: str, tickets: dict[str, dict]) -> set[str]:
    """Compute all transitive ticket dependencies for ticket_id."""
    seen: set[str] = set()
    stack = list(tickets.get(ticket_id, {}).get("depends_on", []))
    while stack:
        dep = stack.pop()
        if dep in seen:
            continue
        seen.add(dep)
        if dep in tickets:
            stack.extend(tickets[dep].get("depends_on", []))
    return seen


def evaluate_checkpoints(tickets: dict[str, dict], state: StateStore) -> list[str]:
    """Transition checkpoints to waiting_approval once all trigger tickets are done."""
    newly_triggered: list[str] = []
    for cp in CHECKPOINTS:
        if state.checkpoint_status(cp.id) != "pending":
            continue
        if all(tickets.get(tid, {}).get("status") == "done" for tid in cp.trigger_tickets):
            if state.trigger_checkpoint(cp.id):
                newly_triggered.append(cp.id)
    return newly_triggered


def blocking_checkpoint_for_ticket(
    ticket: dict,
    tickets: dict[str, dict],
    state: StateStore,
) -> str | None:
    """Return the id of an unapproved checkpoint that blocks this ticket, or None."""
    tid = ticket["id"]
    epic = ticket["epic"]
    deps = transitive_dependencies(tid, tickets)
    for cp in CHECKPOINTS:
        if state.checkpoint_status(cp.id) == "approved":
            continue
        if tid in cp.exempt_tickets:
            continue
        if epic in cp.gated_epics_exempt:
            continue
        if deps & cp.gated_dep_roots:
            return cp.id
    return None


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
    """Select the next parallel batch of tickets respecting caps, checkpoints, and disjointness.

    Returns (selected_list, skipped_reasons) where selected_list has tuples of
    (ticket_dict, model_slug, ticket_class).
    """
    slots = config.max_workers - len(active_ticket_ids)
    if slots <= 0:
        return [], {}

    active_epics: set[str] = set()
    active_dirs: set[str] = set()
    for aid in active_ticket_ids:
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
        if rec.get("status") in ("needs-attention", "escalated", "completed"):
            skipped[tid] = f"local state is {rec.get('status')}"
            continue
        if int(rec.get("attempts", 0)) >= config.max_attempts:
            skipped[tid] = f"attempt cap reached ({rec.get('attempts')}/{config.max_attempts})"
            continue

        gate = blocking_checkpoint_for_ticket(t, tickets, state)
        if gate is not None:
            skipped[tid] = f"gated by unapproved {gate}"
            continue

        if t["epic"] in active_epics:
            skipped[tid] = f"epic {t['epic']} already has an active worker"
            continue

        t_dirs = extract_shared_core_dirs(t)
        overlap = t_dirs & active_dirs
        if overlap:
            skipped[tid] = f"shared core directory overlap: {', '.join(sorted(overlap))}"
            continue

        model, ticket_class = select_model(t, config)
        selected.append((t, model, ticket_class))
        active_epics.add(t["epic"])
        active_dirs |= t_dirs
        if len(selected) >= slots:
            break

    return selected, skipped
