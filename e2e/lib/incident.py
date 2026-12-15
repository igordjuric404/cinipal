"""Shared steps of the night tests: a clean start, faults, waiting for channels and blocks,
injected clicks, and a small check runner.

`prepare()` does what step 0 of happy_path.py does. Slack is read with the
stand-in's token (a different app), never with the Cinipal token.
"""
import html
import re
import time

import httpx

from .config import env, load_dotenv, service_urls
from .grafana import RULES_PATH, AlertWatch
from .inject import block_action, post_hook
from .report import FAIL, PASS, SKIPPED, Report
from .services import Events, get_json, healthy, post, to_epoch
from .slack import GuardError, SlackReader, find_by_block_id, guard, message_text, owner_user_id
from .slackpost import SlackPoster


class EnvNotReady(Exception):
    pass


class Ctx:
    """What a night test needs after the clean start."""

    def __init__(self):
        self.urls: dict = service_urls()
        self.prefix: str = env("INCIDENT_CHANNEL_PREFIX", "inc-")
        self.reader: SlackReader | None = None
        self.poster: SlackPoster | None = None
        self.cinipal: dict = {}   # auth.test of SLACK_BOT_TOKEN (the bot under test)
        self.standin: dict = {}   # auth.test of STANDIN_SLACK_BOT_TOKEN (the test's own app)
        self.bot_user_id: str = ""
        self.bot_id: str = ""
        self.standin_user_id: str = ""
        self.standin_name: str = ""
        self.team_id: str = ""
        self.human_id: str = ""
        self.human_name: str = ""
        self.api_app_id: str = ""
        self.events: Events | None = None
        self.incidents_before: set = set()

    def from_bot(self, msg: dict) -> bool:
        return msg.get("user") == self.bot_user_id or bool(self.bot_id and msg.get("bot_id") == self.bot_id)


# ---------- the clean start ----------

def firing_alerts(grafana_url: str | None = None) -> list[str]:
    url = (grafana_url or service_urls()["grafana"]) + RULES_PATH
    resp = httpx.get(url, timeout=10)
    resp.raise_for_status()
    names = []
    for group in resp.json().get("data", {}).get("groups", []):
        for rule in group.get("rules", []):
            if (rule.get("state") or "").lower() == "firing":
                names.append(rule.get("name"))
    return names


