"""Feature D2: the "Start a fake incident" button for the judges, with its guards.

- At start the connector finds #incidents, joins it, and keeps exactly one pinned start
  message from the bot there (block `fake_incident_start`, one button `start_fake_incident`).
  It updates that message. It posts a new one only when none exists.
- A press is a normal Bolt action (like Approve). It checks the guards, then calls
  POST <ORDERS_SYNC_URL>/admin/fault/random with no dry flag and uses only the HTTP status.
  The connector never learns which kind of incident started or its parameters, and the
  agent still gets only the alert.
- The running incident is the next new `inc-` channel after the press. It ends when the
  incident tool marks that channel resolved, when the channel is archived, when the
  investigate turn fails after all retries, or at the hang reset.
- Archived while a fault is still on (GET /admin/state, only the count of faults is read),
  or the investigate turn failed: the connector calls POST /admin/reset before the button
  comes back. A failed reset is tried again every RESET_RETRY_S.
- At every end, Flow.on_judge_end stops the fix buttons of that channel.
- Every press gets a thread reply under the start message.

Guards, saved in Postgres (table judge_guards), so a restart keeps them. The running incident is
a `judge_timer` task (tasks.py) whose `wake_at` is the hang reset:
- one incident at a time;
- a cooldown that starts when the incident ends (JUDGE_COOLDOWN_S, default 180);
- a daily cap on started incidents, per UTC day (JUDGE_DAILY_CAP, default 30);
- the hang reset: JUDGE_HANG_S (default 600) after the press with no end, the connector
  calls POST /admin/reset, posts "Reset after ..." in the incident channel, and the
  button is back (the cooldown starts then).
Guards that are not valid are not used: the button starts with a cooldown (never open). The old
/data/judge-state.json is imported once; one that is not valid is moved aside to `<path>.corrupt`.
"""

import copy
import json
import math
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from functools import partial

from slack_sdk.errors import SlackApiError

from common.alert_filters import channel_pattern_matches, default_channel_pattern

from . import legacy_import
from . import messages as M
from .flow import ORDERS_SYNC_URL, PREFIX
from .outbound import OutboundClient
from .store import tasks as store_tasks

HUB_NAME = "incidents"
STATE_PATH = "/data/judge-state.json"
START_BLOCK = "fake_incident_start"
START_ACTION = "start_fake_incident"
RESOLVED_BLOCK = "incident_resolved"   # the incident tool's "resolved" message in the incident channel
PREFLIGHT = PREFIX + "preflight-"

DEFAULTS = {"cooldown_s": 180, "hang_s": 600, "daily_cap": 30}
TICK_S = 2.0            # watchdog step
HISTORY_EVERY_S = 6.0   # read the incident channel for "resolved" (the message event is the fast path)
LIST_EVERY_S = 15.0     # look for the incident channel when the channel_created event was missed
RESET_RETRY_S = 30.0    # a failed hang reset is tried again after this
SETUP_RETRY_S = 5.0
PERSON_CACHE_S = 600
LINK_SKEW_S = 3         # a channel made up to 3 s before the press still counts (clock skew)


def settings_from_env(env=None) -> dict:
    env = os.environ if env is None else env
    out = {}
    for key, name in (("cooldown_s", "JUDGE_COOLDOWN_S"), ("hang_s", "JUDGE_HANG_S"),
                      ("daily_cap", "JUDGE_DAILY_CAP")):
        raw = str(env.get(name, "") or "").strip()
        try:
            out[key] = max(0, int(raw)) if raw else DEFAULTS[key]
        except ValueError:
            print(f"judge: {name} is not a whole number; using {DEFAULTS[key]}", flush=True)
            out[key] = DEFAULTS[key]
    return out


def utc_day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


# ---------------------------------------------------------------- the state file

def empty_state() -> dict:
    return {"version": 1, "hub_channel": None, "start_ts": None, "running": None,
            "last_ended_at": None, "last_incident": None, "day": None, "started_today": 0}


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def state_problem(data) -> str | None:
    """Why a loaded state file cannot be used, or None."""
    if not isinstance(data, dict):
        return "not a JSON object"
    for key in ("hub_channel", "start_ts", "day"):
        if data.get(key) is not None and not isinstance(data[key], str):
            return f"{key} is not text"
    if data.get("last_ended_at") is not None and not _num(data["last_ended_at"]):
        return "last_ended_at is not a number"
    count = data.get("started_today")
    if count is not None and not (isinstance(count, int) and not isinstance(count, bool) and count >= 0):
        return "started_today is not a whole number"
    run = data.get("running")
    if run is not None and not (isinstance(run, dict) and isinstance(run.get("id"), str)
                                and _num(run.get("started_at"))
                                and (run.get("channel") is None or isinstance(run["channel"], str))):
        return "running is not a valid incident"
    if data.get("last_incident") is not None and not isinstance(data["last_incident"], dict):
        return "last_incident is not an object"
    return None


