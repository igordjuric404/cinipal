#!/usr/bin/env python3
"""Make / CLI guard refusing multi-scenario evals and `make gate` on verification-only backends (M13-08)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "connector"))

from app.backends import assert_eval_allowed  # noqa: E402


def check_target(target: str, *, backend: str | None = None, phase: str | None = None) -> int:
    """Exit 3 if `target` is forbidden on a verify_only backend; otherwise return 0."""
    t = target.strip().lower()
    p = (phase or os.environ.get("PHASE", "all")).strip().lower()
    if t == "gate" or (t == "e2e-scenarios" and p in ("agent", "all")):
        assert_eval_allowed(backend)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = args[0] if args else "gate"
    phase = args[1] if len(args) > 1 else os.environ.get("PHASE", "all")
    return check_target(target, backend=os.environ.get("AGENT_BACKEND", "claude"), phase=phase)


if __name__ == "__main__":
    raise SystemExit(main())
