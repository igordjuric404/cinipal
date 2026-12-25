"""Live check for M10-12: two demo incidents of the same kind link to one issue. Not a locked test.

Run in the e2e image, with the stack up and the test hook on (needs Slack and the model):
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 docker compose up -d --wait
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 \
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/issue_link_check.py [--kind <kind>]

The first incident links to an open issue from an earlier run, or its proposal is approved
through the test hook. The second incident must then link to that same issue by itself.
Exit codes: 0 pass, 1 fail, 2 environment not ready.
"""

import argparse
import sys
import time

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.incident import EnvNotReady, inject_click, message_by_ts, prepare, reset, start_fault, wait_block  # noqa: E402
from lib.incident import wait_new_channel, wait_resolved  # noqa: E402
from lib.scenarios import KINDS  # noqa: E402

LIMIT_CHANNEL = 150
LIMIT_ISSUE = 420
LIMIT_CLICK = 30
LIMIT_RESOLVED = 180


def event_data(cid: str, *types: str) -> dict | None:
    for type_ in types:
        event = H.last_event(H.connector_events(cid), type_)
        if event:
            return {**event["data"], "type": type_}
    return None


def run_incident(ctx, kind: str) -> tuple[str, dict]:
    t0 = time.time()
    fault = start_fault(kind)
    assert fault["_http_status"] < 300, f"the fault did not start: {fault}"
    channel = wait_new_channel(ctx, t0, LIMIT_CHANNEL)
    assert channel, "no incident channel"
    print(f"incident {channel['name']}", flush=True)
    found = H.wait_for(lambda: event_data(channel["id"], "issue_linked", "issue_proposed"), LIMIT_ISSUE, 3)
    assert found, "no issue link and no issue proposal"
    return channel["id"], found


def end_incident(ctx, cid: str) -> None:
    reset()
    assert wait_resolved(ctx, cid, LIMIT_RESOLVED), "the incident did not resolve after the reset"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=sorted(KINDS), default=next(iter(KINDS)))
    kind = parser.parse_args().kind
    try:
        ctx = prepare()
    except EnvNotReady as e:
        print(f"environment not ready: {e}")
        return 2
    try:
        first, found = run_incident(ctx, kind)
        if found["type"] == "issue_proposed":
            message = wait_block(ctx, first, "cinipal_issue_proposal", LIMIT_CLICK)
            assert message, "the proposal has no message"
            inject_click(ctx, first, message, "issue_approve", found["issue_proposal_id"])
            found = H.wait_for(
                lambda: event_data(first, "issue_created", "issue_proposal_linked"), LIMIT_CLICK, 1
            )
            assert found, "the approved proposal created no issue"
        issue_id = found["issue_id"]
        end_incident(ctx, first)

        second, linked = run_incident(ctx, kind)
        assert linked["type"] == "issue_linked", "the second incident proposed a new issue"
        assert linked["issue_id"] == issue_id, f"linked to {linked['issue_id']}, want {issue_id}"
        assert linked["match_reason"], "the link has no match_reason"
        root_cause_ts = (event_data(second, "root_cause_posted") or {}).get("message_ts")

        def issue_line() -> str:
            return H.blocks_text(message_by_ts(ctx, second, root_cause_ts) or {}, "cinipal_issue", exact=True)

        assert H.wait_for(issue_line, LIMIT_CLICK, 2), "the root cause message does not show the issue"
        print(f"OK both incidents link to issue {issue_id}: {linked['match_reason']}")
        end_incident(ctx, second)
        return 0
    except AssertionError as e:
        print(f"FAIL {e}")
        return 1
    finally:
        reset()


if __name__ == "__main__":
    sys.exit(main())
