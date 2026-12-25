"""Configuration, model routing, checkpoint definitions, and diff guardrails."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

CREDENTIAL_FILE_RE = re.compile(
    r"(^|/)(\.env(\..+)?|.*\.pem|.*\.key|.*\.p12|.*\.pfx|kek|id_rsa|id_ed25519)$",
    re.IGNORECASE,
)


def is_credential_path(path: str) -> bool:
    """Return True if a repo-relative path looks like a secret/env/credential file."""
    norm = path.replace("\\", "/")
    return norm != ".env.example" and bool(CREDENTIAL_FILE_RE.search(norm))

RISKY_CORE_TICKETS: frozenset[str] = frozenset({
    "M01-02",
    "M01-03",
    "M01-04",
    "M01-06",
})
RISKY_CORE_EPICS: frozenset[str] = frozenset({"M03", "M06"})

LOCKED_PREFIXES: tuple[str, ...] = ("e2e/", "agent/fixtures/", "deploy/sim/")
SHARED_CORE_DIRS: tuple[str, ...] = (
    "connector/app/",
    "api/",
    "db/",
    "gateway/",
    "control/",
    "docs/plan/",
)


@dataclass(frozen=True)
class CheckpointDef:
    id: str
    title: str
    aliases: tuple[str, ...]
    trigger_tickets: tuple[str, ...]
    gated_dep_roots: frozenset[str]
    gated_epics_exempt: frozenset[str] = frozenset()
    exempt_tickets: frozenset[str] = frozenset()
    description: str = ""


CHECKPOINTS: tuple[CheckpointDef, ...] = (
    CheckpointDef(
        id="checkpoint_1_m01_recovery",
        title="Checkpoint 1: M01 queue & crash recovery done",
        aliases=("1", "m01", "checkpoint-1", "checkpoint_1"),
        trigger_tickets=("M01-04",),
        gated_dep_roots=frozenset({"M01-02", "M01-03", "M01-04", "M01-06"}),
        gated_epics_exempt=frozenset({"M01"}),
        exempt_tickets=frozenset({"M06-01", "M06-02"}),
        description=(
            "Wait for Igor's approval after M01-04 (queue crash recovery) is done "
            "before admitting post-M01 tickets that depend on durable queue guarantees. "
            "M06-01 and M06-02 are never blocked by this checkpoint."
        ),
    ),
    CheckpointDef(
        id="checkpoint_2_m03_writes",
        title="Checkpoint 2: Before any real write (M03 demo proof)",
        aliases=("2", "m03", "checkpoint-2", "checkpoint_2"),
        trigger_tickets=("M03-03", "M03-08", "M03-09"),
        gated_dep_roots=frozenset({"M03-03", "M03-04", "M03-08"}),
        gated_epics_exempt=frozenset({"M03"}),
        exempt_tickets=frozenset(),
        description=(
            "Wait for Igor's approval after M03 write-gate enforcement, execution, and "
            "action history are done and demo-proven before enabling any external write adapter."
        ),
    ),
    CheckpointDef(
        id="checkpoint_3_live_paging",
        title="Checkpoint 3: Before live paging",
        aliases=("3", "m08", "checkpoint-3", "checkpoint_3"),
        trigger_tickets=("M08-10",),
        gated_dep_roots=frozenset({"M08-10"}),
        gated_epics_exempt=frozenset(),
        exempt_tickets=frozenset(),
        description=(
            "Wait for Igor's approval and 1-week shadow mode evidence after M08-10 "
            "before switching M08 from shadow mode to live paging."
        ),
    ),
)

CHECKPOINT_BY_ID: dict[str, CheckpointDef] = {c.id: c for c in CHECKPOINTS}


def resolve_checkpoint_id(name: str) -> str:
    """Resolve a checkpoint id or alias (e.g. '1', 'm01', 'checkpoint_1_m01_recovery')."""
    key = name.strip().lower()
    if key in CHECKPOINT_BY_ID:
        return key
    for cp in CHECKPOINTS:
        if key in cp.aliases:
            return cp.id
    valid = ", ".join(cp.id for cp in CHECKPOINTS)
    raise ValueError(f"Unknown checkpoint {name!r}. Valid checkpoints: {valid}")


@dataclass
class OrchestratorConfig:
    repo_root: Path
    max_workers: int = 3
    devin_bin: str = "devin"
    standard_model: str = "swe-2.1-medium"
    large_model: str = "swe-2.1-high"
    risky_model: str = "swe-2.1-max"
    max_attempts: int = 2
    attempt_timeout_s: int = 1500
    weekly_cloud_acu_cap: float = 100.0
    push_cadence: str = "epic"  # "epic" | "ticket" | "never"
    remote_name: str = "origin"
    main_branch: str = "main"
    state_dir: Path | None = None
    worktree_dir: Path | None = None
    check_commands: list[list[str]] | None = None
    run_plan_check: bool = True
    run_lock_check: bool = True
    extra_devin_args: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.repo_root = Path(self.repo_root).resolve()
        if self.max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.attempt_timeout_s <= 0:
            raise ValueError("attempt_timeout_s must be > 0")
        if self.push_cadence not in ("epic", "ticket", "never"):
            raise ValueError(f"Invalid push_cadence {self.push_cadence!r}; expected 'epic', 'ticket', or 'never'")
        if self.state_dir is None:
            self.state_dir = self.repo_root / ".local-orchestrator"
        else:
            self.state_dir = Path(self.state_dir).resolve()
        if self.worktree_dir is None:
            self.worktree_dir = self.repo_root / ".worktrees"
        else:
            self.worktree_dir = Path(self.worktree_dir).resolve()

    @property
    def state_file(self) -> Path:
        return self.state_dir / "state.json"

    @property
    def integrate_lock_file(self) -> Path:
        return self.state_dir / "integrate.lock"

    @property
    def runs_dir(self) -> Path:
        return self.state_dir / "runs"

    @property
    def checkpoints_dir(self) -> Path:
        return self.state_dir / "checkpoints"


def is_risky_core_ticket(ticket: dict) -> bool:
    """Return True for risky core tickets (M01 queue/crash recovery, M06 redaction, M03 write gate)."""
    tid = ticket.get("id", "")
    epic = ticket.get("epic", "")
    return tid in RISKY_CORE_TICKETS or epic in RISKY_CORE_EPICS


def select_model(ticket: dict, config: OrchestratorConfig) -> tuple[str, str]:
    """Select the local Devin CLI model and ticket class per Igor's routing decision.

    Risky core tickets run on free local SWE-2.1 Max first and escalate to cloud
    only after two local failures.
    """
    if is_risky_core_ticket(ticket):
        return config.risky_model, "risky-core"
    size = str(ticket.get("size", "")).upper()
    if size in ("L", "XL") and config.large_model:
        return config.large_model, "standard-large"
    return config.standard_model, "standard"
