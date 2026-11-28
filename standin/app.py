"""Stand-in incident tool (spec 4.2).

It gets the Grafana webhook, opens one Slack channel per alert, posts the
alert, and marks the incident resolved when Grafana says so.
"""

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, Request
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

PREFIX = os.environ.get("INCIDENT_CHANNEL_PREFIX", "inc-")
STATE_PATH = os.environ.get("STANDIN_STATE_PATH", "/data/incidents.json")
LOCK = threading.Lock()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def domain_guard(client: WebClient) -> dict:
    """Hard rule 2: stop unless the token belongs to the test workspace."""
    domain = os.environ.get("SLACK_TEAM_DOMAIN", "").strip().removesuffix(".slack.com")
    if not domain:
        sys.exit("STOP: SLACK_TEAM_DOMAIN is empty.")
    auth = client.auth_test()
    url = auth.get("url", "")
    if f"//{domain}.slack.com" not in url:
        sys.exit(f"STOP: the token belongs to {url}, not to {domain}.slack.com.")
    return auth


client = WebClient(token=os.environ.get("STANDIN_SLACK_BOT_TOKEN", ""))
AUTH: dict = {}
api = FastAPI()


def load() -> list:
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(items: list) -> None:
    os.makedirs(os.path.dirname(STATE_PATH) or ".", exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f, indent=1)
    os.replace(tmp, STATE_PATH)


def human_user_id() -> str | None:
    uid = os.environ.get("SLACK_HUMAN_USER_ID", "").strip()
    if uid:
        return uid
    for page in client.users_list(limit=200):
        for u in page.get("members", []):
            if u.get("is_owner") and not u.get("is_bot") and not u.get("deleted"):
                return u["id"]
    return None


HUB_NAME = "incidents"  # the general channel: one entry per incident. Not an `inc-` name.
HUB: dict = {}


def hub_channel() -> str:
    """Find or create #incidents, join it, invite the person once. Return its id."""
    if HUB.get("id"):
        return HUB["id"]
    cid = None
    for page in client.conversations_list(types="public_channel", exclude_archived=True, limit=200):
        cid = next((c["id"] for c in page.get("channels", []) if c["name"] == HUB_NAME), None)
        if cid:
            break
    if cid is None:
        cid = client.conversations_create(name=HUB_NAME)["channel"]["id"]
    client.conversations_join(channel=cid)
    person = human_user_id()
    if person:
        try:
            client.conversations_invite(channel=cid, users=person)
        except SlackApiError as e:
            if e.response.get("error") != "already_in_channel":
                raise
    HUB["id"] = cid
    return cid


def alert_text(alert: dict) -> str:
    """Only what Grafana sends: rule name, labels, value, time.
    The connector reads this `text` as the alert context."""
    labels = alert.get("labels", {})
    name = labels.get("alertname", "unknown")
    label_txt = ", ".join(f"{k}={v}" for k, v in sorted(labels.items()) if k != "alertname")
    values = alert.get("values") or {}
    value_txt = ", ".join(f"{k}={v}" for k, v in values.items()) or alert.get("valueString", "n/a")
    return (
        f":rotating_light: *Alert firing: {name}*\n"
        f"Labels: {label_txt}\n"
        f"Value: {value_txt}\n"
        f"Started at: {alert.get('startsAt', 'n/a')}"
    )


GRAFANA_PUBLIC_URL = os.environ.get("GRAFANA_PUBLIC_URL", "http://localhost:3000")
COUNTER_PATH = os.path.join(os.path.dirname(STATE_PATH) or ".", "counter.json")


def _short_value(alert: dict) -> str:
    values = alert.get("values") or {}
    v = values.get("A", next(iter(values.values()), None)) if values else None
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return "n/a"


def _hhmmss(ts: str) -> str:
    m = re.search(r"T(\d\d:\d\d:\d\d)", ts or "")
    return m.group(1) if m else "n/a"


