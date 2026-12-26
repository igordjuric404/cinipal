#!/usr/bin/env python3
"""Unlocked live check for M05-03 alert filters, wildcard channels, and `/rca`.

Run with the demo stack up and test hooks enabled:

  AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 docker compose up -d --wait
  AGENT_MODE=replay E2E_TEST_HOOKS=1 STANDIN_INVITE_HUMAN=0 \
    docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/filter_check.py [--keep-going]

The script configures one throwaway `filter-check` ingestion connection directly in the
demo database, checks ordered filter decisions through the public webhook, creates two
Slack channels to prove `?` wildcard matching (positive and negative), then starts one
manual-only investigation with `@Cinipal /rca <fingerprint>` and injects a duplicate
mention. It uses replay mode in the example so the proof is structural rather than a
model-quality eval. Output goes to `e2e/runs/<UTC>-filter-check/`.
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
from lib.inject import app_mention_event, post_hook  # noqa: E402
from lib.slack import message_text  # noqa: E402

ORG_ID = "00000000-0000-4000-8000-000000000001"
CONNECTION_NAME = "filter-check"
CONTROL_URL = (env("CONTROL_URL") or "http://web:3100").rstrip("/")
POSTGRES_USER = env("POSTGRES_USER", "cinipal") or "cinipal"
POSTGRES_DB = env("POSTGRES_DB", "cinipal") or "cinipal"

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
OUT = RUNS_DIR / f"{STAMP}-filter-check"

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
    ("F0", "Setup: services healthy, filter-check connection and ordered filters present"),
    ("F1", "Ingestion: first matching filter decides; manual and unmatched alerts stay investigable"),
    ("F2", "Wildcard: ops-?-manual matches one character and starts; ops-ab-manual only records channel_seen"),
    ("F3", "On demand: /rca in a watched channel replies in-thread and runs one investigate job"),
    ("F4", "Duplicate: a second /rca for the same alert starts no second job"),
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


def configure_filters() -> tuple[str, str]:
    token = "fc_" + secrets.token_urlsafe(24)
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
    rows = [
        (10, {"labels": {"service": "filter-check-manual"}}, False, "ops-?-manual"),
        (20, {"labels": {"service": "orders-sync"}}, True, "inc-*"),
    ]
    for position, match, auto, pattern in rows:
        psql(
            "INSERT INTO alert_filters "
            "(org_id, connection_id, position, match, auto_investigate, slack_channel_pattern) "
            f"VALUES ({sql_literal(ORG_ID)}, {sql_literal(conn_id)}, {int(position)}, {json_literal(match)}, "
            f"{'true' if auto else 'false'}, {sql_literal(pattern)})"
        )
    return conn_id, token


def post_alert(conn_id: str, token: str, fingerprint: str, service: str) -> dict:
    payload = {
        "id": fingerprint,
        "fingerprint": fingerprint,
        "time": datetime.now(timezone.utc).isoformat(),
        "action": "fire",
        "labels": {"alertname": "FilterCheckAlert", "service": service, "severity": "critical"},
        "annotations": {"summary": "filter-check synthetic alert"},
    }
    resp = httpx.post(
        f"{CONTROL_URL}/hooks/alerts/{conn_id}",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=20,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"alert webhook HTTP {resp.status_code}: {resp.text[:300]}")
    rows = resp.json().get("alerts") or []
    if len(rows) != 1:
        raise RuntimeError(f"alert webhook returned {len(rows)} rows, want 1")
    return rows[0]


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


def wait_channel_seen(cid: str, timeout: float = 30) -> dict | None:
    return H.wait_for(
        lambda: H.last_event(H.connector_events(cid), "channel_seen"),
        timeout,
        2,
    )


def mention(ctx, cid: str, reference: str) -> tuple[str, int]:
    text = f"<@{ctx.bot_user_id}> /rca {reference}"
    ts = ctx.poster.post(cid, text)
    payload = app_mention_event(cid, ts, text, ctx.human_id, ctx.team_id, ctx.api_app_id)
    status = post_hook(payload)
    return ts, status


def wait_bot_reply(ctx, cid: str, thread_ts: str, pred, timeout: float) -> dict | None:
    def look():
        for msg in replies(ctx, cid, thread_ts):
            if msg.get("ts") != thread_ts and ctx.from_bot(msg) and pred(msg):
                return msg
        return None
    return H.wait_for(look, timeout, 3)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep-going", action="store_true")
    args = parser.parse_args()
    checks = Checks("filter-check", PLANNED, keep_going=args.keep_going)
    OUT.mkdir(parents=True, exist_ok=True)
    created_channels: list[str] = []
    client = None
    try:
        ctx = prepare(require_hooks=True)
        client = slack_client()
        health = httpx.get(f"{CONTROL_URL}/healthz", timeout=10)
        if health.status_code != 200:
            raise EnvNotReady(f"control web health HTTP {health.status_code} at {CONTROL_URL}")
        conn_id, token = configure_filters()
        checks.ok("F0", PLANNED[0][1], note=f"connection {conn_id}")

        unique = uuid.uuid4().hex[:8]
        fp_auto = f"fc-auto-{unique}"
        fp_manual = f"fc-manual-{unique}"
        fp_none = f"fc-none-{unique}"
        auto_row = post_alert(conn_id, token, fp_auto, "orders-sync")
        manual_row = post_alert(conn_id, token, fp_manual, "filter-check-manual")
        none_row = post_alert(conn_id, token, fp_none, "filter-check-unmatched")
        evidence = {"auto": auto_row, "manual": manual_row, "unmatched": none_row}
        checks.files["ingestion"] = evidence
        good = (
            auto_row.get("investigation_id") and auto_row.get("auto_investigate") is True
            and manual_row.get("investigation_id") is None and manual_row.get("investigable") is True
            and manual_row.get("auto_investigate") is False and manual_row.get("filter_matched") is True
            and none_row.get("investigation_id") is None and none_row.get("investigable") is True
            and none_row.get("filter_matched") is False
        )
        checks.check(
            "F1", PLANNED[1][1], bool(good),
            note=(
                f"auto={bool(auto_row.get('investigation_id'))}, "
                f"manual investigable={manual_row.get('investigable')}, "
                f"unmatched investigable={none_row.get('investigable')}"
            ),
        )

        yes = create_channel(ctx, client, "ops-a-manual")
        no = create_channel(ctx, client, "ops-ab-manual")
        created_channels.extend([yes.get("id"), no.get("id")])
        yes_seen = wait_channel_seen(yes["id"])
        no_seen = wait_channel_seen(no["id"])
        time.sleep(4)
        yes_events = H.connector_events(yes["id"])
        no_events = H.connector_events(no["id"])
        start_types = {"bot_joined", "investigate_input", "agent_started"}
        yes_started = bool(yes_events and any(e.get("type") in start_types for e in yes_events))
        no_started = bool(no_events and any(e.get("type") in start_types for e in no_events))
        good = (
            yes_seen and (yes_seen.get("data") or {}).get("matched_pattern") == "ops-?-manual"
            and yes_started
            and no_seen and not (no_seen.get("data") or {}).get("matched_pattern")
            and not no_started
        )
        checks.check(
            "F2", PLANNED[2][1], bool(good),
            note=(
                f"ops-a pattern={(yes_seen or {}).get('data', {}).get('matched_pattern')!r} "
                f"started={yes_started}; ops-ab started={no_started}"
            ),
        )

        mention_ts, hook_status = mention(ctx, yes["id"], fp_manual)
        if hook_status >= 300:
            checks.stop("F3", PLANNED[3][1], note=f"test hook HTTP {hook_status}")
        looking = wait_bot_reply(
            ctx,
            yes["id"],
            mention_ts,
            lambda m: "Looking" in message_text(m),
            30,
        )
        root_cause = wait_bot_reply(
            ctx,
            yes["id"],
            mention_ts,
            lambda m: any(str(b.get("block_id") or "") == "cinipal_root_cause" for b in m.get("blocks") or []),
            360,
        )
        checks.files["rca_thread"] = replies(ctx, yes["id"], mention_ts)
        checks.check(
            "F3", PLANNED[3][1], bool(looking and root_cause),
            note=f"looking={bool(looking)} root_cause_in_thread={bool(root_cause)}",
            seconds=time.time() - float(mention_ts), limit=360,
        )

        duplicate_ts, duplicate_status = mention(ctx, yes["id"], fp_manual)
        duplicate_reply = wait_bot_reply(
            ctx,
            yes["id"],
            duplicate_ts,
            lambda m: "already" in message_text(m).lower() or "investigation" in message_text(m).lower(),
            30,
        )
        events = H.connector_events(yes["id"])
        rca_started = [
            e for e in events
            if e.get("type") == "rca_received" and (e.get("data") or {}).get("fingerprint") == fp_manual
        ]
        checks.files["duplicate_thread"] = replies(ctx, yes["id"], duplicate_ts)
        checks.check(
            "F4", PLANNED[4][1], bool(duplicate_status < 300 and duplicate_reply and len(rca_started) == 1),
            note=f"rca_received={len(rca_started)} duplicate_reply={bool(duplicate_reply)}",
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