class StateFile:
    """The guards file of older versions, read when the import refused it."""

    def __init__(self, path: str):
        self.path = path
        self.problem: str | None = None  # set by load() when the file was not valid

    def load(self, now: float | None = None) -> dict:
        """The saved guards. No file: empty guards. A file that is not valid: moved aside to
        `<path>.corrupt`, and the guards start with a cooldown (from `now`), never open."""
        state = empty_state()
        self.problem = None
        try:
            with open(self.path) as f:
                data = json.load(f)
        except FileNotFoundError:
            return state
        except ValueError as e:  # not JSON, or not UTF-8
            return self._corrupt(state, now, f"not valid JSON ({type(e).__name__})", move=True)
        except OSError as e:
            return self._corrupt(state, now, f"could not read it ({type(e).__name__})", move=False)
        problem = state_problem(data)
        if problem:
            return self._corrupt(state, now, problem, move=True)
        state.update({k: data[k] for k in state if k in data})
        return state

    def _corrupt(self, state: dict, now: float | None, why: str, move: bool) -> dict:
        where = ""
        if move:
            try:
                os.replace(self.path, self.path + ".corrupt")
                where = f"; moved to {self.path}.corrupt"
            except OSError as e:
                where = f"; could not move it aside ({type(e).__name__})"
        self.problem = why + where
        state["last_ended_at"] = time.time() if now is None else now
        print(f"judge: {self.path} is not usable: {self.problem}; starting with a cooldown", flush=True)
        return state


class GuardStore:
    """The guards and the running incident in Postgres."""

    def __init__(self, store, org_id: str, legacy_path: str, hang_s: float):
        self.store, self.org_id, self.legacy_path, self.hang_s = store, org_id, legacy_path, hang_s
        self.problem: str | None = None  # set by load() when the saved guards were not valid

    def _persist_legacy(self, _store, _org_id: str, prepared) -> tuple[int, int]:
        state = {**empty_state(), **prepared.items[0]}
        problem = state_problem(state)
        if problem:
            raise ValueError(problem)
        self.save(state)
        return 1, int(store_tasks.load_judge_state(self.store, self.org_id) is not None)

    def load(self, now: float) -> dict:
        self.problem = None
        try:
            legacy_import.cutover_legacy_judge_state(
                self.store, self.org_id, self.legacy_path, persist_and_verify_fn=self._persist_legacy)
        except Exception as e:  # noqa: BLE001 - not valid, or not readable: guards with a cooldown
            print(f"judge: could not import {self.legacy_path}: {M.redact(e)}", flush=True)
            old = StateFile(self.legacy_path)
            state = old.load(now)
            self.problem = old.problem or f"import failed ({type(e).__name__})"
            state["last_ended_at"] = now
            return state
        saved = store_tasks.load_judge_state(self.store, self.org_id)
        if saved is None:
            return empty_state()
        self.problem = state_problem(saved)
        if self.problem:
            print(f"judge: the saved guards are not usable: {self.problem}; starting with a cooldown", flush=True)
            return {**empty_state(), "last_ended_at": now}
        return {**empty_state(), **{k: v for k, v in saved.items() if k in empty_state()}}

    def save(self, state: dict) -> list[str]:
        return store_tasks.save_judge_state(self.store, self.org_id, state, hang_s=self.hang_s)


def started_today(state: dict, now: float) -> int:
    return int(state.get("started_today") or 0) if state.get("day") == utc_day(now) else 0


def decide(state: dict, now: float, settings: dict) -> tuple[str, int]:
    """("busy" | "daily" | "cooldown" | "ok", seconds of cooldown left)."""
    if state.get("running"):
        return "busy", 0
    if started_today(state, now) >= settings["daily_cap"]:
        return "daily", 0
    ended = state.get("last_ended_at")
    if ended is not None:
        left = min(float(ended) + settings["cooldown_s"] - now, settings["cooldown_s"])
        if left > 0:
            return "cooldown", max(1, math.ceil(left))
    return "ok", 0


# ---------------------------------------------------------------- texts (pure; judges see them)
# They never hold an incident kind or a parameter value: the connector does not know them.

def _section(block_id: str, text: str) -> dict:
    return {"type": "section", "block_id": block_id, "text": {"type": "mrkdwn", "text": text}}


def minutes_text(seconds: int) -> str:
    """600 -> '10 minutes', 150 -> '2.5 minutes', 45 -> '45 seconds'."""
    if seconds < 60:
        return f"{seconds} second" + ("" if seconds == 1 else "s")
    num = f"{seconds / 60:.1f}".rstrip("0").rstrip(".")
    return f"{num} minute" + ("" if num == "1" else "s")


