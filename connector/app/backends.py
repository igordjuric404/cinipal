"""Pluggable agent backend registry, Codex verification-only guard, and daily turn cap (M13-08)."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

CODEX_MODEL = "gpt-6-luna"
CODEX_DAILY_TURN_CAP = 30
DEFAULT_USAGE_FILE = Path("/data/backend-usage.json")

BACKENDS: dict[str, dict[str, Any]] = {
    "claude": {
        "verify_only": False,
        "daily_turn_cap": None,
        "fixed_model": None,
    },
    "codex": {
        "verify_only": True,
        "daily_turn_cap": CODEX_DAILY_TURN_CAP,
        "fixed_model": CODEX_MODEL,
    },
    "cursor": {
        "verify_only": False,
        "daily_turn_cap": None,
        "fixed_model": None,
    },
}


def normalize_backend(raw: str | None = None) -> str:
    """Return a validated backend slug ('claude', 'codex', or 'cursor')."""
    val = (raw if raw is not None else os.environ.get("AGENT_BACKEND", "claude")).strip().lower() or "claude"
    if val not in BACKENDS:
        raise ValueError(f"Unknown AGENT_BACKEND {val!r}; expected one of: {', '.join(sorted(BACKENDS))}")
    return val


def resolve_model(backend: str, requested_model: str | None = None) -> tuple[str, bool]:
    """Return (effective_model, ignored_override) for the given backend.

    Codex is hardcoded to `gpt-6-luna` regardless of AGENT_MODEL or host config.
    """
    b = normalize_backend(backend)
    fixed = BACKENDS[b].get("fixed_model")
    if fixed:
        req = (requested_model or "").strip()
        ignored = bool(req and req != fixed)
        return str(fixed), ignored
    return (requested_model or "").strip() or "sonnet", False


def assert_eval_allowed(backend: str | None = None) -> None:
    """Refuse evals/benchmarks on any verify_only backend (exit code 3, no override path)."""
    b = normalize_backend(backend)
    if BACKENDS[b].get("verify_only"):
        print("Codex is verification-only: no benchmarks", file=sys.stderr)
        raise SystemExit(3)


def build_codex_command(
    turn: str,
    *,
    schema_path: str | None = None,
    out_path: str = "/tmp/out.json",
    workdir: str = "/kb",
    requested_model: str | None = None,
) -> list[str]:
    """Build the read-only `codex exec` CLI command line, always pinned to `gpt-6-luna`."""
    model, _ = resolve_model("codex", requested_model)
    schema = schema_path or f"/opt/cinipal/schema-{turn}.json"
    return [
        "codex",
        "exec",
        "-m",
        model,
        "--json",
        "--ephemeral",
        "--skip-git-repo-check",
        "-s",
        "read-only",
        "-C",
        workdir,
        "--output-schema",
        schema,
        "-o",
        out_path,
    ]


def normalize_codex_stream(
    lines: list[str],
    *,
    turn: str,
    structured_output: dict[str, Any],
    session_id: str = "",
) -> dict[str, Any]:
    """Normalize Codex JSONL event stream + final structured JSON into a `cinipal_result` object."""
    input_tokens = 0
    output_tokens = 0
    cached_tokens = 0
    num_turns = 0
    sid = session_id

    for raw in lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        if not sid and isinstance(ev.get("thread_id"), str):
            sid = ev["thread_id"]
        if ev.get("type") == "turn.completed":
            num_turns += 1
            usage = ev.get("usage") or {}
            input_tokens += int(usage.get("input_tokens") or 0)
            output_tokens += int(usage.get("output_tokens") or 0)
            cached_tokens += int(usage.get("cached_input_tokens") or 0)

    return {
        "type": "cinipal_result",
        "ok": True,
        "turn": turn,
        "backend": "codex",
        "model": CODEX_MODEL,
        "session_id": sid,
        "auth": "subscription",
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cache_read_input_tokens": cached_tokens,
            "cache_creation_input_tokens": 0,
        },
        "num_turns": num_turns or 1,
        "result": structured_output,
    }


class DailyTurnCounter:
    """Per-UTC-day turn counter persisted to JSON (enforces Codex's 30-turn/day cap in code)."""

    def __init__(
        self,
        path: Path = DEFAULT_USAGE_FILE,
        *,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> None:
        self.path = Path(path)
        self._clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    def _today_key(self) -> str:
        return self._clock().astimezone(dt.timezone.utc).strftime("%Y-%m-%d")

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def count_today(self, backend: str) -> int:
        b = normalize_backend(backend)
        data = self._load()
        day = self._today_key()
        return int((data.get(b) or {}).get(day, 0))

    def check_and_increment(self, backend: str) -> tuple[bool, str]:
        """Check whether `backend` is within its daily cap; increment if allowed."""
        b = normalize_backend(backend)
        cap = BACKENDS[b].get("daily_turn_cap")
        if cap is None:
            return True, ""

        data = self._load()
        day = self._today_key()
        per_day = data.setdefault(b, {})
        current = int(per_day.get(day, 0))
        if current >= int(cap):
            return (
                False,
                f"Codex daily turn cap reached ({current}/{cap} turns on {day} UTC). "
                "Codex is verification-only; try again tomorrow or switch AGENT_BACKEND.",
            )
        per_day[day] = current + 1
        self._save(data)
        return True, ""
