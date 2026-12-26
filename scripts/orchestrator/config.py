"""Configuration, model routing, and diff guardrails."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

LOG = logging.getLogger("local_orchestrator")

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

# Human-review checkpoints required before the unattended run may continue past
# durability, external-write, or live-paging boundaries. Values are stable checkpoint names.
CHECKPOINT_AFTER_COMPLETION: dict[str, str] = {
    "M01-04": "m01-durable-recovery",
}
CHECKPOINT_BEFORE_DISPATCH: dict[str, str] = {
    "M03-08": "external-writes",
    "M08-10": "live-paging",
}
CHECKPOINT_NAMES: frozenset[str] = frozenset(CHECKPOINT_AFTER_COMPLETION.values()) | frozenset(
    CHECKPOINT_BEFORE_DISPATCH.values()
)

SHARED_CORE_DIRS: tuple[str, ...] = (
    "connector/app/",
    "api/",
    "db/",
    "gateway/",
    "control/",
    "docs/plan/",
)


@dataclass
class OrchestratorConfig:
    repo_root: Path
    max_workers: int = 3
    devin_bin: str = "devin"
    standard_model: str = "swe-2-1-medium"
    large_model: str = "swe-2-1-high"
    risky_model: str = "swe-2-1-max"
    max_attempts: int = 2
    attempt_timeout_s: int = 3600
    idle_timeout_s: int = 0
    transient_error_grace_s: int = 15
    max_transient_retries: int = 2
    transient_backoff_s: int = 15
    heartbeat_interval_s: int = 30
    review_enabled: bool = True
    review_model: str = "swe-2-1-max"
    review_batch_size: int = 3
    review_timeout_s: int = 1200
    weekly_cloud_acu_cap: float = 100.0
    push_cadence: str = "epic"  # "epic" | "ticket" | "never"
    remote_name: str = "origin"
    main_branch: str = "main"
    exclude_epics: tuple[str, ...] = ()
    only_epics: tuple[str, ...] | None = None
    allowed_checkpoints: tuple[str, ...] = ()
    state_dir: Path | None = None
    worktree_dir: Path | None = None
    check_commands: list[list[str]] | None = None
    run_plan_check: bool = True
    run_lock_check: bool = True
    extra_devin_args: list[str] = field(default_factory=list)
    # Remaining tickets all mention connector/app/; the serialized integrator
    # rebases one at a time, so overlapping worktrees are allowed when True.
    enforce_shared_core: bool = True

    def __post_init__(self) -> None:
        self.repo_root = Path(self.repo_root).resolve()
        if self.max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.attempt_timeout_s <= 0:
            raise ValueError("attempt_timeout_s must be > 0")
        if self.review_batch_size < 1:
            raise ValueError("review_batch_size must be >= 1")
        if self.review_timeout_s <= 0:
            raise ValueError("review_timeout_s must be > 0")
        if self.push_cadence not in ("epic", "ticket", "never"):
            raise ValueError(f"Invalid push_cadence {self.push_cadence!r}; expected 'epic', 'ticket', or 'never'")
        if self.only_epics is not None and not self.only_epics:
            self.only_epics = None
        if self.only_epics and set(self.only_epics) & set(self.exclude_epics):
            overlap = sorted(set(self.only_epics) & set(self.exclude_epics))
            raise ValueError(f"Epics in both --only-epic and --exclude-epic: {', '.join(overlap)}")
        unknown_checkpoints = sorted(set(self.allowed_checkpoints) - set(CHECKPOINT_NAMES))
        if unknown_checkpoints:
            raise ValueError(
                f"Unknown checkpoint(s): {', '.join(unknown_checkpoints)}; expected one of {', '.join(sorted(CHECKPOINT_NAMES))}"
            )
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
    def live_status_file(self) -> Path:
        return self.state_dir / "live-status.json"

    @property
    def events_file(self) -> Path:
        return self.state_dir / "events.jsonl"


def apply_epic_filter_file(config: OrchestratorConfig) -> bool:
    """Re-read the optional epic filter file and apply it to config in place.

    `.local-orchestrator/epic-filter.json` (JSON object with optional
    `exclude_epics` and/or `only_epics` string lists) overrides the CLI flags
    so the scope of a running orchestrator can be changed without stopping it.
    An absent file leaves config unchanged; an empty object resets to no filter.
    Returns True when a filter file was found and applied.
    """
    path = config.state_dir / "epic-filter.json"
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        LOG.warning("Ignoring unreadable epic filter file %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        LOG.warning("Ignoring epic filter file %s: expected a JSON object", path)
        return False
    exclude = data.get("exclude_epics") or []
    only = data.get("only_epics") or None
    config.exclude_epics = tuple(str(e) for e in exclude)
    config.only_epics = tuple(str(e) for e in only) if only else None
    return True


def is_risky_core_ticket(ticket: dict) -> bool:
    """Return True for risky core tickets (M01 queue/crash recovery, M06 redaction, M03 write gate)."""
    tid = ticket.get("id", "")
    epic = ticket.get("epic", "")
    return tid in RISKY_CORE_TICKETS or epic in RISKY_CORE_EPICS


def is_big_or_risky_ticket(ticket: dict) -> bool:
    """Return True if a ticket should trigger an immediate local SWE-2.1 Max review pass."""
    size = str(ticket.get("size", "")).upper()
    return is_risky_core_ticket(ticket) or size in ("L", "XL")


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