def clock_text(ts: float) -> str:
    """A time that Slack shows in the reader's own time zone (fallback: UTC)."""
    utc = datetime.fromtimestamp(ts, timezone.utc).strftime("%H:%M")
    return f"<!date^{int(ts)}^{{time}}|{utc} UTC>"


def start_message(state: dict, settings: dict, bot_user_id: str = "") -> tuple[str, list]:
    """The pinned start message: the button when idle, "Running" and the channel link otherwise."""
    run = state.get("running")
    if run:
        lines = [f":hourglass_flowing_sand: *Running*: a fake incident started by <@{run['by']}> "
                 f"at {clock_text(run['started_at'])}."]
        if run.get("channel"):
            lines.append(f"Follow it in <#{run['channel']}>.")
        else:
            lines.append("The alert fires within about a minute. Then an incident channel opens, "
                         "and this message links to it.")
        lines.append("The button comes back when the incident ends. If nobody fixes it within "
                     f"{minutes_text(settings['hang_s'])}, it resets itself.")
        return "Running: a fake incident is in progress.", [_section(START_BLOCK, "\n".join(lines))]
    bot = f"<@{bot_user_id}>" if bot_user_id else "@Cinipal"
    lines = [
        ":test_tube: *Start a fake incident*",
        "Press the button to start a random fake incident on the Acme demo shop (all data is fictional). "
        "Within about a minute an alert fires and an `inc-` channel opens. Cinipal investigates it there, "
        "shows the cause with evidence, and proposes a fix for an approver to decide. "
        f"You can also ask it questions there with {bot}.",
        f"_One fake incident at a time. After each one, the button waits {minutes_text(settings['cooldown_s'])}. "
        f"At most {settings['daily_cap']} a day._",
    ]
    last = state.get("last_incident") or {}
    if last.get("channel") and last.get("ended_at"):
        lines.append(f"Last fake incident: <#{last['channel']}>, ended at {clock_text(last['ended_at'])}.")
    return "Start a fake incident", [
        _section(START_BLOCK, "\n".join(lines)),
        {"type": "actions", "block_id": START_BLOCK + "_button", "elements": [
            {"type": "button", "action_id": START_ACTION, "style": "primary", "value": "start",
             "text": {"type": "plain_text", "text": "Start a fake incident"}}]},
    ]


def retired_message() -> tuple[str, list]:
    text = "This start button moved. Use the pinned message in this channel."
    return text, [_section("fake_incident_old", f"_{text}_")]


def started_reply(user_id: str) -> tuple[str, list]:
    text = (f":rocket: <@{user_id}> started a fake incident. The alert fires within about a minute "
            "and an `inc-` channel opens. Cinipal investigates it there.")
    return text, [_section("fake_incident_reply", text)]


def refusal_reply(verdict: str, user_id: str, seconds_left: int, channel: str | None, settings: dict) -> tuple[str, list]:
    if verdict == "busy":
        where = f" in <#{channel}>" if channel else ""
        text = (f":no_entry_sign: <@{user_id}> One incident at a time: a fake incident is already "
                f"running{where}. The button comes back when it ends.")
    elif verdict == "daily":
        text = (f":no_entry_sign: <@{user_id}> The daily cap is reached: {settings['daily_cap']} fake "
                "incidents today. The count starts again at 00:00 UTC.")
    elif verdict == "cooldown":
        text = (f":hourglass: <@{user_id}> Cooldown after the last fake incident. "
                f"The next one can start in {seconds_left} seconds.")
    else:
        text = f":warning: <@{user_id}> I could not save the guards, so I did not start anything. Try again later."
    return text, [_section("fake_incident_reply", text)]


def failed_reply(user_id: str, status: int) -> tuple[str, list]:
    answer = f"answered HTTP {status}" if status else "did not answer"
    text = (f":warning: <@{user_id}> I could not start a fake incident: the demo system {answer}. "
            "Nothing runs. Try again in a minute.")
    return text, [_section("fake_incident_reply", text)]


def check_failed_reply(user_id: str) -> tuple[str, list]:
    text = f":warning: <@{user_id}> I could not check who pressed the button. Nothing started. Try again."
    return text, [_section("fake_incident_reply", text)]


def reset_note(hang_s: int, hub: str | None) -> tuple[str, list]:
    where = f"the pinned message in <#{hub}>" if hub else "the pinned message in #incidents"
    text = (f":recycle: Reset after {minutes_text(hang_s)}. I cleared this fake incident on the demo system. "
            "The alert clears by itself soon. "
            f"A new fake incident can start from {where}.")
    return "Reset after " + minutes_text(hang_s) + ".", [_section("fake_incident_reset", text)]


