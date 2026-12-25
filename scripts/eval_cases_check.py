#!/usr/bin/env python3
"""Print and validate the eval case table in `evals/cases/` (M13-02, unlocked)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.lib.cases import load_cases  # noqa: E402


def main() -> int:
    cases = load_cases()
    print(f"Loaded {len(cases)} valid eval case(s):")
    for c in cases:
        rc = c["reference"]["root_cause"]
        fix_act = c["fix"]["action"] if c["fix"] else "none"
        print(
            f"  {c['id']:<24} status={c['status']:<8} source={c['source']:<19} "
            f"alert={c['alert']['rule_name']:<22} component={rc['component']:<16} fix={fix_act}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
