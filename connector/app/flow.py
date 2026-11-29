"""The incident flow (spec 4.3, points 1 to 9) and questions in the channel (feature A).

Slow work runs in threads. All agent turns of one channel (investigate, verify, ask,
runbook) go through one queue per channel, so they run one after the other, never two at once.
"""

import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable

from slack_sdk import WebClient

from . import kb
from . import messages as M
from .agent import TIMEOUT, container_name, run_turn
from .eventlog import EventLog
from .runbook import Runbooks

PREFIX = os.environ.get("INCIDENT_CHANNEL_PREFIX", "inc-")
ORDERS_SYNC_URL = os.environ.get("ORDERS_SYNC_URL", "http://orders-sync:8080")
ALERT_WAIT_SECONDS = 20
STATUS_MIN_GAP = 2.0  # seconds between two status updates
SKIP_SUBTYPES = {"channel_join", "channel_topic", "channel_purpose", "channel_name"}

ASK_TIMEOUT = 170          # seconds; the agent script stops claude after 150 s
MAX_QUESTION_CHARS = 2000
# A Claude run that fails on a rate limit or an overload is tried again, at most twice.
RETRY_DELAYS = (10, 30)    # seconds before retry 1 and retry 2
RETRYABLE_RE = re.compile(r"\b(429|529)\b|rate.?limit|overloaded|too many requests|usage limit", re.IGNORECASE)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Flow:
    def __init__(self, client: WebClient, bot_user_id: str, bot_id: str, events: EventLog):
        self.client = client
        self.bot_user_id = bot_user_id
        self.bot_id = bot_id
        self.events = events
        self.lock = threading.Lock()
        self.seen_channels: set[str] = set()
        self.sessions: dict[str, str] = {}  # channel id -> agent session id
        self.proposals: dict[str, dict] = {}  # proposal id -> {state, channel, ts, fix}
        self.queues: dict[str, ThreadPoolExecutor] = {}  # channel id -> its turn queue (one worker)
        self.turn_numbers: dict[str, int] = {}  # channel id -> number of the last agent container
        self.names: dict[str, str] = {}  # channel id -> channel name
        self.asked: set[tuple[str, str]] = set()  # (channel id, message ts) of mentions already handled
        self.asking: set[tuple[str, str]] = set()  # mentions being handled now (no reply posted yet)
        # Channels whose judge incident ended (judge.py) -> the text that replaces their fix buttons.
        self.ended_channels: dict[str, str] = {}
        # Set by main.py (judge.agent_failed): called with the channel id when the investigate
        # turn failed after all retries, so a judge incident ends at once.
        self.on_investigate_failed: Callable[[str], None] | None = None
        self.restore()
        self.runbooks = Runbooks(self)  # feature B: the runbook draft after "Recovered"

    def restore(self) -> None:
        """After a restart: the session of each channel (last `agent_started`) and the mentions
        already handled, from the event log."""
        for ev in self.events.get():
            cid, data = ev.get("incident_id") or "", ev.get("data") or {}
            if ev.get("type") == "agent_started" and data.get("session_id"):
                self.sessions[cid] = data["session_id"]
            elif ev.get("type") in ("ask_received", "ask_outside") and data.get("ts"):
                self.asked.add((cid, data["ts"]))
        print(f"restored from the event log: {len(self.sessions)} sessions, {len(self.asked)} mentions", flush=True)

    # ---------- helpers ----------

    # Every message goes through redact_all: agent text never carries a token to Slack.
    def post(self, channel: str, msg: tuple[str, list]) -> str:
        text, blocks = M.redact_all(msg)
        return self.client.chat_postMessage(channel=channel, text=text, blocks=blocks)["ts"]

    def update(self, channel: str, ts: str, msg: tuple[str, list]) -> None:
        text, blocks = M.redact_all(msg)
        self.client.chat_update(channel=channel, ts=ts, text=text, blocks=blocks)

    def fail(self, channel: str, what: str, detail: str) -> None:
        self.events.add(channel, "error", {"what": what, "detail": M.redact(detail)[:1000]})
        try:
            self.post(channel, M.error_message(what, detail))
        except Exception as e:
            print(f"could not post error message: {M.redact(e)}", flush=True)

    def start(self, target, *args) -> None:
        threading.Thread(target=target, args=args, daemon=True).start()

    # ---------- the per-channel turn queue ----------

    def next_container(self, cid: str, turn: str) -> str:
        with self.lock:
            n = self.turn_numbers.get(cid, 0) + 1
            self.turn_numbers[cid] = n
        return container_name(cid, turn, n)

    def channel_queue(self, cid: str) -> ThreadPoolExecutor:
        with self.lock:
            queue = self.queues.get(cid)
            if queue is None:
                queue = self.queues[cid] = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"turns-{cid}")
            return queue

    def run_agent(self, cid: str, turn: str, make_input: Callable[[], dict | None],
                  on_line: Callable[[dict, str], None], timeout: int = TIMEOUT, name: str | None = None) -> dict:
        """Run one turn after the earlier turns of this channel, and wait for its result.

        make_input() runs when the turn's time comes (so it sees the session of the turn
        before it). It returns the input, or None: then no container runs and the result
        has `skipped: true`. on_line(obj, container name) gets each stream line."""
        return self.submit_agent(cid, turn, make_input, on_line, timeout, name).result()

    def submit_agent(self, cid: str, turn: str, make_input: Callable[[], dict | None],
                     on_line: Callable[[dict, str], None], timeout: int = TIMEOUT, name: str | None = None) -> Future:
        """Like run_agent, but returns at once: the future gives the result."""
        return self.channel_queue(cid).submit(self._run_queued, cid, turn, make_input, on_line, timeout, name)

    def _run_queued(self, cid: str, turn: str, make_input, on_line, timeout: int, name: str | None) -> dict:
        try:
            input_obj = make_input()
            if input_obj is None:
                return {"type": "nucipal_result", "ok": False, "skipped": True, "error": "no input for this turn"}
            for attempt in range(len(RETRY_DELAYS) + 1):
                if attempt or not name:
                    name = self.next_container(cid, turn)
                res = run_turn(cid, turn, input_obj, lambda obj, n=name: on_line(obj, n), name, timeout)
                error = str(res.get("error") or "")
                if res.get("ok") or attempt == len(RETRY_DELAYS) or not RETRYABLE_RE.search(error):
                    if res.get("ok") and res.get("session_id"):
                        self.sessions[cid] = res["session_id"]
                    return res
                delay = RETRY_DELAYS[attempt]
                self.events.add(cid, "agent_retry", {"turn": turn, "container": name, "retry": attempt + 1,
                                                     "delay_s": delay, "error": M.redact(error)[:300]})
                time.sleep(delay)
        except Exception as e:  # the caller posts the error
            return {"type": "nucipal_result", "ok": False, "error": f"the agent turn crashed: {M.redact(e)}"}
        return {"type": "nucipal_result", "ok": False, "error": "no attempt ran"}

    # ---------- point 1: a new channel ----------

    def on_channel_created(self, channel: dict) -> None:
        cid, name = channel.get("id", ""), channel.get("name", "")
        if cid and name:
            with self.lock:
                self.names[cid] = name
        if not name.startswith(PREFIX):
            return
        with self.lock:
            if cid in self.seen_channels:
                return
            self.seen_channels.add(cid)
        self.events.add(cid, "channel_seen", {"name": name, "creator": channel.get("creator")})
        target = self.run_preflight if name.startswith(PREFIX + "preflight-") else self.run_incident
        self.start(target, cid, name)

    def join(self, cid: str) -> None:
        self.client.conversations_join(channel=cid)
        self.events.add(cid, "bot_joined", {"bot_user_id": self.bot_user_id})

    # ---------- points 2 to 5: investigate ----------

    def wait_for_alert(self, cid: str) -> str:
        """Point 2: wait up to 20 s for the first message of the incident tool."""
        deadline = time.time() + ALERT_WAIT_SECONDS
        while time.time() < deadline:
            msgs = self.client.conversations_history(channel=cid, limit=50).get("messages", [])
            for m in reversed(msgs):  # oldest first
                if m.get("subtype") in SKIP_SUBTYPES or m.get("bot_id") == self.bot_id:
                    continue
                if m.get("user") == self.bot_user_id:
                    continue
                return m.get("text", "")
            time.sleep(2)
        return ""

    def run_incident(self, cid: str, name: str) -> None:
        try:
            self.join(cid)
            self.post(cid, M.ack_message())
            alert_text = self.wait_for_alert(cid) or f"(no alert message found in {ALERT_WAIT_SECONDS} s) channel {name}"
            status_ts = self.post(cid, M.status_message("Starting the investigation..."))
        except Exception as e:
            self.fail(cid, "I could not start on this incident.", str(e))
            return

        result = self.agent_turn(cid, "investigate", status_ts, {
            "incident_id": cid, "channel_name": name, "alert_text": alert_text, "started_at": now_iso(),
        })
        if result is None:
            hook = self.on_investigate_failed
            if hook:
                try:
                    hook(cid)
                except Exception as e:
                    print(f"the investigate-failed callback failed: {M.redact(e)}", flush=True)
            return
        body = result.get("result") or {}
        try:
            # Feature B: "Seen before" is counted by plain code from the KB notes of the cited runbook.
            seen = kb.seen_before((body.get("seen_before") or {}).get("source"))
            rc_ts = self.post(cid, M.root_cause_message(body, seen))
            self.events.add(cid, "root_cause_posted", {"message_ts": rc_ts, "result": body, "seen_before": seen})
            fix = body.get("fix") or {"action": "none", "target": "?", "reason": "no fix in the result"}
            proposal_id = "prop-" + uuid.uuid4().hex[:12]
            with self.lock:
                ended = self.ended_channels.get(cid)  # the judge incident ended: no active buttons
            ts = self.post(cid, M.fix_proposal_message(fix, proposal_id, f"*{ended}*" if ended else None))
            plan = M.fix_plan(fix)
            if plan["runnable"]:
                with self.lock:
                    late = None if ended else self.ended_channels.get(cid)  # ended while posting
                    self.proposals[proposal_id] = {"state": "ended" if ended or late else "pending", "channel": cid,
                                                   "ts": ts, "fix": fix, "plan": plan}
                if late:
                    self.update_quiet(cid, ts, M.fix_proposal_message(fix, proposal_id, f"*{late}*"))
            if ended or (plan["runnable"] and late):
                self.events.add(cid, "proposal_after_end", {"proposal_id": proposal_id})
            self.events.add(cid, "fix_proposed", {
                "proposal_id": proposal_id, "action": fix.get("action"),
                "target": plan["service"] or fix.get("target"), "params": plan["params"],
                "allowed": plan["runnable"], "message_ts": ts,
            })
            self.update(cid, status_ts, M.status_message("Investigation done. The root cause and the fix proposal are below."))
        except Exception as e:
            self.fail(cid, "I could not post the result.", str(e))

    def agent_turn(self, cid: str, turn: str, status_ts: str, input_obj: dict, name: str | None = None) -> dict | None:
        """Run one turn (through the channel queue), show progress in the status message.
        Returns the nucipal_result, or None after it posted an error.

        Spec 4.3.1: `agent_started` is logged when the `init` line of the `investigate`
        turn arrives (once per session: a retry after a rate limit has a new session).
        The `verify` turn logs nothing here."""
        state = {"logged": None, "last": 0.0}

        def log_start(session_id: str, key_source: str, container: str) -> None:
            if turn != "investigate" or state["logged"] == session_id:
                return
            state["logged"] = session_id
            self.sessions[cid] = session_id
            auth = "api_key" if key_source in ("ANTHROPIC_API_KEY", "apiKeyHelper") else "subscription"
            self.events.add(cid, "agent_started", {
                "session_id": session_id, "container": container,
                "host": socket.gethostname(), "auth": auth, "api_key_source": key_source,
            })

        def on_line(obj: dict, container: str) -> None:
            if obj.get("type") == "system" and obj.get("subtype") == "init" and obj.get("session_id"):
                log_start(obj["session_id"], str(obj.get("apiKeySource", "")), container)
            text = M.progress_from_line(obj)
            if text and time.time() - state["last"] >= STATUS_MIN_GAP:
                state["last"] = time.time()
                self.update(cid, status_ts, M.status_message(text))

        res = self.run_agent(cid, turn, lambda: input_obj, on_line, name=name)
        if not res.get("ok"):
            self.update_quiet(cid, status_ts, M.status_message(f"The agent turn `{turn}` failed."))
            self.fail(cid, f"The agent turn `{turn}` failed.", res.get("error", "unknown error"))
            return None
        return res

    def update_quiet(self, cid: str, ts: str, msg: tuple[str, list]) -> None:
        try:
            self.update(cid, ts, msg)
        except Exception as e:
            print(f"status update failed: {M.redact(e)}", flush=True)

    # ---------- points 6 to 8: the click ----------

    def on_judge_end(self, cid: str, reset: bool) -> None:
        """The judge incident of this channel ended (judge.py; `reset`: the demo system was
        reset). Its pending fix proposals stop: the buttons go, and a late click runs nothing."""
        text = M.RESET_TEXT if reset else M.ENDED_TEXT
        with self.lock:
            self.ended_channels[cid] = text
            stale = [(pid, p) for pid, p in self.proposals.items() if p["channel"] == cid and p["state"] == "pending"]
            for _, p in stale:
                p["state"] = "ended"
        for pid, p in stale:
            self.update_quiet(cid, p["ts"], M.fix_proposal_message(p["fix"], pid, f"*{text}*"))
        self.events.add(cid, "proposals_ended", {"reset": reset, "pending_proposals": len(stale)})

    def _ended_text(self, p: dict) -> str | None:
        """Call with self.lock held. The text when the proposal belongs to an ended judge
        incident (and marks it ended), else None."""
        text = self.ended_channels.get(p["channel"])
        if p["state"] == "ended" or (p["state"] == "pending" and text):
            p["state"] = "ended"
            return text or M.ENDED_TEXT
        return None

    def on_click(self, body: dict, approve: bool) -> None:
        """Runs in a thread after ack()."""
        action = (body.get("actions") or [{}])[0]
        proposal_id = action.get("value", "")
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_nucipal_click_source", "slack")
        with self.lock:
            p = self.proposals.get(proposal_id)
            ended = self._ended_text(p) if p else None
            if not ended and (not p or p["state"] != "pending"):
                print(f"click on proposal {proposal_id} ignored: not pending", flush=True)
                return
        if ended:
            return self.ended_click(p, proposal_id, user_id, approve, source, ended)
        try:
            user = self.client.users_info(user=user_id)["user"]
        except Exception as e:
            print(f"click ignored: users.info failed: {M.redact(e)}", flush=True)
            return
        if user.get("is_bot") or user_id == "USLACKBOT":
            print(f"click ignored: {user_id} is a bot", flush=True)
            return
        with self.lock:  # check again: a second click, or the end of a judge incident, may have come in
            ended = self._ended_text(p)
            if not ended and p["state"] != "pending":
                return
            if not ended:
                p["state"] = "approved" if approve else "denied"
        if ended:
            return self.ended_click(p, proposal_id, user_id, approve, source, ended)
        cid, ts, fix = p["channel"], p["ts"], p["fix"]
        word = "Approved" if approve else "Denied"
        decision = f"*{word} by <@{user_id}>*" + ("" if approve else ". No fix will run.")
        self.update_quiet(cid, ts, M.fix_proposal_message(fix, proposal_id, decision))
        if not approve:
            self.events.add(cid, "fix_denied", {"user_id": user_id, "proposal_id": proposal_id})
            return
        self.events.add(cid, "fix_approved", {
            "user_id": user_id, "user_name": user.get("real_name") or user.get("name", ""),
            "proposal_id": proposal_id, "click_source": source,
        })
        self.execute(cid, p, proposal_id, user_id)

    def ended_click(self, p: dict, proposal_id: str, user_id: str, approve: bool, source: str, text: str) -> None:
        """A click on a proposal of an ended judge incident: no fix runs; the buttons go away."""
        cid = p["channel"]
        self.events.add(cid, "fix_click_after_end", {"user_id": user_id, "proposal_id": proposal_id,
                                                     "approve": approve, "click_source": source})
        self.update_quiet(cid, p["ts"], M.fix_proposal_message(p["fix"], proposal_id, f"*{text}*"))
        try:
            self.reply(cid, p["ts"], M.ended_click_message(text))
        except Exception as e:
            print(f"could not post the ended reply: {M.redact(e)}", flush=True)

    # ---------- point 6: run the fix, then verify ----------

    def execute(self, cid: str, p: dict, proposal_id: str, user_id: str) -> None:
        """Run the approved fix: the path and the parameter come from the fixed table
        (messages.FIX_ACTIONS), never from free text of the agent."""
        fix, plan = p["fix"], p["plan"]
        req = urllib.request.Request(
            f"{ORDERS_SYNC_URL}/admin/fix/{plan['path']}", data=json.dumps(plan["params"]).encode(), method="POST",
            headers={"Content-Type": "application/json", "X-Approved-By": user_id, "X-Proposal-Id": proposal_id},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status = r.status
        except urllib.error.HTTPError as e:
            status = e.code
        except Exception as e:
            self.fail(cid, "The fix call did not reach orders-sync.", str(e))
            return
        executed_at = now_iso()
        self.events.add(cid, "fix_executed", {
            "action": plan["action"], "target": plan["service"], "params": plan["params"], "http_status": status,
            "proposal_id": proposal_id,
        })
        self.update_quiet(cid, p["ts"], M.fix_proposal_message(fix, proposal_id, f"*Approved by <@{user_id}>*. Fix ran."))
        try:
            status_ts = self.post(cid, M.fix_result_message(fix, status, user_id))
        except Exception as e:
            self.fail(cid, "I could not post the fix result.", str(e))
            return
        if not 200 <= status < 300:
            self.fail(cid, "The fix call failed.", f"HTTP status {status}")
            return
        with self.lock:
            p["state"] = "executed"

        # Spec 4.3.1: agent_resumed once, at the start of the verify turn.
        session_id = self.sessions.get(cid, "")
        verify_name = self.next_container(cid, "verify")
        self.events.add(cid, "agent_resumed", {
            "session_id": session_id, "container": verify_name, "host": socket.gethostname(),
        })
        res = self.agent_turn(cid, "verify", status_ts, {
            "incident_id": cid, "session_id": session_id,
            "fix": {"action": plan["action"], "params": plan["params"], "target": plan["service"],
                    "executed_at": executed_at, "approved_by": user_id},
        }, name=verify_name)
        if res is None:
            # The turn ended with an error (already logged). Still log the end once.
            self.events.add(cid, "agent_finished", {"session_id": session_id, "ok": False})
            return
        body = res.get("result") or {}
        try:
            rec_ts = self.post(cid, M.recovery_message(body))
            self.events.add(cid, "recovery_posted", {"message_ts": rec_ts, "result": body})
            self.update_quiet(cid, status_ts, M.fix_result_message(fix, status, user_id))
        except Exception as e:
            self.fail(cid, "I could not post the recovery message.", str(e))
        # Spec 4.3.1: agent_finished once, after the verify turn ended
        # (after recovery_posted, to keep the happy-path order).
        self.events.add(cid, "agent_finished", {"session_id": res.get("session_id", session_id), "ok": True})
        # Feature B: after "Recovered", the runbook turn drafts a runbook for a person to approve.
        if body.get("recovered"):
            self.runbooks.draft(cid, fix, user_id)

    # ---------- questions in the channel (feature A) ----------

    def channel_name(self, cid: str) -> str:
        with self.lock:
            name = self.names.get(cid)
        if name is None:
            name = (self.client.conversations_info(channel=cid).get("channel") or {}).get("name") or ""
            with self.lock:
                self.names[cid] = name
        return name

    def question_text(self, text: str) -> str:
        """The question without the mention of the bot, with Slack's escapes undone."""
        text = re.sub(rf"<@{re.escape(self.bot_user_id)}(\|[^>]*)?>", " ", text or "")
        text = text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        return M.redact(text.strip())[:MAX_QUESTION_CHARS]

    def reply(self, channel: str, thread_ts: str, msg: tuple[str, list]) -> str:
        text, blocks = M.redact_all(msg)
        return self.client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=text, blocks=blocks)["ts"]

    def on_mention(self, event: dict, source: str) -> None:
        """app_mention. Runs in Bolt's listener thread: it posts "Looking..." at once, in the
        thread of the question, and leaves the agent turn to a thread and the channel queue.

        A mention counts as handled only after its reply is posted. While it is being handled,
        the same mention again is ignored. When no reply could be posted, the same event
        can come again (the test hook) and gets a new try."""
        cid, ts, user = event.get("channel") or "", event.get("ts") or "", event.get("user") or ""
        if not cid or not ts:
            return
        if user == self.bot_user_id or (self.bot_id and event.get("bot_id") == self.bot_id):
            return  # our own message; mentions by people and by other bots are fine
        key = (cid, ts)
        with self.lock:
            if key in self.asked or key in self.asking:
                print(f"mention {cid}/{ts} ignored: already handled", flush=True)
                return
            self.asking.add(key)
        try:
            self._handle_mention(event, source, cid, ts, user)
        finally:
            with self.lock:
                self.asking.discard(key)

    def _handle_mention(self, event: dict, source: str, cid: str, ts: str, user: str) -> None:
        thread_ts = event.get("thread_ts") or ts
        try:
            name = self.channel_name(cid)
        except Exception as e:
            print(f"mention {cid}/{ts} not handled: conversations.info failed: {M.redact(e)}", flush=True)
            return
        if not name.startswith(PREFIX):
            try:
                self.reply(cid, thread_ts, M.ask_outside_message())
            except Exception as e:
                print(f"could not reply outside an incident channel: {M.redact(e)}", flush=True)
                return
            with self.lock:
                self.asked.add((cid, ts))
            self.events.add(cid, "ask_outside", {"ts": ts, "user": user, "source": source, "channel_name": name})
            return
        question = self.question_text(event.get("text", ""))
        try:
            reply_ts = self.reply(cid, thread_ts, M.ask_looking_message())
        except Exception as e:
            self.events.add(cid, "ask_failed", {"ts": ts, "error": f"could not post Looking...: {M.redact(e)}"[:500]})
            return
        with self.lock:
            self.asked.add((cid, ts))
        # Logged after the reply: restore() reads it as "handled".
        self.events.add(cid, "ask_received", {"ts": ts, "thread_ts": thread_ts, "user": user, "source": source,
                                              "question": question, "reply_ts": reply_ts})
        self.start(self.answer_question, cid, ts, reply_ts, question, user, time.time())

    def answer_question(self, cid: str, ts: str, reply_ts: str, question: str, user: str, t0: float) -> None:
        """Runs in its own thread. The `ask` turn waits in the channel queue, then the
        "Looking..." message is updated with the answer."""
        if not question:
            res = {"ok": False, "error": "empty question"}
            problem = "Ask me something after the mention, for example: why not just restart?"
        else:
            def make_input() -> dict | None:
                session_id = self.sessions.get(cid)
                if not session_id:
                    return None
                return {"incident_id": cid, "session_id": session_id, "question": question,
                        "asked_by": user, "asked_at": now_iso()}

            res = self.run_agent(cid, "ask", make_input, lambda obj, name: None, timeout=ASK_TIMEOUT)
            if res.get("skipped"):
                problem = ("I have no investigation in this channel to build on, so I cannot answer yet. "
                           "Ask again after the root cause is posted.")
            elif not res.get("ok"):
                problem = f"I could not answer. The agent turn failed: {str(res.get('error') or 'unknown error')[:300]}"
            else:
                problem = None
        if problem:
            self.update_quiet(cid, reply_ts, M.ask_problem_message(problem))
            self.events.add(cid, "ask_failed", {"ts": ts, "reply_ts": reply_ts,
                                                "error": M.redact(str(res.get("error") or ""))[:1000]})
            return
        body = res.get("result") or {}
        try:
            self.update(cid, reply_ts, M.ask_answer_message(body))
        except Exception as e:
            self.events.add(cid, "ask_failed", {"ts": ts, "reply_ts": reply_ts,
                                                "error": f"could not post the answer: {M.redact(e)}"[:500]})
            return
        self.events.add(cid, "ask_answered", {
            "ts": ts, "reply_ts": reply_ts, "session_id": res.get("session_id"),
            "seconds": round(time.time() - t0, 1), "result": body,
        })

    # ---------- preflight (spec 6, preflight step 3 and 4) ----------

    def run_preflight(self, cid: str, name: str) -> None:
        try:
            self.join(cid)
            ts = self.post(cid, M.preflight_message())
            self.events.add(cid, "preflight_posted", {"message_ts": ts})
        except Exception as e:
            self.fail(cid, "Preflight post failed.", str(e))

    def on_preflight_click(self, body: dict) -> None:
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id", "")
        ts = (body.get("container") or {}).get("message_ts", "")
        user_id = (body.get("user") or {}).get("id", "")
        safe = {k: v for k, v in body.items() if k not in ("token", "response_url", "trigger_id")}
        self.events.add(cid, "preflight_clicked", {"user_id": user_id, "payload": safe})
        self.update_quiet(cid, ts, (f"Preflight click by <@{user_id}>", [
            {"type": "section", "block_id": "nucipal_preflight",
             "text": {"type": "mrkdwn", "text": f"Preflight click received from <@{user_id}>."}}]))