AGENT_FAILED_TEXT = "The bot could not finish this one. The demo was reset."


def agent_failed_note(channel: str | None = None) -> tuple[str, list]:
    """In the incident channel (no channel), and under the start message (with the channel)."""
    where = f" (<#{channel}>)" if channel else ""
    text = f":recycle: {AGENT_FAILED_TEXT}{where}"
    return AGENT_FAILED_TEXT, [_section("fake_incident_agent_failed", text)]


# ---------------------------------------------------------------- HTTP to the demo app

def http_post(outbound: OutboundClient, url: str, body: dict | None, timeout: float = 15) -> int:
    """POST and return only the HTTP status (0: no answer). The answer body is never read."""
    data = json.dumps(body).encode() if body is not None else b""
    try:
        return outbound.request("POST", url, body=data, headers={"Content-Type": "application/json"},
                                timeout=timeout, integration_key="orders-sync").status
    except Exception as e:  # noqa: BLE001 - the caller handles "no answer"
        print(f"judge: POST {url} failed: {type(e).__name__}", flush=True)
        return 0


def http_fault_count(outbound: OutboundClient, url: str, timeout: float = 10) -> int:
    """GET <orders-sync>/admin/state and return only the number of active faults (-1: no
    answer or not readable). The kinds and parameters are not kept or logged."""
    try:
        r = outbound.request("GET", url, timeout=timeout, integration_key="orders-sync", read_body=True)
        faults = json.loads(r.body.decode()).get("faults")
        return len(faults) if isinstance(faults, list) else -1
    except Exception as e:  # noqa: BLE001
        print(f"judge: GET {url} failed: {type(e).__name__}", flush=True)
        return -1


# ---------------------------------------------------------------- the button

