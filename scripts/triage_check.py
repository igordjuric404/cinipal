#!/usr/bin/env python3
"""Unlocked live check for M05-04 triage verdicts, escalation, and reuse.

Run with the demo stack up and test hooks enabled:

  AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 docker compose up -d --wait
  AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 \
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/triage_check.py [--keep-going]

The script configures one throwaway `triage-check` ingestion filter, creates two watched
Slack channels and posts synthetic alert messages as the separate stand-in app. It waits for
one threaded verdict, injects one Continue Investigation click, waits for the full report in
the same thread, then posts the same alert again and proves that the second verdict reuses
the first finding without a second `agent_started` event. Replay mode makes this a structural
check, not a model-quality eval. Evidence goes to `e2e/runs/<UTC>-triage-check/`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import sys
import time
import uuid
from datetime import datetime, timezone

import httpx
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

sys.path.insert(0, "/app/e2e")

from lib import scen_helpers as H  # noqa: E402
from lib.config import RUNS_DIR, env, redact, write_json  # noqa: E402
from lib.incident import Checks, EnvNotReady, StopRun, channel_by_name, prepare, replies  # noqa: E402
from lib.inject import block_action, post_hook  # noqa: E402
from lib.slack import buttons, message_text  # noqa: E402

ORG_ID = "00000000-0000-4000-8000-000000000001"
CONNECTION_NAME = "triage-check"
CONTROL_URL = (env("CONTROL_URL") or "http://web:3100").rstrip("/")
POSTGRES_USER = env("POSTGRES_USER", "cinipal") or "cinipal"
POSTGRES_DB = env("POSTGRES_DB", "cinipal") or "cinipal"

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-triage-check"

GENERIC_TEMPLATE = {
    "id": "id",
    "time": "time",
    "action": "action",
    "fingerprint": ["fingerprint", "id"],
    "action_map": {"fire": "fire", "firing": "fire", "warn": "warn", "warning": "warn",
                   "resolve": "resolve", "resolved": "resolve"},
    "labels": "labels",
    "annotations": "annotations",
}

PLANNED = [
    ("T0", "Setup: services healthy, triage-check connection and watched channel filter present"),
    ("T1", "Triage: the first alert gets exactly one threaded verdict with a Continue Investigation button"),
    ("T2", "Escalation: one click starts one investigate job and posts the full report in the same thread"),
    ("T3", "Reuse: a repeat alert names the earlier finding, reuses its fix, and starts no investigate job"),
]


def log(msg: str) -> None:
    print(f"{datetime.now().strftime('%H:%M:%S')} {redact(msg)}", flush=True)


def token_hash(token: str, salt: str) -> str:
    digest = hashlib.sha256(f"{salt}:{token}".encode()).hexdigest()
    return f"sha256${salt}${digest}"


def psql(sql: str) -> str:
    ids = H.compose_container_ids("postgres")
    if not ids:
        raise RuntimeError("postgres container not found")
    res = H.docker(
        "exec", ids[0], "psql", "-U", POSTGRES_USER, "-d", POSTGRES_DB,
        "-qAt", "-v", "ON_ERROR_STOP=1", "-c", sql,
    )
    if res.returncode != 0:
        raise RuntimeError(f"psql failed: {(res.stderr or res.stdout)[:500]}")
    return res.stdout.strip()


def sql_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def json_literal(value) -> str:
    return sql_literal(json.dumps(value, separators=(",", ":"))) + "::jsonb"


def configure_filter() -> tuple[str, str, str]:
    """One generic connection and one Investigate filter for `triage-check-*` channels."""
    token = "tc_" + secrets.token_urlsafe(24)
    salt = secrets.token_hex(16)
    hashed = token_hash(token, salt)
    conn_sql = f"""
INSERT INTO alert_connections (org_id, name, kind, template, token_hash, token_prefix, source, auto_investigate)
VALUES ({sql_literal(ORG_ID)}, {sql_literal(CONNECTION_NAME)}, 'generic', {json_literal(GENERIC_TEMPLATE)},
        {sql_literal(hashed)}, {sql_literal(token[:8])}, 'custom', true)
ON CONFLICT (org_id, name) DO UPDATE SET
    template = EXCLUDED.template,
    token_hash = EXCLUDED.token_hash,
    token_prefix = EXCLUDED.token_prefix,
    disabled_at = NULL,
    auto_investigate = true
