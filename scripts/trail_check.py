"""Compare one live investigation's helper call IDs with its stored trail.

After a live investigation, pass its ID and the connector log on stdin:
  docker compose logs --no-color connector | python scripts/trail_check.py INVESTIGATION_ID

Uses the control API and an existing signed-in session (CINIPAL_SESSION_COOKIE).
"""

import argparse
import json
import os
import re
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("investigation_id", type=UUID)
    parser.add_argument("--base-url", default="http://localhost:3100")
    parser.add_argument("--turn", default="investigate")
    args = parser.parse_args()
    cookie = os.environ.get("CINIPAL_SESSION_COOKIE")
    if not cookie:
        parser.error("CINIPAL_SESSION_COOKIE must contain the signed-in session Cookie header")
    pattern = re.compile(rf"\bhelper trail {args.investigation_id} {re.escape(args.turn)} ([0-9a-f-]{{36}})\s*$")
    expected = {match.group(1) for line in sys.stdin if (match := pattern.search(line))}
    path = f"{args.base_url.rstrip('/')}/api/v1/investigations/{args.investigation_id}/evidence"
    params = {"turn": args.turn}
    actual = []
    while True:
        req = Request(f"{path}?{urlencode(params)}", headers={"Cookie": cookie})
        with urlopen(req, timeout=20) as response:
            page = json.load(response)
        actual.extend(row["call_id"] for row in page["tool_calls"])
        if not page["nextCursor"]:
            break
        params["cursor"] = page["nextCursor"]
    if not expected or len(actual) != len(expected) or set(actual) != expected:
        print(f"FAIL: {len(expected)} recorded helper calls, {len(actual)} trail rows; call IDs do not match")
        return 1
    print(f"PASS: {len(actual)} trail rows match the agent helper calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
