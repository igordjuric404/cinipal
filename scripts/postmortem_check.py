#!/usr/bin/env python3
"""Unlocked live check for M10-10: one postmortem draft of a finished demo incident.

Needs `make up`, a finished incident and a model. Run with:
  docker compose run --rm --no-deps -v "$PWD/scripts:/checks:ro" connector \
    python /checks/postmortem_check.py <channel id> [template skill]
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.getcwd())

from app import agent, postmortem  # noqa: E402
from app.store import DEFAULT_ORG_ID, PostgresStore  # noqa: E402


def main() -> int:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url or len(sys.argv) < 2:
        print("usage: postmortem_check.py <channel id> [template skill]; needs DATABASE_URL", file=sys.stderr)
        return 2
    cid = sys.argv[1]

    def run_turn(input_obj: dict, investigation_id: str | None) -> dict:
        return agent.run_turn(cid, postmortem.TURN, input_obj, lambda _: None, f"cinipal-agent-{cid}-postmortem-check",
                              org_id=DEFAULT_ORG_ID, investigation_id=investigation_id)

    out = postmortem.generate(PostgresStore(url), DEFAULT_ORG_ID, cid, run_turn=run_turn,
                              template_skill=sys.argv[2] if len(sys.argv) > 2 else None)
    if not out["ok"]:
        print(f"postmortem_check: FAIL: {out['error']}", file=sys.stderr)
        return 1
    print(out["markdown"])
    print(f"postmortem_check: proposal {out['proposal']['id']} ({out['proposal']['state']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
