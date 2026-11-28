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


def slug(name: str) -> str:
    """StalePrices -> stale-prices."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", name).lower()
    return re.sub(r"[^a-z0-9-]+", "-", s).strip("-")[:40] or "alert"


def human_user_id() -> str | None:
    uid = os.environ.get("SLACK_HUMAN_USER_ID", "").strip()
    if uid:
        return uid
    for page in client.users_list(limit=200):
        for u in page.get("members", []):
            if u.get("is_owner") and not u.get("is_bot") and not u.get("deleted"):
                return u["id"]
    return None


def alert_text(alert: dict) -> str:
    """Only what Grafana sends: rule name, labels, value, time."""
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


def open_incident(alert: dict, items: list) -> None:
    name = alert.get("labels", {}).get("alertname", "alert")
    stamp = datetime.now(timezone.utc).strftime("%m%d-%H%M%S")
    base = f"{PREFIX}{stamp}-{slug(name)}"
    channel = None
    for n in range(1, 6):
        try:
            channel = client.conversations_create(name=base if n == 1 else f"{base}-{n}")["channel"]
            break
        except SlackApiError as e:
            if e.response.get("error") != "name_taken":
                raise
    if channel is None:
        raise RuntimeError("could not find a free channel name")
    cid = channel["id"]
    if os.environ.get("STANDIN_INVITE_HUMAN", "0") == "1":
        uid = human_user_id()
        if uid:
            client.conversations_invite(channel=cid, users=uid)
    text = alert_text(alert)
    client.chat_postMessage(
        channel=cid,
        text=text,
        blocks=[{"type": "section", "block_id": "incident_alert", "text": {"type": "mrkdwn", "text": text}}],
    )
    client.conversations_setTopic(channel=cid, topic="Status: investigating")
    items.append({
        "alert": name,
        "fingerprint": alert.get("fingerprint", ""),
        "labels": alert.get("labels", {}),
        "channel_id": cid,
        "channel_name": channel["name"],
        "opened_at": now_iso(),
        "resolved_at": None,
    })


def resolve_incident(inc: dict) -> None:
    text = f":white_check_mark: Alert resolved: {inc['alert']}"
    client.chat_postMessage(
        channel=inc["channel_id"],
        text="Alert resolved",
        blocks=[{"type": "section", "block_id": "incident_resolved", "text": {"type": "mrkdwn", "text": text}}],
    )
    client.conversations_setTopic(channel=inc["channel_id"], topic="Status: resolved")
    inc["resolved_at"] = now_iso()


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
    uvicorn.run(api, host="0.0.0.0", port=8090)