def prepare(require_hooks: bool = True) -> Ctx:
    load_dotenv()
    ctx = Ctx()
    if not ctx.urls["loki"] or not ctx.urls["prom"]:
        raise EnvNotReady("LOKI_URL and PROM_URL must be set")
    for key in ("SLACK_TEAM_DOMAIN", "SLACK_BOT_TOKEN", "STANDIN_SLACK_BOT_TOKEN"):
        if not env(key):
            raise EnvNotReady(f"{key} is empty")
    if require_hooks and env("E2E_TEST_HOOKS") != "1":
        raise EnvNotReady("this test needs E2E_TEST_HOOKS=1 (the injected events and clicks)")
    for name, path in (("orders_sync", "/healthz"), ("standin", "/healthz"), ("grafana", "/api/health")):
        good, why = healthy(ctx.urls[name] + path)
        if not good:
            raise EnvNotReady(f"{name} not healthy at {ctx.urls[name]}{path}: {why}")
    try:
        health = get_json(ctx.urls["connector"] + "/healthz")
    except Exception as e:  # noqa: BLE001
        raise EnvNotReady(f"connector not healthy: {type(e).__name__}") from None
    if health.get("socket_mode") != "connected":
        raise EnvNotReady(f"connector socket_mode is {health.get('socket_mode')!r}, want 'connected'")

    # Hard rule: auth.test and the domain guard before any other Slack call.
    try:
        ctx.cinipal = guard(env("SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
        ctx.standin = guard(env("STANDIN_SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
        ctx.poster = SlackPoster(env("STANDIN_SLACK_BOT_TOKEN"))
    except GuardError as e:
        raise EnvNotReady(f"Slack guard: {e}") from None
    if health.get("bot_user_id") and health["bot_user_id"] != ctx.cinipal["user_id"]:
        raise EnvNotReady("connector bot_user_id differs from the SLACK_BOT_TOKEN bot user")
    ctx.bot_user_id, ctx.bot_id = ctx.cinipal["user_id"], ctx.cinipal.get("bot_id") or ""
    ctx.standin_user_id = ctx.standin["user_id"]
    ctx.team_id = ctx.standin["team_id"]
    ctx.reader = SlackReader(env("STANDIN_SLACK_BOT_TOKEN"))
    ctx.events = Events(ctx.urls["connector"])
    ctx.human_id = env("SLACK_HUMAN_USER_ID") or owner_user_id(ctx.reader) or ""
    if not ctx.human_id:
        raise EnvNotReady("no SLACK_HUMAN_USER_ID and no workspace owner found")
    human = ctx.reader.user_info(ctx.human_id)
    if human.get("is_bot"):
        raise EnvNotReady("the human user is a bot")
    ctx.human_name = human.get("name") or "ana"
    ctx.standin_name = (ctx.reader.user_info(ctx.standin_user_id) or {}).get("name") or "standin"
    print(f"  Slack guard ok: {ctx.standin['url']}", flush=True)

    resp = post(ctx.urls["orders_sync"] + "/admin/reset")
    if resp.status_code >= 300:
        raise EnvNotReady(f"POST /admin/reset gave HTTP {resp.status_code}")
    resp = post(ctx.urls["standin"] + "/archive-old", timeout=60)
    if resp.status_code >= 300:
        raise EnvNotReady(f"POST /archive-old gave HTTP {resp.status_code}")
    deadline, firing = time.time() + 120, ["?"]
    while time.time() < deadline:
        try:
            firing = firing_alerts(ctx.urls["grafana"])
        except Exception as e:  # noqa: BLE001
            firing = [f"(rules read failed: {type(e).__name__})"]
        if not firing:
            break
        time.sleep(3)
    if firing:
        raise EnvNotReady(f"alerts still firing 120 s after the reset: {firing}")
    ctx.incidents_before = {i.get("channel_id") for i in get_json(ctx.urls["standin"] + "/incidents")}
    print("  clean start done: services healthy, reset done, no alert firing", flush=True)
    return ctx


def reset() -> int:
    return post(service_urls()["orders_sync"] + "/admin/reset").status_code


def start_fault(path: str, params: dict | None = None) -> dict:
    """POST orders-sync /admin/fault/<path> with the JSON parameters. Returns the JSON plus `_http_status`."""
    url = service_urls()["orders_sync"] + "/admin/fault/" + path.lstrip("/")
    resp = post(url, json=params) if params is not None else post(url)
    try:
        body = resp.json()
    except ValueError:
        body = {"_text": resp.text[:300]}
    if not isinstance(body, dict):
        body = {"_body": body}
    body["_http_status"] = resp.status_code
    return body


def audit() -> list:
    return get_json(service_urls()["orders_sync"] + "/admin/audit")


def alert_state(name: str) -> str:
    return AlertWatch(service_urls()["grafana"], name).state() or "unknown"


# ---------- Slack reads (stand-in token) ----------

def wait_new_channel(ctx: Ctx, since: float, timeout: float = 90) -> dict:
    """A new inc- channel in the stand-in list, opened after `since`. Returns {id, name} or {}."""
    deadline = time.time() + timeout
    while True:
        try:
            for inc in get_json(ctx.urls["standin"] + "/incidents"):
                cid, name = inc.get("channel_id"), inc.get("channel_name") or ""
                opened = to_epoch(inc.get("opened_at")) or 0
                if cid in ctx.incidents_before or not name.startswith(ctx.prefix) or opened < since - 5:
                    continue
                info = ctx.reader.info(cid)
                if info.get("id") == cid and not info.get("is_archived"):
                    ctx.incidents_before.add(cid)
                    return {"id": cid, "name": name}
        except Exception as e:  # noqa: BLE001 - retried until the deadline
            print(f"  wait_new_channel: {type(e).__name__}: {e}"[:200], flush=True)
        if time.time() >= deadline:
            return {}
        time.sleep(2)


def wait_resolved(ctx: Ctx, channel_id: str, timeout: float = 120) -> bool:
    """The stand-in marked the incident of this channel resolved."""
    deadline = time.time() + timeout
    while True:
        try:
            for inc in get_json(ctx.urls["standin"] + "/incidents"):
                if inc.get("channel_id") == channel_id and inc.get("resolved_at"):
                    return True
        except Exception:  # noqa: BLE001
            pass
        if time.time() >= deadline:
            return False
        time.sleep(3)


def history(ctx: Ctx, channel_id: str) -> list[dict]:
    return ctx.reader.history(channel_id, limit=200)


def replies(ctx: Ctx, channel_id: str, thread_ts: str) -> list[dict]:
    """The thread, oldest first (the parent message first)."""
    resp = ctx.reader.call("conversations.replies", channel=channel_id, ts=thread_ts, limit=100)
    return resp.get("messages", [])


def message_by_ts(ctx: Ctx, channel_id: str, ts: str, thread_ts: str | None = None) -> dict | None:
    msgs = replies(ctx, channel_id, thread_ts) if thread_ts else history(ctx, channel_id)
    return next((m for m in msgs if m.get("ts") == ts), None)


def wait_block(ctx: Ctx, channel_id: str, block_id: str, timeout: float, thread_ts: str | None = None,
               after_ts: float | None = None) -> dict | None:
    """The first message from the Cinipal bot with this block id (newer than after_ts)."""
    deadline = time.time() + timeout
    while True:
        try:
            msgs = replies(ctx, channel_id, thread_ts) if thread_ts else history(ctx, channel_id)
            hits = [m for m in find_by_block_id(msgs, block_id)
                    if ctx.from_bot(m) and (after_ts is None or float(m["ts"]) > after_ts)]
            if hits:
                if not ctx.api_app_id:
                    ctx.api_app_id = hits[0].get("app_id") or (hits[0].get("bot_profile") or {}).get("app_id") or ""
                return hits[0]
        except Exception as e:  # noqa: BLE001
            print(f"  wait_block {block_id}: {type(e).__name__}: {e}"[:200], flush=True)
        if time.time() >= deadline:
            return None
        time.sleep(1)


def channel_by_name(ctx: Ctx, name: str) -> str | None:
    cursor = None
    for _ in range(10):
        kwargs = {"types": "public_channel", "exclude_archived": True, "limit": 200}
        if cursor:
            kwargs["cursor"] = cursor
        resp = ctx.reader.call("conversations.list", **kwargs)
        for ch in resp.get("channels", []):
            if ch.get("name") == name.lstrip("#"):
                return ch.get("id")
        cursor = (resp.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            return None
    return None


def block_text(message: dict, block_id: str) -> str:
    """The text of one block (all text fields inside it), or ''."""
    for block in message.get("blocks") or []:
        if block.get("block_id") == block_id:
            return message_text({"text": "", "blocks": [block]}).strip("\n")
    return ""


def slack_unescape(text: str) -> str:
    """Slack escapes &, < and > in message text."""
    return html.unescape(text or "")


def seen_before(message: dict) -> int | None:
    """The number next to "Seen before" in a message."""
    m = re.search(r"Seen before\W*(\d+)", message_text(message), flags=re.IGNORECASE)
    return int(m.group(1)) if m else None


# ---------- injected clicks ----------

def inject_click(ctx: Ctx, channel_id: str, message: dict, action_id: str, value: str,
                 user_id: str | None = None, user_name: str | None = None, channel_name: str = "") -> int:
    """A click on a button, as the human user (or as user_id). Returns the hook HTTP status."""
    payload = block_action(message, channel_id, action_id, value, user_id or ctx.human_id,
                           user_name or ctx.human_name, team_id=ctx.team_id, channel_name=channel_name)
    return post_hook(payload)


# ---------- check runner ----------

class StopRun(Exception):
    pass


class Checks:
    """Records checks into lib/report.Report. Stops at the first failure unless keep_going.

    Exit code from `finish()`: 0 all passed, 1 a check failed, 2 environment not ready.
    Value and limit go into the note ("value=…; limit=…"); time limits use seconds/limit.
    """

    def __init__(self, label: str, planned: list[tuple], keep_going: bool = False):
        self.report = Report(label)
        self.planned = planned  # [(number, name), ...]
        self.keep_going = keep_going
        self.done: set = set()
        self.files: dict[str, object] = {}
        self.env_error: str = ""

    def record(self, n, name, status, note="", seconds=None, limit=None):
        self.done.add(str(n))
        self.report.record(n, name, status, seconds, limit, note)

    def ok(self, n, name, note="", seconds=None, limit=None):
        self.record(n, name, PASS, note, seconds, limit)

    def fail(self, n, name, note="", seconds=None, limit=None, fatal: bool = True):
        self.record(n, name, FAIL, note, seconds, limit)
        if fatal and not self.keep_going:
            raise StopRun(note)

    def stop(self, n, name, note="", seconds=None, limit=None):
        """A failed check that later steps depend on: always stops, even with keep_going."""
        self.record(n, name, FAIL, note, seconds, limit)
        raise StopRun(note)

    def check(self, n, name, good: bool, note="", seconds=None, limit=None, fatal: bool = True) -> bool:
        if good:
            self.ok(n, name, note, seconds, limit)
        else:
            self.fail(n, name, note, seconds, limit, fatal=fatal)
        return good

    def skip(self, n, name, note):
        self.record(n, name, SKIPPED, note)

    def finish(self) -> int:
        for n, name in self.planned:
            if str(n) not in self.done:
                self.skip(n, name, "not run: an earlier check failed or the run stopped")
        if self.env_error:
            outcome, code = "environment not ready", 2
            self.report.notes.append(f"environment not ready: {self.env_error}")
        elif self.report.failed():
            outcome, code = "fail", 1
        else:
            outcome, code = "pass", 0
        self.report.write(self.files, outcome)
        print({0: "ALL CHECKS PASSED", 1: "A CHECK FAILED", 2: "ENVIRONMENT NOT READY"}[code], flush=True)
        return code