def incident_blocks(inc: dict) -> list:
    """The incident entry: summary, fields, buttons (docs/slack-message-design.md).
    At the start it holds only what Grafana sends; the causes are not known yet."""
    resolved = bool(inc.get("resolved_at"))
    labels = inc.get("labels", {})
    service = labels.get("service", "unknown")
    summary = (
        f"*Problem*: Alert `{inc['alert']}` fired on `{service}` "
        f"(value {inc.get('value', 'n/a')} at {inc.get('started', 'n/a')} UTC).\n"
        f"*Impact*: No confirmed user impact yet.\n"
        f"*Causes*: Not known yet.\n"
        f"*Steps to resolve*: "
        + ("The alert is back to normal in Grafana." if resolved else "Investigation started.")
    )
    lead = f"<@{inc['lead']}>" if inc.get("lead") else "Ana"
    fields = "\n".join([
        f":control_knobs: *Type*: Incident Tool",
        f":fire: *Severity*: {labels.get('severity', 'unknown').capitalize()}",
        f":atom_symbol: *Root Cause System*: not known yet",
        f":pager: *Status*: {'Resolved' if resolved else 'Investigating'}",
        f":firefighter: *Incident Lead*: {lead}",
        f":handshake: *Triggered by*: <{GRAFANA_PUBLIC_URL}/alerting/list|Grafana Alerts>",
        f":slack: *Channel*: <#{inc['channel_id']}>",
        f":label: *Team*: `Orders Platform`",
    ])
    emoji = ":white_check_mark:" if resolved else ":fire:"
    return [
        {"type": "header", "block_id": "incident_title",
         "text": {"type": "plain_text", "text": f"{emoji} {inc['alert']}", "emoji": True}},
        {"type": "section", "block_id": "incident_alert", "text": {"type": "mrkdwn", "text": summary}},
        {"type": "divider"},
        {"type": "section", "block_id": "incident_fields", "text": {"type": "mrkdwn", "text": fields}},
        {"type": "divider"},
        {"type": "actions", "block_id": "incident_buttons", "elements": [
            {"type": "button", "action_id": "incident_homepage", "url": f"{GRAFANA_PUBLIC_URL}/alerting/list",
             "text": {"type": "plain_text", "text": ":globe_with_meridians: Incident homepage", "emoji": True}},
            {"type": "button", "action_id": "incident_subscribe",
             "text": {"type": "plain_text", "text": ":mailbox_with_mail: Subscribe", "emoji": True}},
        ]},
    ]


def next_number() -> int:
    """A counter that never goes back. Archived channel names stay taken."""
    try:
        with open(COUNTER_PATH) as f:
            n = int(json.load(f)["last"])
    except (FileNotFoundError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        n = 100
    return n + 1


def save_number(n: int) -> None:
    tmp = COUNTER_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"last": n}, f)
    os.replace(tmp, COUNTER_PATH)


def open_incident(alert: dict, items: list) -> None:
    name = alert.get("labels", {}).get("alertname", "alert")
    short = re.sub(r"[^a-z0-9]+", "", name.lower())[:40] or "alert"
    os.makedirs(os.path.dirname(STATE_PATH) or ".", exist_ok=True)
    n = next_number()
    channel = None
    for _ in range(10):
        try:
            channel = client.conversations_create(name=f"{PREFIX}{n:04d}-{short}")["channel"]
            break
        except SlackApiError as e:
            if e.response.get("error") != "name_taken":
                raise
            n += 1
    save_number(n)
    if channel is None:
        raise RuntimeError("could not find a free channel name")
    cid = channel["id"]
    lead = None
    if os.environ.get("STANDIN_INVITE_HUMAN", "0") == "1":
        lead = human_user_id()
        if lead:
            client.conversations_invite(channel=cid, users=lead)
    inc = {
        "alert": name,
        "fingerprint": alert.get("fingerprint", ""),
        "labels": alert.get("labels", {}),
        "channel_id": cid,
        "channel_name": channel["name"],
        "opened_at": now_iso(),
        "resolved_at": None,
        "value": _short_value(alert),
        "started": _hhmmss(alert.get("startsAt", "")),
        "lead": lead,
    }
    resp = client.chat_postMessage(channel=cid, text=alert_text(alert), blocks=incident_blocks(inc))
    inc["alert_ts"] = resp["ts"]
    client.conversations_setTopic(channel=cid, topic="Status: investigating")
    items.append(inc)
    try:
        hub = hub_channel()
        inc["hub_ts"] = client.chat_postMessage(channel=hub, text=f":fire: {name}: <#{cid}>",
                                                blocks=incident_blocks(inc))["ts"]
    except Exception as e:  # noqa: BLE001 - the general channel must never break the incident flow
        print(f"standin: could not post in #{HUB_NAME}: {type(e).__name__}", flush=True)