RETURNING id
"""
    conn_id = psql(conn_sql).splitlines()[-1].strip()
    psql(f"DELETE FROM alert_filters WHERE org_id = {sql_literal(ORG_ID)} AND connection_id = {sql_literal(conn_id)}")
    filter_sql = (
        "INSERT INTO alert_filters "
        "(org_id, connection_id, position, match, auto_investigate, slack_channel_pattern, level, name) "
        f"VALUES ({sql_literal(ORG_ID)}, {sql_literal(conn_id)}, -1000, "
        f"{json_literal({'labels': {'service': 'orders-sync'}})}, true, "
        f"{sql_literal('triage-check-*')}, 'investigate', 'Triage check') RETURNING id"
    )
    filter_id = psql(filter_sql).splitlines()[-1].strip()
    return conn_id, token, filter_id


def slack_client() -> WebClient:
    return WebClient(token=env("STANDIN_SLACK_BOT_TOKEN"), timeout=20)


def archive_existing(ctx, client: WebClient, name: str) -> None:
    cid = channel_by_name(ctx, name)
    if cid:
        client.conversations_archive(channel=cid)
        time.sleep(1)


def create_channel(ctx, client: WebClient, name: str) -> dict:
    archive_existing(ctx, client, name)
    resp = client.conversations_create(name=name)
    channel = resp.get("channel") or {}
    log(f"created #{name}: {channel.get('id')}")
    return channel


def archive_quiet(client: WebClient, cid: str | None) -> None:
    if not cid:
        return
    try:
        client.conversations_archive(channel=cid)
    except SlackApiError as e:
        log(f"cleanup: could not archive {cid}: {e.response.get('error')}")


def alert_text(unique: str) -> str:
    return (
        ":rotating_light: *Alert firing: StalePrices*\n"
        "Labels: service=orders-sync, severity=critical\n"
        f"Fingerprint: triage-check-{unique}\n"
        "Value: stale price ratio is above the threshold\n"
        "Started at: 2026-11-29T14:01:40Z"
    )


def post_alert(ctx, cid: str, filter_id: str, unique: str) -> str:
    text = alert_text(unique)
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": text}},
        {"type": "divider", "block_id": f"cinipal_alert_filter:{filter_id}:investigate"},
    ]
    resp = ctx.poster.client.chat_postMessage(channel=cid, text=text, blocks=blocks)
    return resp["ts"]


def wait_bot_reply(ctx, cid: str, thread_ts: str, pred, timeout: float) -> dict | None:
    def look():
        for msg in replies(ctx, cid, thread_ts):
            if msg.get("ts") != thread_ts and ctx.from_bot(msg) and pred(msg):
                return msg
        return None
    return H.wait_for(look, timeout, 3)


def has_block(msg: dict, block_id: str) -> bool:
    return any(str(b.get("block_id") or "") == block_id for b in msg.get("blocks") or [])


def triage_messages(ctx, cid: str, thread_ts: str) -> list[dict]:
    return [
        msg for msg in replies(ctx, cid, thread_ts)
        if msg.get("ts") != thread_ts and ctx.from_bot(msg) and has_block(msg, "cinipal_triage")
    ]


def event_types(cid: str) -> list[str]:
    return [str(e.get("type") or "") for e in H.connector_events(cid)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-going", action="store_true")
    args = parser.parse_args()
    checks = Checks("triage-check", PLANNED, keep_going=args.keep_going)
    OUT.mkdir(parents=True, exist_ok=True)
    created_channels: list[str] = []
    client = None
    try:
        ctx = prepare(require_hooks=True)
        client = slack_client()
        health = httpx.get(f"{CONTROL_URL}/healthz", timeout=10)
        if health.status_code != 200:
            raise EnvNotReady(f"control web health HTTP {health.status_code} at {CONTROL_URL}")
        conn_id, _token, filter_id = configure_filter()
        checks.ok("T0", PLANNED[0][1], note=f"connection {conn_id}, filter {filter_id}")

        unique = uuid.uuid4().hex[:8]
        first_name = f"triage-check-a-{unique}"
        second_name = f"triage-check-b-{unique}"
        first = create_channel(ctx, client, first_name)
        first_cid = first.get("id")
        created_channels.append(first_cid)
        first_alert_ts = post_alert(ctx, first_cid, filter_id, unique)

        first_verdict = wait_bot_reply(
            ctx,
            first_cid,
            first_alert_ts,
            lambda m: has_block(m, "cinipal_triage"),
            120,
        )
        first_thread = replies(ctx, first_cid, first_alert_ts)
        first_verdicts = triage_messages(ctx, first_cid, first_alert_ts)
        continue_buttons = [
            b for b in buttons(first_verdict or {})
            if b.get("action_id") == "escalate_investigation" and b.get("value")
        ]
        first_events_before_click = event_types(first_cid)
        checks.files["first_thread_after_triage"] = first_thread
        checks.check(
            "T1",
            PLANNED[1][1],
            bool(first_verdict and len(first_verdicts) == 1 and continue_buttons)
            and "Verdict:" in message_text(first_verdict or {})
            and "Same root cause as" not in message_text(first_verdict or {})
            and "agent_started" not in first_events_before_click,
            note=(
                f"verdict={bool(first_verdict)} count={len(first_verdicts)} "
                f"button={bool(continue_buttons)} reuse_line={'Same root cause as' in message_text(first_verdict or {})} "
                f"agent_started={first_events_before_click.count('agent_started')}"
            ),
        )
        if not (first_verdict and continue_buttons):
            checks.stop("T2", PLANNED[2][1], note="no Continue Investigation button to click")

        inv_id = continue_buttons[0]["value"]
        click = block_action(
            first_verdict,
            first_cid,
            "escalate_investigation",
            inv_id,
            ctx.human_id,
            ctx.human_name,
            ctx.team_id,
            first_name,
        )
        status = post_hook(click)
        if status >= 300:
            checks.stop("T2", PLANNED[2][1], note=f"test hook HTTP {status}")
        root_cause = wait_bot_reply(
            ctx,
            first_cid,
            first_alert_ts,
            lambda m: has_block(m, "cinipal_root_cause"),
            360,
        )
        first_events = event_types(first_cid)
        root_posts = [
            msg for msg in replies(ctx, first_cid, first_alert_ts)
            if ctx.from_bot(msg) and has_block(msg, "cinipal_root_cause")
        ]
        checks.files["first_thread_after_escalation"] = replies(ctx, first_cid, first_alert_ts)
        checks.check(
            "T2",
            PLANNED[2][1],
            bool(root_cause and len(root_posts) == 1 and first_events.count("agent_started") == 1),
            note=(
                f"root_cause={bool(root_cause)} count={len(root_posts)} "
                f"agent_started={first_events.count('agent_started')}"
            ),
            seconds=time.time() - float(first_alert_ts),
            limit=360,
        )

        second = create_channel(ctx, client, second_name)
        second_cid = second.get("id")
        created_channels.append(second_cid)
        second_alert_ts = post_alert(ctx, second_cid, filter_id, unique)
        second_verdict = wait_bot_reply(
            ctx,
            second_cid,
            second_alert_ts,
            lambda m: has_block(m, "cinipal_triage"),
            120,
        )
        second_thread = replies(ctx, second_cid, second_alert_ts)
        second_verdicts = triage_messages(ctx, second_cid, second_alert_ts)
        second_text = message_text(second_verdict or {})
        second_events = event_types(second_cid)
        reused = (
            "Same root cause as" in second_text
            and "rebuild_price_cache" in second_text
            and "agent_started" not in second_events
        )
        checks.files["second_thread"] = second_thread
        checks.files["second_events"] = H.connector_events(second_cid)
        checks.check(
            "T3",
            PLANNED[3][1],
            bool(second_verdict and len(second_verdicts) == 1 and reused),
            note=(
                f"verdict={bool(second_verdict)} count={len(second_verdicts)} "
                f"reuse_line={'Same root cause as' in second_text} "
                f"agent_started={second_events.count('agent_started')}"
            ),
        )
    except EnvNotReady as e:
        checks.env_error = str(e)
    except StopRun:
        pass
    except Exception as e:  # noqa: BLE001 - evidence keeps the live failure
        checks.env_error = f"{type(e).__name__}: {e}"
    finally:
        if client is not None:
            for cid in created_channels:
                archive_quiet(client, cid)
        for name, data in checks.files.items():
            write_json(OUT / f"{name}.json", data)
        code = checks.finish()
        log(f"report: {OUT}")
        return code


if __name__ == "__main__":
    raise SystemExit(main())
