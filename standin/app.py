"""Stand-in incident tool (spec 4.2).

It gets the Grafana webhook, opens one Slack channel per alert, posts the
alert, and marks the incident resolved when Grafana says so.
"""

import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request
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


CONNECTOR_URL = os.environ.get("CONNECTOR_URL", "http://connector:8070")
FILTER_ROUTE_BLOCK = "cinipal_alert_filter"


def forward_to_control_ingest(body: dict) -> dict | None:
    """Forward a Grafana alert payload to the control-plane alert webhook when configured.

    Best-effort so the demo Slack channel flow and locked e2e continue uninterrupted when
    the control plane or alert connection token is not configured.
    """
    control_url = os.environ.get("CINIPAL_CONTROL_URL", "").strip().rstrip("/")
    conn_id = os.environ.get("STANDIN_ALERT_CONNECTION_ID", "").strip()
    token = os.environ.get("STANDIN_ALERT_TOKEN", "").strip()
    if not (control_url and conn_id and token):
        return None
    url = f"{control_url}/hooks/alerts/{urllib.parse.quote(conn_id, safe='')}"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 - demo channel flow must not break
        print(f"standin: control alert ingest call failed: {type(e).__name__}", flush=True)
        return None


def alert_filter_route(alert: dict, ingest_result: dict | None) -> dict:
    """Find the control plane's routing decision, if ingestion was available."""
    if not isinstance(ingest_result, dict):
        return {}
    rows = ingest_result.get("alerts")
    if not isinstance(rows, list):
        return {}
    fingerprint = str(alert.get("fingerprint") or (alert.get("labels") or {}).get("alertname") or "").strip()
    row = next((r for r in rows if isinstance(r, dict) and str(r.get("fingerprint") or "") == fingerprint), None)
    if row is None and fingerprint:
        row = next((r for r in rows if isinstance(r, dict) and str(r.get("source_id") or "") == fingerprint), None)
    return row or {}