class JudgeButton:
    def __init__(self, client, bot_user_id: str, bot_id: str, events, settings: dict | None = None,
                 state_path: str = STATE_PATH, orders_sync_url: str = ORDERS_SYNC_URL, post=None,
                 clock=time.time, on_end=None, fault_count=None, tasks=None, channel_matcher=None):
        self.client = client
        # Called as on_end(channel id, reset) at every end of a linked incident
        # (Flow.on_judge_end: the fix buttons of that channel stop).
        self.on_end = on_end
        outbound = OutboundClient(events.store, events.org_id)
        self.fault_count = fault_count or partial(http_fault_count, outbound)
        self.bot_user_id = bot_user_id
        self.bot_id = bot_id
        self.events = events
        self.settings = settings or settings_from_env()
        self.orders_sync_url = orders_sync_url.rstrip("/")
        self.post = post or partial(http_post, outbound)
        self.clock = clock
        self.lock = threading.Lock()         # the state and its file
        self.render_lock = threading.Lock()  # one chat.update of the start message at a time
        self.tasks = tasks  # tasks.TaskManager: fires the hang reset. None: the watchdog does.
        self.store = GuardStore(events.store, events.org_id, state_path, self.settings["hang_s"])
        self.state = self.store.load(now=clock())
        self.hub: str | None = None
        self.start_ts: str | None = None
        self.ready = False
        self.stopped = threading.Event()
        self.people: dict[str, tuple[bool, float]] = {}  # user id -> (is a person, checked at)
        self.polled = {"history": 0.0, "list": 0.0, "reset": 0.0}
        default_pattern = default_channel_pattern(PREFIX)
        self.channel_matcher = channel_matcher or (lambda name: channel_pattern_matches(default_pattern, name))
        if self.store.problem:
            self._log("judge_state_corrupt", {"path": state_path, "problem": self.store.problem})
            try:
                with self.lock:
                    self._save()  # a clean file with the cooldown, so a restart keeps it
            except Exception as e:  # noqa: BLE001
                print(f"judge: could not save the guards: {type(e).__name__}", flush=True)
        running = "running" if self.state.get("running") else "idle"
        print(f"judge: {self.settings}; state {running}, {self.state.get('started_today')} started on "
              f"{self.state.get('day')}", flush=True)

    # ---------- small helpers ----------

    def _save(self) -> None:
        """Call with self.lock held."""
        for task_id in self.store.save(self.state):
            if self.tasks:
                self.tasks.wake(task_id)  # its timer workflow ends

    def _log(self, type_: str, data: dict) -> None:
        self.events.add(self.hub or "judge", type_, data)

    def snapshot(self) -> dict:
        with self.lock:
            return copy.deepcopy(self.state)

    def content(self) -> tuple[str, list]:
        return start_message(self.snapshot(), self.settings, self.bot_user_id)

    def from_us(self, msg: dict) -> bool:
        return msg.get("user") == self.bot_user_id or bool(self.bot_id and msg.get("bot_id") == self.bot_id)

    def is_start_message(self, msg: dict) -> bool:
        return self.from_us(msg) and any(b.get("block_id") == START_BLOCK for b in msg.get("blocks") or [])

    def end_kind(self, msg: dict) -> str | None:
        """"resolved" (the incident tool's "resolved" message, or the topic set to "Status:
        resolved"), "archived" (the channel was archived), or None."""
        if msg.get("subtype") == "channel_archive":
            return "archived"
        if self.from_us(msg):
            return None
        if any(b.get("block_id") == RESOLVED_BLOCK for b in msg.get("blocks") or []):
            return "resolved"
        if msg.get("subtype") == "channel_topic":
            if "status: resolved" in str(msg.get("topic") or msg.get("text") or "").lower():
                return "resolved"
        return None

    def reply(self, channel: str | None, thread_ts: str | None, msg: tuple[str, list]) -> None:
        if not channel or not thread_ts:
            print("judge: no start message to reply under", flush=True)
            return
        text, blocks = msg
        try:
            self.client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=text, blocks=blocks)
        except Exception as e:  # noqa: BLE001
            print(f"judge: could not reply: {M.redact(e)}", flush=True)

    # ---------- the start message ----------

    def start(self) -> None:
        threading.Thread(target=self.run_forever, name="judge", daemon=True).start()

    def run_forever(self) -> None:
        """Set up the start message (retried), then the watchdog: link, end, hang reset."""
        next_setup = 0.0
        while not self.stopped.is_set():
            if not self.ready and time.monotonic() >= next_setup:
                try:
                    self.setup()
                except Exception as e:  # noqa: BLE001
                    print(f"judge: setup failed, trying again in {SETUP_RETRY_S:.0f} s: {M.redact(e)}", flush=True)
                next_setup = time.monotonic() + SETUP_RETRY_S
            try:
                self.tick()
            except Exception as e:  # noqa: BLE001
                print(f"judge: watchdog step failed: {M.redact(e)}", flush=True)
            self.stopped.wait(TICK_S)

    def setup(self) -> bool:
        hub = self.find_hub()
        if not hub:
            print(f"judge: no #{HUB_NAME} channel yet (the incident tool makes it at its start)", flush=True)
            return False
        self.hub = hub
        try:
            self.client.conversations_join(channel=hub)
        except SlackApiError as e:
            if e.response.get("error") != "already_in_channel":
                raise
        self.ensure_start_message()
        with self.lock:
            self.state["hub_channel"] = hub
            self._save()
        self.ready = True
        self.render()
        print(f"judge: start message {self.start_ts} in #{HUB_NAME} ({hub})", flush=True)
        return True

    def find_hub(self) -> str | None:
        for page in self.client.conversations_list(types="public_channel", exclude_archived=True, limit=200):
            for c in page.get("channels", []):
                if c.get("name") == HUB_NAME:
                    return c["id"]
        try:
            return self.client.conversations_create(name=HUB_NAME)["channel"]["id"]
        except SlackApiError as e:
            print(f"judge: could not make #{HUB_NAME}: {e.response.get('error')}", flush=True)
            return None

    def find_start_messages(self) -> dict[str, bool]:
        """Our start messages in #incidents: ts -> pinned."""
        found: dict[str, bool] = {}
        try:
            for item in self.client.pins_list(channel=self.hub).get("items", []):
                msg = item.get("message") or {}
                if msg.get("ts") and self.is_start_message(msg):
                    found[msg["ts"]] = True
        except SlackApiError as e:
            print(f"judge: pins.list failed ({e.response.get('error')}); reading the history only", flush=True)
        for msg in self.client.conversations_history(channel=self.hub, limit=200).get("messages", []):
            if msg.get("ts") and self.is_start_message(msg):
                found[msg["ts"]] = found.get(msg["ts"], False) or self.hub in (msg.get("pinned_to") or [])
        return found

    def ensure_start_message(self) -> None:
        """Keep exactly one current start message, pinned. Others are unpinned and retired."""
        found = self.find_start_messages()
        with self.lock:
            saved = self.state.get("start_ts")
        if saved in found:
            current = saved
        else:
            pinned = sorted((ts for ts, p in found.items() if p), key=float)
            current = (pinned or sorted(found, key=float) or [None])[-1]
        if current is None:
            text, blocks = self.content()
            current = self.client.chat_postMessage(channel=self.hub, text=text, blocks=blocks)["ts"]
            found[current] = False
            self._log("judge_start_posted", {"ts": current})
        if not found[current]:
            try:
                self.client.pins_add(channel=self.hub, timestamp=current)
            except SlackApiError as e:
                if e.response.get("error") != "already_pinned":
                    print(f"judge: could not pin the start message: {e.response.get('error')}", flush=True)
                    self._log("judge_pin_failed", {"ts": current, "error": str(e.response.get("error"))})
        for ts, pinned in found.items():
            if ts != current:
                self.retire(ts, pinned)
        self.start_ts = current
        with self.lock:
            self.state["start_ts"] = current
            self._save()

    def retire(self, ts: str, pinned: bool) -> None:
        if pinned:
            try:
                self.client.pins_remove(channel=self.hub, timestamp=ts)
            except SlackApiError as e:
                print(f"judge: could not unpin an old start message: {e.response.get('error')}", flush=True)
        text, blocks = retired_message()
        try:
            self.client.chat_update(channel=self.hub, ts=ts, text=text, blocks=blocks)
        except SlackApiError as e:
            print(f"judge: could not retire an old start message: {e.response.get('error')}", flush=True)
        self._log("judge_start_retired", {"ts": ts})

    def render(self) -> None:
        """Show the current state in the start message. Never raises."""
        if not self.ready or not self.start_ts:
            return
        with self.render_lock:
            try:
                text, blocks = self.content()
                try:
                    self.client.chat_update(channel=self.hub, ts=self.start_ts, text=text, blocks=blocks)
                except SlackApiError as e:
                    if e.response.get("error") not in ("message_not_found", "cant_update_message"):
                        raise
                    print("judge: the start message is gone; posting a new one", flush=True)
                    self.ensure_start_message()
            except Exception as e:  # noqa: BLE001
                print(f"judge: could not update the start message: {M.redact(e)}", flush=True)

    # ---------- the press ----------

    def is_person(self, user_id: str) -> bool | None:
        """Anyone in the workspace who is not a bot. None when users.info failed."""
        if not user_id:
            return False
        hit = self.people.get(user_id)
        if hit and time.monotonic() - hit[1] < PERSON_CACHE_S:
            return hit[0]
        try:
            user = self.client.users_info(user=user_id)["user"]
        except Exception as e:  # noqa: BLE001
            print(f"judge: users.info failed: {M.redact(e)}", flush=True)
            return None
        person = not (user.get("is_bot") or user_id == "USLACKBOT")
        self.people[user_id] = (person, time.monotonic())
        return person

    def on_press(self, body: dict) -> None:
        """Runs in a thread after ack(). Two presses at the same moment: the lock and the state
        check let exactly one of them start a fault."""
        user_id = (body.get("user") or {}).get("id", "")
        container = body.get("container") or {}
        channel = container.get("channel_id") or (body.get("channel") or {}).get("id") or self.hub
        thread_ts = container.get("message_ts") or self.start_ts
        source = body.get("_cinipal_click_source", "slack")
        person = self.is_person(user_id)
        if person is None:
            self.reply(channel, thread_ts, check_failed_reply(user_id))
            return
        if not person:
            print(f"judge: press by {user_id} ignored: a bot", flush=True)
            return
        now = self.clock()
        run = None
        with self.lock:
            verdict, left = decide(self.state, now, self.settings)
            busy_channel = (self.state.get("running") or {}).get("channel")
            if verdict == "ok":
                before = copy.deepcopy(self.state)
                run = {"id": uuid.uuid4().hex[:12], "started_at": now, "by": user_id,
                       "channel": None, "channel_name": None}
                day = utc_day(now)
                if self.state.get("day") != day:
                    self.state["day"], self.state["started_today"] = day, 0
                self.state["started_today"] = int(self.state.get("started_today") or 0) + 1
                self.state["running"] = run
                try:
                    self._save()
                except Exception as e:  # noqa: BLE001
                    print(f"judge: could not save the guards: {type(e).__name__}", flush=True)
                    self.state, verdict, run = before, "nosave", None
        self._log("judge_press", {"user_id": user_id, "source": source, "verdict": verdict, "seconds_left": left})
        if run is None:
            self.reply(channel, thread_ts, refusal_reply(verdict, user_id, left, busy_channel, self.settings))
            return
        if self.tasks:
            try:
                self.tasks.park_id(store_tasks.judge_task_id(self.events.org_id, run["id"]))
            except Exception as e:  # noqa: BLE001 - the next start parks it
                print(f"judge: could not start the hang timer: {M.redact(e)}", flush=True)
        status = self.post(f"{self.orders_sync_url}/admin/fault/random", {})
        if not 200 <= status < 300:
            if status == 0:  # no answer: a fault may have started anyway
                self.post(f"{self.orders_sync_url}/admin/reset", None)
            with self.lock:
                if (self.state.get("running") or {}).get("id") == run["id"]:
                    self.state["running"] = None
                    self.state["started_today"] = max(0, int(self.state.get("started_today") or 0) - 1)
                    self._save()
            self._log("judge_start_failed", {"incident": run["id"], "http_status": status})
            self.render()
            self.reply(channel, thread_ts, failed_reply(user_id, status))
            return
        self._log("judge_started", {"incident": run["id"], "user_id": user_id, "http_status": status})
        self.render()
        self.reply(channel, thread_ts, started_reply(user_id))

    # ---------- linking the press to its incident channel ----------

    def starter_for_channel(self, cid: str) -> str | None:
        """Return the Slack user id who pressed the judge button for `cid`, or None."""
        if not cid:
            return None
        with self.lock:
            run = self.state.get("running")
            if run and run.get("channel") == cid:
                return run.get("by") or None
        return None

    def on_channel_created(self, channel: dict) -> None:
        """Called from the channel_created handler, next to Flow.on_channel_created."""
        cid, name = channel.get("id") or "", channel.get("name") or ""
        if not cid or not self.channel_matcher(name) or name.startswith(PREFLIGHT):
            return
        created = channel.get("created")
        if self.link(cid, name, float(created) if created else self.clock()):
            threading.Thread(target=self.render, daemon=True).start()

    def link(self, cid: str, name: str, created: float) -> bool:
        """The next new inc- channel after a successful press is the running incident."""
        with self.lock:
            run = self.state.get("running")
            if not run or run.get("channel") or created < int(run["started_at"]) - LINK_SKEW_S:
                return False
            run["channel"], run["channel_name"], run["linked_at"] = cid, name, self.clock()
            self._save()
            rid = run["id"]
        self._log("judge_linked", {"incident": rid, "channel": cid})
        return True

    def find_channel(self, run: dict) -> None:
        """Fallback when the channel_created event was missed (for example during a restart)."""
        since = int(float(run["started_at"])) - LINK_SKEW_S
        best = None
        for page in self.client.conversations_list(types="public_channel", exclude_archived=True, limit=200):
            for c in page.get("channels", []):
                name = c.get("name") or ""
                if not self.channel_matcher(name) or name.startswith(PREFLIGHT):
                    continue
                created = float(c.get("created") or 0)
                if created >= since and (best is None or created < best[0]):
                    best = (created, c["id"], name)
        if best and self.link(best[1], best[2], best[0]):
            self.render()

    # ---------- the end ----------

    def on_message(self, event: dict) -> None:
        """Called for every message event. Fast path for the end: the incident tool's resolve,
        or the channel archived."""
        with self.lock:
            run = self.state.get("running") or {}
            rid, cid = run.get("id"), run.get("channel")
        kind = self.end_kind(event) if cid and event.get("channel") == cid else None
        if kind == "resolved":
            threading.Thread(target=self.finish, args=(rid, "resolved"), daemon=True).start()
        elif kind == "archived":
            threading.Thread(target=self.abort_run, args=(rid, "archived"), daemon=True).start()

    def finish(self, rid: str, how: str) -> None:
        run = self.end(rid, how)
        if run:
            self.notify_end(run, reset=False)
            self.render()

    def end(self, rid: str, how: str) -> dict | None:
        """Mark the incident ended (the cooldown starts now). Returns the ended run, or None
        when it is not the running one."""
        now = self.clock()
        with self.lock:
            run = self.state.get("running")
            if not run or run.get("id") != rid:
                return None
            self.state["running"] = None
            self.state["last_ended_at"] = now
            self.state["last_incident"] = {"channel": run.get("channel"), "how": how,
                                           "started_at": run["started_at"], "ended_at": now}
            self._save()
        self._log("judge_ended", {"incident": rid, "channel": run.get("channel"), "how": how,
                                  "seconds": round(now - float(run["started_at"]), 1)})
        return run

    def notify_end(self, run: dict, reset: bool) -> None:
        """Tell the flow, so the fix buttons of the incident channel stop. Never raises."""
        if run.get("channel") and self.on_end:
            try:
                self.on_end(run["channel"], reset)
            except Exception as e:  # noqa: BLE001
                print(f"judge: the end callback failed: {M.redact(e)}", flush=True)

    def channel_end(self, run: dict) -> str | None:
        """"resolved" or "archived" from the incident channel's history (resolved wins), or None."""
        oldest = f"{float(run['started_at']) - 5:.6f}"
        try:
            msgs = self.client.conversations_history(channel=run["channel"], oldest=oldest, limit=100)
        except SlackApiError as e:
            print(f"judge: could not read the incident channel: {e.response.get('error')}", flush=True)
            return None
        kinds = {self.end_kind(m) for m in msgs.get("messages", [])}
        return "resolved" if "resolved" in kinds else ("archived" if "archived" in kinds else None)

    def reset_demo(self, run: dict, why: str) -> bool:
        """POST /admin/reset. False (logged; the watchdog tries again) when it failed."""
        status = self.post(f"{self.orders_sync_url}/admin/reset", None)
        if 200 <= status < 300:
            return True
        print(f"judge: the {why} reset failed (HTTP {status}); trying again in {RESET_RETRY_S:.0f} s", flush=True)
        self._log("judge_reset_failed", {"incident": run["id"], "why": why, "http_status": status})
        return False

    def on_timer(self, rid: str) -> bool:
        """The hang timer of incident `rid` is due, maybe while the connector was down.
        False: it still runs (the reset failed, or the watchdog is ending it), so ask again."""
        with self.lock:
            run = copy.deepcopy(self.state.get("running"))
        if not run or run["id"] != rid:
            return True
        if not run.get("abort"):
            self.hang_reset(run)
        with self.lock:
            return (self.state.get("running") or {}).get("id") != rid

    def hang_reset(self, run: dict) -> None:
        """No end within JUDGE_HANG_S of the press: clear the fault, say so, bring the button back."""
        if not self.reset_demo(run, "hang"):
            return
        if not self.end(run["id"], "hang reset"):
            return
        self.notify_end(run, reset=True)
        text, blocks = reset_note(self.settings["hang_s"], self.hub)
        if run.get("channel"):
            try:
                self.client.chat_postMessage(channel=run["channel"], text=text, blocks=blocks)
            except Exception as e:  # noqa: BLE001
                print(f"judge: could not post the reset note: {M.redact(e)}", flush=True)
        else:
            self.reply(self.hub, self.start_ts, (text, blocks))
        self.render()

    # ---------- the early end: archived, or the agent failed ----------

    def agent_failed(self, cid: str) -> None:
        """Flow: the investigate turn of channel `cid` failed after all retries. When it is the
        running judge incident, end it now (do not wait for the hang reset)."""
        with self.lock:
            run = self.state.get("running") or {}
            rid = run.get("id") if cid and run.get("channel") == cid else None
        if rid:
            self.abort_run(rid, "agent failed")

    def abort_run(self, rid: str, how: str) -> None:
        """Mark the running incident for an early end (saved, so a restart keeps it), then try it."""
        with self.lock:
            run = self.state.get("running")
            if not run or run.get("id") != rid:
                return
            if not run.get("abort"):
                run["abort"] = how
                self._save()
            run = copy.deepcopy(run)
        self._log("judge_abort", {"incident": rid, "channel": run.get("channel"), "how": run["abort"]})
        self.polled["reset"] = self.clock()
        self.abort(run)

    def abort(self, run: dict) -> None:
        """The early end. Archived with no fault on: just end. Otherwise POST /admin/reset
        first; if that fails, the incident stays running and the watchdog tries again."""
        how = run["abort"]
        reset = True
        if how == "archived":
            reset = self.fault_count(f"{self.orders_sync_url}/admin/state") != 0  # unknown (-1): reset
        if reset and not self.reset_demo(run, how):
            return
        if not self.end(run["id"], how + (" (reset)" if reset else "")):
            return
        self.notify_end(run, reset=reset)
        if how == "agent failed":
            if run.get("channel"):
                try:
                    self.client.chat_postMessage(channel=run["channel"], text=AGENT_FAILED_TEXT,
                                                 blocks=agent_failed_note()[1])
                except Exception as e:  # noqa: BLE001
                    print(f"judge: could not post the agent-failed note: {M.redact(e)}", flush=True)
            self.reply(self.hub, self.start_ts, agent_failed_note(run.get("channel")))
        self.render()

    def tick(self) -> None:
        """One watchdog step."""
        now = self.clock()
        with self.lock:
            run = copy.deepcopy(self.state.get("running"))
        if not run:
            return
        if run.get("abort"):
            if now - self.polled["reset"] >= RESET_RETRY_S:
                self.polled["reset"] = now
                self.abort(run)
            return
        if not (self.tasks and self.tasks.durable) and now - float(run["started_at"]) >= self.settings["hang_s"]:
            if now - self.polled["reset"] >= RESET_RETRY_S:
                self.polled["reset"] = now
                self.hang_reset(run)
            return
        if not run.get("channel"):
            if now - self.polled["list"] >= LIST_EVERY_S:
                self.polled["list"] = now
                self.find_channel(run)
            return
        if now - self.polled["history"] >= HISTORY_EVERY_S:
            self.polled["history"] = now
            kind = self.channel_end(run)
            if kind == "resolved":
                self.finish(run["id"], "resolved")
            elif kind == "archived":
                self.abort_run(run["id"], "archived")
