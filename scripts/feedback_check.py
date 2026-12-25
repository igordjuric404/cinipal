"""Live check for M10-13 (not a locked test): thumbs buttons write feedback rows.

Run in the e2e image, with the stack up, the real agent and the test hook on:
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 docker compose up -d --wait
  AGENT_MODE=real E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 \
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/feedback_check.py

The check starts one synthetic incident, clicks thumbs up, opens the thumbs-down modal,
submits a required description through the same test-hook shape Slack sends, and reads the
feedback rows in Postgres. It never edits locked e2e files.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, redact, write_json  # noqa: E402
from lib.incident import EnvNotReady, inject_click, prepare, start_fault, wait_block, wait_new_channel  # noqa: E402
from lib.inject import post_hook, view_submission  # noqa: E402
from lib.scenarios import make_params  # noqa: E402
from lib.slack import buttons  # noqa: E402

KIND = "stale-price-import"
LIMIT_CHANNEL = 180
LIMIT_ROOT_CAUSE = 420
LIMIT_FEEDBACK = 30
NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
CONNECTOR_IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")
DESCRIPTION = "Live check: the evidence did not explain the queue clearly enough."

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-feedback-check"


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


def feedback_rows(investigation_id: str) -> list[dict]:
    """Read feedback rows in Postgres through the connector image (metadata only)."""
    code = r'''
import json, os, psycopg
con = psycopg.connect(os.environ["DATABASE_URL"])
rows = con.execute(
    """
    SELECT direction, source, user_id, investigation_id::text,
           session_id IS NOT NULL AS has_session,
           description IS NOT NULL AND length(description) > 0 AS has_description,
           superseded_by IS NOT NULL AS superseded
    FROM feedback
    WHERE investigation_id = %s
    ORDER BY created_at, id
    """,
    (os.environ["INVESTIGATION_ID"],),
).fetchall()
print(json.dumps([
    {
        "direction": r[0], "source": r[1], "user_id": r[2], "investigation_id": r[3],
        "has_session": r[4], "has_description": r[5], "superseded": r[6],
    }
    for r in rows
]))
'''
    proc = subprocess.run(
        [
            "docker", "run", "--rm", "--network", NETWORK,
            "-e", f"DATABASE_URL={database_url()}", "-e", f"INVESTIGATION_ID={investigation_id}",
            CONNECTOR_IMAGE, "python", "-c", code,
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"feedback row query failed: {proc.stderr[-500:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def wait_feedback_event(cid: str, direction: str, timeout: float = LIMIT_FEEDBACK) -> dict | None:
    def find():
        for ev in reversed(H.connector_events(cid)):
            if ev.get("type") == "feedback_recorded" and (ev.get("data") or {}).get("direction") == direction:
                return ev
        return None
    return H.wait_for(find, timeout, 1)


def wait_modal_event(cid: str, timeout: float = LIMIT_FEEDBACK) -> dict | None:
    return H.wait_for(lambda: H.last_event(H.connector_events(cid), "feedback_modal_opened"), timeout, 1)


def main() -> int:
    evidence = {"kind": KIND, "problems": []}
    try:
        ctx = prepare(require_hooks=True)
    except EnvNotReady as e:
        print(f"environment not ready: {e}", flush=True)
        return 2

    channel = None
    try:
        params = make_params(KIND)
        log(f"starting {KIND} with {params}")
        started = time.time()
        response = start_fault(KIND, params)
        if response.get("_http_status", 500) >= 300:
            raise RuntimeError(f"starting {KIND} gave HTTP {response.get('_http_status')}: {response}")
        channel = wait_new_channel(ctx, started, LIMIT_CHANNEL)
        if not channel:
            raise RuntimeError(f"no incident channel after {LIMIT_CHANNEL} s")
        root = wait_block(ctx, channel["id"], "cinipal_root_cause", LIMIT_ROOT_CAUSE)
        if not root:
            raise RuntimeError(f"no root cause in {channel['name']} after {LIMIT_ROOT_CAUSE} s")
        log(f"{channel['name']}: root cause posted")

        root_buttons = {b.get("action_id"): b for b in buttons(root)}
        if "feedback_up" not in root_buttons or "feedback_down" not in root_buttons:
            raise RuntimeError("the root-cause message does not carry both feedback buttons")
        up_value = root_buttons["feedback_up"].get("value") or ""
        payload = json.loads(up_value)
        investigation_id = payload.get("investigation_id") or ""
        if not investigation_id:
            raise RuntimeError("the feedback button value has no investigation_id")

        status = inject_click(ctx, channel["id"], root, "feedback_up", up_value, channel_name=channel["name"])
        if not isinstance(status, int) or status >= 300:
            raise RuntimeError(f"feedback_up test hook gave {status!r}")
        up_event = wait_feedback_event(channel["id"], "up")
        if not up_event:
            raise RuntimeError("no feedback_recorded event for thumbs up")
        log("thumbs up recorded")

        down_value = root_buttons["feedback_down"].get("value") or ""
        status = inject_click(ctx, channel["id"], root, "feedback_down", down_value, channel_name=channel["name"])
        if not isinstance(status, int) or status >= 300:
            raise RuntimeError(f"feedback_down test hook gave {status!r}")
        modal_event = wait_modal_event(channel["id"])
        if not modal_event:
            raise RuntimeError("no feedback_modal_opened event after thumbs down")
        view = ((modal_event.get("data") or {}).get("view") or {})
        metadata = view.get("private_metadata") or ""
        if not metadata:
            raise RuntimeError("the thumbs-down modal event has no private metadata")

        values = {"feedback_description": {"feedback_description_input": {
            "type": "plain_text_input", "value": DESCRIPTION,
        }}}
        submission = view_submission(
            "feedback_modal", metadata, values, ctx.human_id, ctx.human_name, ctx.team_id
        )
        status = post_hook(submission)
        if not isinstance(status, int) or status >= 300:
            raise RuntimeError(f"feedback modal test hook gave {status!r}")
        down_event = wait_feedback_event(channel["id"], "down")
        if not down_event:
            raise RuntimeError("no feedback_recorded event for the thumbs-down modal")
        log("thumbs down with a description recorded")

        rows = feedback_rows(investigation_id)
        evidence.update({
            "channel": channel,
            "investigation_id": investigation_id,
            "up_event": up_event,
            "down_event": down_event,
            "rows": rows,
        })
        if len(rows) != 2:
            raise RuntimeError(f"feedback table has {len(rows)} rows for the investigation, want 2")
        if [row["direction"] for row in rows] != ["up", "down"]:
            raise RuntimeError(f"unexpected feedback directions: {rows}")
        if not rows[0]["superseded"] or rows[1]["superseded"]:
            raise RuntimeError(f"the changed vote did not supersede the first row correctly: {rows}")
        if any(row["investigation_id"] != investigation_id or row["source"] != "slack_button" for row in rows):
            raise RuntimeError(f"feedback rows have the wrong investigation or source: {rows}")
        if rows[1]["has_description"] is not True:
            raise RuntimeError(f"the thumbs-down row has no stored description: {rows}")
        print(f"FEEDBACK CHECK OK: up/down recorded for investigation {investigation_id}")
        return 0
    except Exception as e:  # noqa: BLE001 - the evidence file gets the exact failure
        evidence["problems"].append(str(e))
        evidence["channel"] = channel
        print(f"FEEDBACK CHECK FAILED: {redact(e)}", flush=True)
        return 1
    finally:
        try:
            H.reset()
        except Exception as e:  # noqa: BLE001
            print(f"cleanup reset failed: {redact(e)}", flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        write_json(OUT / "evidence.json", evidence)
        print(f"evidence: {OUT}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