def resolve_incident(inc: dict) -> None:
    text = f":white_check_mark: Alert resolved: {inc['alert']}"
    client.chat_postMessage(
        channel=inc["channel_id"],
        text="Alert resolved",
        blocks=[{"type": "section", "block_id": "incident_resolved", "text": {"type": "mrkdwn", "text": text}}],
    )
    client.conversations_setTopic(channel=inc["channel_id"], topic="Status: resolved")
    inc["resolved_at"] = now_iso()
    if inc.get("alert_ts"):
        try:
            client.chat_update(channel=inc["channel_id"], ts=inc["alert_ts"],
                               text=f":white_check_mark: Resolved: {inc['alert']}", blocks=incident_blocks(inc))
        except SlackApiError as e:
            print(f"standin: could not update the incident message: {e.response.get('error')}", flush=True)
    if inc.get("hub_ts"):
        try:
            hub = hub_channel()
            client.chat_update(channel=hub, ts=inc["hub_ts"], text=f":white_check_mark: Resolved: {inc['alert']}",
                               blocks=incident_blocks(inc))
            secs = int((datetime.fromisoformat(inc["resolved_at"]) - datetime.fromisoformat(inc["opened_at"])).total_seconds())
            client.chat_postMessage(channel=hub, thread_ts=inc["hub_ts"], text=f"Resolved after {secs} s")
        except Exception as e:  # noqa: BLE001
            print(f"standin: could not update #{HUB_NAME}: {type(e).__name__}", flush=True)


@api.post("/alert")
async def alert(request: Request):
    body = await request.json()
    with LOCK:
        items = load()
        for a in body.get("alerts", []):
            fp = a.get("fingerprint", "")
            open_inc = next((i for i in items if i["fingerprint"] == fp and not i["resolved_at"]), None)
            if a.get("status") == "firing" and open_inc is None:
                open_incident(a, items)
            elif a.get("status") == "resolved" and open_inc is not None:
                resolve_incident(open_inc)
        save(items)
    return {"ok": True}


@api.get("/incidents")
def incidents():
    return [
        {k: i[k] for k in ("alert", "channel_id", "channel_name", "opened_at", "resolved_at")}
        for i in load()
    ]


@api.post("/archive-old")
def archive_old():
    archived = []
    for page in client.conversations_list(types="public_channel", exclude_archived=True, limit=200):
        for ch in page.get("channels", []):
            if ch["name"].startswith(PREFIX) and ch.get("creator") == AUTH.get("user_id"):
                try:
                    client.conversations_archive(channel=ch["id"])
                    archived.append(ch["name"])
                except SlackApiError as e:
                    if e.response.get("error") != "already_archived":
                        raise
    return {"archived": archived}


@api.get("/healthz")
def healthz():
    return {"ok": True, "bot_user_id": AUTH.get("user_id")}


if __name__ == "__main__":
    AUTH.update(domain_guard(client).data)
    print(f"standin: Slack guard passed for {AUTH.get('url')}", flush=True)
    try:
        print(f"standin: #{HUB_NAME} is {hub_channel()}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"standin: #{HUB_NAME} not ready, will retry at the first incident: {type(e).__name__}", flush=True)
    uvicorn.run(api, host="0.0.0.0", port=8090)
