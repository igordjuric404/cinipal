"""Live check for M10-12 (not a locked test): two incidents of one kind share one issue.

Run in the e2e image, with the stack up, the real agent and the test hook on:
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 docker compose up -d --wait
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 \
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/issue_link_check.py

The first incident either links to an already open matching issue or gets an issue_create
proposal, which this check approves through the same Slack-button hook a person uses. The demo
is reset, the same kind is started again with fresh synthetic parameters, and the second
investigation must link to the same issue id.
"""

import os
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, redact, write_json  # noqa: E402
from lib.incident import (  # noqa: E402
    EnvNotReady,
    history,
    inject_click,
    prepare,
    start_fault,
    wait_block,
    wait_new_channel,
    wait_resolved,
)
from lib.scenarios import KINDS, make_params  # noqa: E402
from lib.slack import buttons, find_by_block_id  # noqa: E402

KIND = "stale-price-import"
LIMIT_CHANNEL = 180
LIMIT_ROOT_CAUSE = 420
LIMIT_ISSUE_CARD = 45
LIMIT_LINK_EVENT = 90
LIMIT_CLEAR = 180
NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
CONNECTOR_IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-issue-link-check"


def log(msg: str) -> None:
    print(f"{datetime.now().strftime('%H:%M:%S')} {redact(msg)}", flush=True)


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def issue_row_count(issue_id: str) -> int:
    """Count rows for one issue id in Postgres through the connector image (read-only)."""
    code = (
        "import os, psycopg; "
        "con=psycopg.connect(os.environ['DATABASE_URL']); "
        "print(con.execute('select count(*) from issues where id=%s', (os.environ['ISSUE_ID'],)).fetchone()[0])"
    )
    proc = subprocess.run(
        [
            "docker", "run", "--rm", "--network", NETWORK,
            "-e", f"DATABASE_URL={database_url()}", "-e", f"ISSUE_ID={issue_id}",
            CONNECTOR_IMAGE, "python", "-c", code,
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"issue row query failed: {proc.stderr[-500:]}")
    return int(proc.stdout.strip().splitlines()[-1])


def wait_issue_link_event(cid: str, timeout: float = LIMIT_LINK_EVENT) -> dict | None:
    return H.wait_for(lambda: H.last_event(H.connector_events(cid), "issue_linked"), timeout, 2)


def wait_link_or_proposal(ctx, cid: str, root: dict, timeout: float) -> tuple[dict, dict | None]:
    """The root message after its issue update, or the proposal card when there is no match.

    The root-cause post and its issue update are two Slack writes. Reading once can land
    between them, so this check waits for either final shape instead of branching on the
    first snapshot it happens to see.
    """
    deadline = time.time() + timeout
    current = root
    while True:
        try:
            messages = history(ctx, cid)
            current = next((m for m in messages if m.get("ts") == root.get("ts")), current)
            if find_by_block_id([current], "cinipal_issue_actions"):
                return current, None
            cards = [
                m for m in find_by_block_id(messages, "cinipal_issue_create")
                if ctx.from_bot(m) and float(m.get("ts") or 0) > float(root["ts"])
            ]
            if cards:
                return current, cards[0]
        except Exception as e:  # noqa: BLE001 - retried until the deadline
            print(f"  wait_link_or_proposal: {type(e).__name__}: {e}"[:200], flush=True)
        if time.time() >= deadline:
            return current, None
        time.sleep(1)


def investigate_and_link(ctx, cid: str, channel_name: str) -> tuple[dict, str]:
    """Wait for the investigation. Approve issue_create when needed. Return (link event, path)."""
    root = wait_block(ctx, cid, "cinipal_root_cause", LIMIT_ROOT_CAUSE)
    if not root:
        raise RuntimeError(f"no root cause in {channel_name} after {LIMIT_ROOT_CAUSE} s")
    log(f"{channel_name}: root cause posted")

    root, card = wait_link_or_proposal(ctx, cid, root, LIMIT_ISSUE_CARD)
    if find_by_block_id([root], "cinipal_issue_actions"):
        ev = wait_issue_link_event(cid)
        if not ev:
            raise RuntimeError(f"{channel_name}: root cause shows an issue, but no issue_linked event")
        return ev, "matched-existing"

    if not card:
        raise RuntimeError(f"{channel_name}: no linked issue and no issue_create proposal")
    approve = next((b for b in buttons(card) if b.get("action_id") == "approve_issue"), None)
    if not approve or not approve.get("value"):
        raise RuntimeError(f"{channel_name}: the issue_create card has no approve_issue button")
    status = inject_click(ctx, cid, card, "approve_issue", approve["value"], channel_name=channel_name)
    if not isinstance(status, int) or status >= 300:
        raise RuntimeError(f"{channel_name}: approve_issue test hook gave {status!r}")
    ev = wait_issue_link_event(cid)
    if not ev:
        raise RuntimeError(f"{channel_name}: no issue_linked event after issue approval")
    return ev, "approved-proposal"


def start_one(ctx, params: dict) -> tuple[dict, dict, str]:
    started = time.time()
    response = start_fault(KIND, params)
    if response.get("_http_status", 500) >= 300:
        raise RuntimeError(f"starting {KIND} gave HTTP {response.get('_http_status')}: {response}")
    channel = wait_new_channel(ctx, started, LIMIT_CHANNEL)
    if not channel:
        raise RuntimeError(f"no incident channel after {LIMIT_CHANNEL} s")
    ev, path = investigate_and_link(ctx, channel["id"], channel["name"])
    return channel, ev, path


def wait_cleared(ctx, cid: str, alert: str) -> None:
    status = H.reset()
    if status >= 300:
        raise RuntimeError(f"POST /admin/reset gave HTTP {status}")
    board = H.AlertBoard()
    if not H.wait_for(lambda: board.read().get(alert) == "normal", LIMIT_CLEAR, 3):
        raise RuntimeError(f"{alert} did not return to normal after the reset")
    if not wait_resolved(ctx, cid, LIMIT_CLEAR):
        raise RuntimeError("the stand-in did not mark the first incident resolved")


def main() -> int:
    evidence = {"kind": KIND, "problems": []}
    try:
        ctx = prepare(require_hooks=True)
    except EnvNotReady as e:
        print(f"environment not ready: {e}", flush=True)
        return 2

    spec = KINDS[KIND]
    first = second = None
    try:
        first_params = make_params(KIND)
        log(f"starting first {KIND} fault with {first_params}")
        first_channel, first_link, first_path = start_one(ctx, first_params)
        first = {"channel": first_channel, "link": first_link, "path": first_path, "params": first_params}
        first_issue = ((first_link.get("data") or {}).get("issue_id") or "")
        if not first_issue:
            raise RuntimeError("the first issue_linked event has no issue_id")
        log(f"first investigation linked to issue {first_issue} by {first_path}")

        wait_cleared(ctx, first_channel["id"], spec.alert)
        log("first fault cleared; starting the same kind again")

        second_params = make_params(KIND)
        second_channel, second_link, second_path = start_one(ctx, second_params)
        second = {"channel": second_channel, "link": second_link, "path": second_path, "params": second_params}
        second_issue = ((second_link.get("data") or {}).get("issue_id") or "")
        if second_issue != first_issue:
            raise RuntimeError(f"second investigation linked to {second_issue}, want the first issue {first_issue}")

        rows = issue_row_count(first_issue)
        if rows != 1:
            raise RuntimeError(f"issues table has {rows} rows for {first_issue}, want 1")
        evidence.update({
            "first": first,
            "second": second,
            "issue_id": first_issue,
            "issue_rows_for_id": rows,
        })
        print(f"ISSUE LINK CHECK OK: {first_channel['name']} and {second_channel['name']} share issue {first_issue}")
        return 0
    except Exception as e:  # noqa: BLE001 - the evidence file gets the exact failure
        evidence["problems"].append(str(e))
        evidence["first"] = first
        evidence["second"] = second
        print(f"ISSUE LINK CHECK FAILED: {redact(e)}", flush=True)
        return 1
    finally:
        try:
            H.reset()
        except Exception as e:  # noqa: BLE001
            print(f"cleanup reset failed: {redact(e)}", flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        write_json(OUT / "issue-link-check.json", evidence)
        print(f"evidence: {OUT}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
