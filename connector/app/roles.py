"""M07-02: Investigation team roles (investigator, verifier, communicator) and data-source scope."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from . import messages as M

ALL_DATA_SOURCES: tuple[str, ...] = ("metrics", "logs", "traces", "deploys", "code")
AVAILABLE_DATA_SOURCES: tuple[str, ...] = ("metrics", "logs")
UNAVAILABLE_DATA_SOURCES: tuple[str, ...] = ("traces", "deploys", "code")

_SOURCE_ALIASES: dict[str, str] = {
    "metric": "metrics",
    "metrics": "metrics",
    "log": "logs",
    "logs": "logs",
    "trace": "traces",
    "traces": "traces",
    "deploy": "deploys",
    "deploys": "deploys",
    "code": "code",
}

QUERY_HELPER_ALLOW_RULES: tuple[str, ...] = (
    "Bash(cinipal-logs *)",
    "Bash(cinipal-metrics *)",
    "Bash(cinipal-knowledge *)",
)

QUERY_HELPER_BINARIES: tuple[str, ...] = (
    "cinipal-logs",
    "cinipal-metrics",
    "cinipal-knowledge",
)

KB_READ_ALLOW_RULE = "Read(//kb/**)"


@dataclass(frozen=True)
class RoleConfig:
    """Configuration for one investigation team role (REQ-ENG-058)."""

    name: str
    prompt_file: str
    allowed_tools: tuple[str, ...]
    file_tools: tuple[str, ...]
    disallowed_tools: tuple[str, ...]
    can_query: bool
    description: str
    test_prompt_file: str | None = None

    def allows_query_helper(self, helper_name: str | None = None) -> bool:
        """Return True if this role's tool list permits calling query helpers."""
        if not self.can_query:
            return False
        if helper_name is None:
            return any(rule in self.allowed_tools for rule in QUERY_HELPER_ALLOW_RULES)
        return any(helper_name in rule for rule in self.allowed_tools)


ROLES: dict[str, RoleConfig] = {
    "investigator": RoleConfig(
        name="investigator",
        prompt_file="agent/prompt-investigate.md",
        test_prompt_file="agent/prompt-test.md",
        allowed_tools=(*QUERY_HELPER_ALLOW_RULES, KB_READ_ALLOW_RULE),
        file_tools=("Bash", "Read"),
        disallowed_tools=(),
        can_query=True,
        description="Generates and tests candidate hypotheses against metrics, logs, and the knowledge base.",
    ),
    "verifier": RoleConfig(
        name="verifier",
        prompt_file="agent/prompt-verifier.md",
        allowed_tools=(*QUERY_HELPER_ALLOW_RULES, KB_READ_ALLOW_RULE),
        file_tools=("Bash", "Read"),
        disallowed_tools=(),
        can_query=True,
        description="Independently checks candidate hypotheses and discards unproven conclusions.",
    ),
    "communicator": RoleConfig(
        name="communicator",
        prompt_file="agent/prompt-communicator.md",
        allowed_tools=(),
        file_tools=(),
        disallowed_tools=(
            "Bash(*)",
            "Read(*)",
            "Grep(*)",
            "Glob(*)",
            *QUERY_HELPER_ALLOW_RULES,
        ),
        can_query=False,
        description="Posts stakeholder status lines while investigation runs; has no query tools.",
    ),
}

ROLE_NAMES: tuple[str, ...] = tuple(ROLES.keys())


def get_role(name: str) -> RoleConfig:
    """Return the RoleConfig for `name`, raising KeyError for unknown roles."""
    if not isinstance(name, str) or name not in ROLES:
        raise KeyError(f"unknown investigation role: {name!r}")
    return ROLES[name]


def normalize_data_scope(
    requested: Iterable[str] | None = None,
    *,
    available_sources: Iterable[str] = AVAILABLE_DATA_SOURCES,
) -> list[str]:
    """Return the ordered list of data sources in scope for a hypothesis test.

    Defaults to all canonical sources so unconnected ones are explicitly tracked as `unavailable`.
    """
    if requested is None:
        return list(ALL_DATA_SOURCES)
    out: list[str] = []
    seen: set[str] = set()
    for raw in requested:
        key = _SOURCE_ALIASES.get(str(raw).strip().lower())
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    for src in ALL_DATA_SOURCES:
        if src not in seen:
            seen.add(src)
            out.append(src)
    # Keep available_sources referenced so callers passing custom connectors stay explicit.
    _ = tuple(available_sources)
    return out


def normalize_data_sources(
    reported: dict | None = None,
    *,
    available_sources: Iterable[str] = AVAILABLE_DATA_SOURCES,
) -> dict[str, str]:
    """Normalize per-source status map for a hypothesis test result.

    Any data source without a configured connector (currently `traces`, `deploys`, `code`)
    is always reported as `"unavailable"` and never as `"no data"`.
    """
    avail = {
        _SOURCE_ALIASES.get(str(s).strip().lower(), str(s).strip().lower())
        for s in available_sources
    }
    raw_map: dict[str, str] = {}
    if isinstance(reported, dict):
        for k, v in reported.items():
            canon = _SOURCE_ALIASES.get(str(k).strip().lower())
            if canon:
                raw_map[canon] = str(v).strip().lower() if v is not None else ""

    normalized: dict[str, str] = {}
    for src in ALL_DATA_SOURCES:
        if src not in avail:
            # Never report an unconnected source as "no data".
            normalized[src] = "unavailable"
            continue
        val = raw_map.get(src, "")
        if val in ("checked", "queried", "ok", "available"):
            normalized[src] = "checked"
        elif val in ("skipped", "error", "unavailable"):
            normalized[src] = val
        else:
            normalized[src] = "checked"
    return normalized


class Communicator:
    """Communicator role runtime: posts stakeholder status lines using `messages.status_message`.

    This role never runs queries or touches telemetry helpers.
    """

    role: RoleConfig = ROLES["communicator"]

    def __init__(self, update_fn: Callable[[str, str, tuple[str, list]], None] | None = None) -> None:
        self._update_fn = update_fn
        self.posted_lines: list[str] = []

    def format_parallel_start(self, total: int, max_parallel: int) -> str:
        noun = "hypothesis" if total == 1 else "hypotheses"
        return f"Testing {total} open {noun} in parallel (up to {max_parallel} at a time)..."

    def format_parallel_progress(self, completed: int, total: int, *, component: str = "", status: str = "") -> str:
        base = f"Tested {completed}/{total} hypotheses"
        if component and status:
            return f"{base} (latest: `{component}` -> {status})..."
        return f"{base}..."

    def format_parallel_done(self, total: int, failed: int = 0) -> str:
        if failed:
            return f"Finished testing {total} hypotheses ({failed} failed; kept open)."
        return f"Finished testing {total} hypotheses."

    def post_status(self, channel: str, status_ts: str | None, text: str) -> tuple[str, list]:
        msg = M.status_message(text)
        self.posted_lines.append(text)
        if self._update_fn is not None and status_ts:
            try:
                self._update_fn(channel, status_ts, msg)
            except Exception:
                pass
        return msg