def should_open_incident(alert: dict, ingest_result: dict | None) -> bool:
    route = alert_filter_route(alert, ingest_result)
    return route.get("filter_level") != "off" and bool(route.get("auto_investigate", True))


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _first_sentence(text: str) -> str:
    text = " ".join((text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def _secs(start: str, end: str) -> int:
    return int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def incident_outcome(inc: dict) -> dict:
    """At resolve time only: read the connector's event log of this channel and
    build the texts for Causes, Root Cause System and Steps to resolve.
    On any failure return {}, so the old texts stay."""
    url = f"{CONNECTOR_URL}/events?channel={urllib.parse.quote(inc['channel_id'])}"
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            events = json.load(r)
        last = {ev.get("type"): ev for ev in events}
        out: dict = {}
        rc_ev = last.get("root_cause_posted")
        if rc_ev:
            rc = ((rc_ev.get("data") or {}).get("result") or {}).get("root_cause") or {}
            if rc.get("summary"):
                out["causes"] = _esc(_first_sentence(rc["summary"]))
            if rc.get("component"):
                out["system"] = f"`{_esc(rc['component'])}`"
            out["rc_secs"] = _secs(inc["opened_at"], rc_ev["ts"])
        appr = last.get("fix_approved")
        if appr:
            d = appr.get("data") or {}
            who = _esc(d.get("user_name") or "") or (f"<@{d['user_id']}>" if d.get("user_id") else "An engineer")
            action = ((last.get("fix_executed") or last.get("fix_proposed") or {}).get("data") or {}).get("action")
            action = f"`{_esc(action)}`" if action else "the fix"
            hhmm = datetime.fromisoformat(appr["ts"]).astimezone(timezone.utc).strftime("%H:%M")
            out["steps"] = (f"{who} approved {action} at {hhmm} UTC. "
                            f"The alert cleared after {_secs(appr['ts'], inc['resolved_at'])} s.")
        return out
    except Exception as e:  # noqa: BLE001 - the incident must still resolve
        print(f"standin: could not read the connector event log: {type(e).__name__}: {e}", flush=True)
        return {}


def incident_blocks(inc: dict, outcome: dict | None = None) -> list:
    """The incident entry: summary, fields, buttons (docs/slack-message-design.md).
    At the start it holds only what Grafana sends; the causes are not known yet.
    `outcome` (from incident_outcome) is given only at resolve time."""
    outcome = outcome or {}
    resolved = bool(inc.get("resolved_at"))
    labels = inc.get("labels", {})
    service = labels.get("service", "unknown")
    summary = (
        f"*Problem*: Alert `{inc['alert']}` fired on `{service}` "
        f"(value {inc.get('value', 'n/a')} at {inc.get('started', 'n/a')} UTC).\n"
        f"*Impact*: No confirmed user impact yet.\n"
        f"*Causes*: {outcome.get('causes', 'Not known yet.')}\n"
        f"*Steps to resolve*: "
        + (outcome.get("steps") or
           ("The alert is back to normal in Grafana." if resolved else "Investigation started."))
    )
    lead = f"<@{inc['lead']}>" if inc.get("lead") else "Ana"
    fields = "\n".join([
        f":control_knobs: *Type*: Incident Tool",
        f":fire: *Severity*: {labels.get('severity', 'unknown').capitalize()}",
        f":atom_symbol: *Root Cause System*: {outcome.get('system', 'not known yet')}",
        f":pager: *Status*: {'Resolved' if resolved else 'Investigating'}",
        f":firefighter: *Incident Lead*: {lead}",
        f":handshake: *Triggered by*: <{GRAFANA_PUBLIC_URL}/alerting/list|Grafana Alerts>",
        f":slack: *Channel*: <#{inc['channel_id']}>",
        f":label: *Team*: `Orders Platform`",
    ])
    emoji = ":white_check_mark:" if resolved else ":fire:"
    divider = {"type": "divider"}
    if inc.get("filter_id") and inc.get("filter_level"):
        divider["block_id"] = f"{FILTER_ROUTE_BLOCK}:{inc['filter_id']}:{inc['filter_level']}"
    return [
        {"type": "header", "block_id": "incident_title",
         "text": {"type": "plain_text", "text": f"{emoji} {inc['alert']}", "emoji": True}},
        {"type": "section", "block_id": "incident_alert", "text": {"type": "mrkdwn", "text": summary}},
        divider,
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


def open_incident(alert: dict, items: list, *, filter_id: str | None = None,
                  filter_level: str | None = None, alert_record_id: str | None = None,
                  investigation_id: str | None = None) -> None:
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
    if filter_id:
        inc.update(filter_id=filter_id, filter_level=filter_level, deep_path=filter_level == "handle_pages")
    blocks = incident_blocks(inc)
    if alert_record_id:
        blocks.append({"type": "context", "block_id": f"cinipal_alert_record:{alert_record_id}",
                       "elements": [{"type": "mrkdwn", "text": "Alert linked to Cinipal."}]})
        inc["investigation_id"] = investigation_id
    resp = client.chat_postMessage(channel=cid, text=alert_text(alert), blocks=blocks)
    inc["alert_ts"] = resp["ts"]
    inc["alert_message_ts"] = resp["ts"]
    client.conversations_setTopic(channel=cid, topic="Status: investigating")
    items.append(inc)
    try:
        hub = hub_channel()
        inc["hub_ts"] = client.chat_postMessage(channel=hub, text=f":fire: {name}: <#{cid}>",
                                                blocks=incident_blocks(inc))["ts"]
    except Exception as e:  # noqa: BLE001 - the general channel must never break the incident flow
        print(f"standin: could not post in #{HUB_NAME}: {type(e).__name__}", flush=True)


GONE = ("is_archived", "channel_not_found")  # the channel cannot take messages any more


def close_unposted(inc: dict) -> None:
    """The incident ends without a message: its channel is archived or gone."""
    inc["resolved_at"] = now_iso()
    inc["closed"] = "channel archived"


def resolve_incident(inc: dict) -> None:
    text = f":white_check_mark: Alert resolved: {inc['alert']}"
    try:
        client.chat_postMessage(
            channel=inc["channel_id"],
            text="Alert resolved",
            blocks=[{"type": "section", "block_id": "incident_resolved", "text": {"type": "mrkdwn", "text": text}}],
        )
    except SlackApiError as e:
        # An archived channel must not keep the incident open: then the next alert with
        # the same fingerprint would never open a new channel.
        if e.response.get("error") not in GONE:
            raise
        close_unposted(inc)
        return
    client.conversations_setTopic(channel=inc["channel_id"], topic="Status: resolved")
    inc["resolved_at"] = now_iso()
    outcome = incident_outcome(inc)
    if inc.get("alert_ts"):
        try:
            client.chat_update(channel=inc["channel_id"], ts=inc["alert_ts"],
                               text=f":white_check_mark: Resolved: {inc['alert']}", blocks=incident_blocks(inc, outcome))
        except SlackApiError as e:
            print(f"standin: could not update the incident message: {e.response.get('error')}", flush=True)
    if inc.get("hub_ts"):
        try:
            hub = hub_channel()
            client.chat_update(channel=hub, ts=inc["hub_ts"], text=f":white_check_mark: Resolved: {inc['alert']}",
                               blocks=incident_blocks(inc, outcome))
            reply = f"Resolved in {_secs(inc['opened_at'], inc['resolved_at'])} s from alert to recovery."
            if "rc_secs" in outcome:
                reply += f" Root cause found in {outcome['rc_secs']} s."
            client.chat_postMessage(channel=hub, thread_ts=inc["hub_ts"], text=reply)
        except Exception as e:  # noqa: BLE001
            print(f"standin: could not update #{HUB_NAME}: {type(e).__name__}", flush=True)


@api.post("/alert")
async def alert(request: Request):
    body = await request.json()
    ingest_result = forward_to_control_ingest(body)
    with LOCK:
        items = load()
        for a in body.get("alerts", []):
            fp = a.get("fingerprint", "")
            open_inc = next((i for i in items if i["fingerprint"] == fp and not i["resolved_at"]), None)
            if a.get("status") == "firing" and should_open_incident(a, ingest_result):
                route = alert_filter_route(a, ingest_result)
                duplicate_of = route.get("duplicate_of")
                if duplicate_of:
                    prior = next((i for i in items if i.get("investigation_id") == duplicate_of), None)
                    if prior and prior.get("alert_ts"):
                        channel = prior["channel_id"]
                        stamp = prior["alert_ts"]
                        link = f"https://app.slack.com/archives/{channel}/p{stamp.replace('.', '')}"
                    else:
                        home = os.environ.get("CINIPAL_PUBLIC_URL", "http://localhost:3100").rstrip("/")
                        link = f"{home}/investigations/{duplicate_of}"
                    if open_inc and open_inc.get("alert_ts"):
                        channel, parent = open_inc["channel_id"], open_inc["alert_ts"]
                    else:
                        channel = hub_channel()
                        parent = client.chat_postMessage(channel=channel, text=alert_text(a))["ts"]
                    client.chat_postMessage(
                        channel=channel, thread_ts=parent, text=f"Already investigated. <{link}|See the earlier answer>.",
                    )
                    continue
                if open_inc is not None or route.get("duplicate"):
                    continue
                open_incident(
                    a, items, filter_id=route.get("filter_id"), filter_level=route.get("filter_level"),
                    alert_record_id=route.get("id"), investigation_id=route.get("investigation_id"),
                )
            elif a.get("status") == "resolved" and open_inc is not None:
                resolve_incident(open_inc)
                open_inc["alert_stopped"] = True
        save(items)
    return {"ok": True}


@api.get("/incidents")
def incidents():
    return [
        {**{k: i[k] for k in ("alert", "channel_id", "channel_name", "opened_at", "resolved_at")},
         "alert_stopped": i.get("alert_stopped", False)}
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
    # Every inc- channel of this bot is archived now, so its open incident is over.
    # Without this, a late "resolved" fails on the archived channel and the incident
    # stays open, and the next alert with the same fingerprint opens no channel.
    closed = []
    with LOCK:
        items = load()
        for inc in items:
            if inc.get("resolved_at"):
                continue
            try:
                gone = bool(client.conversations_info(channel=inc["channel_id"])["channel"].get("is_archived"))
            except SlackApiError as e:
                gone = e.response.get("error") in GONE
            if gone:
                close_unposted(inc)
                closed.append(inc["channel_name"])
        save(items)
    return {"archived": archived, "closed": closed}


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
