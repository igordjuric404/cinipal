"""Feature D2 test: the "Start a fake incident" button for the judges (docs/night-plan.md, D2). LOCKED.

    python judge_check.py --mode guards     # make e2e-judges      (replay agent, no Claude cost)
    python judge_check.py --mode leak       # make e2e-judges-real (one press with the real agent)

Short test timers, given to the connector at `up` and to this script with -e:
guards JUDGE_COOLDOWN_S=120, JUDGE_HANG_S=150, JUDGE_DAILY_CAP=2; leak mode the same
with JUDGE_HANG_S=600 (the real agent may need more than 150 s for its root cause).
The make targets wipe /data/judge-state.json in the connector volume before the run.
The cooldown is 120 s: Slack reads are 3 s apart, and check 5 plus the connector
restart of check 8 must both fit inside cooldown 1 (about 60 s together).

Contract the tests rely on:
- In #incidents the Cinipal bot keeps exactly one pinned message with block
  `fake_incident_start` and one button `start_fake_incident` (text holds "fake incident").
- While an incident runs, that message shows "Running" and the channel link
  (<#C...>) and has no `start_fake_incident` button.
- A press gets a thread reply under the start message. A start names the presser (<@U...>).
  Refusals say "One incident at a time", or "cooldown" / a number of seconds, or "daily".
- The cooldown starts when the incident ends (resolved, or the hang reset).
- The daily cap counts started incidents.
- The hang reset posts a message with "Reset after" in the incident channel, clears the
  fault, and the start message gets its button back.
- Idle means: the start message has the `start_fake_incident` button.
- Guards are saved in /data/judge-state.json, so a connector restart keeps them.

Guards mode checks, in this order: 1 2 3 4 5 8 6 7.
 1 one pinned start message from the bot (pins read with the stand-in token)
 2 a double press (both payloads built first, both threads released at once by a
   barrier): one fault of a table kind, one new channel, "Running" + channel link and
   no start button, exactly one start reply (names the presser) and exactly one
   "One incident at a time" reply, and the judge-visible text holds no kind or parameter
 3 a press during the run is refused ("One incident at a time"); no 2nd fault or channel
 4 Approve when a button is offered, else wait: the incident resolves (Approve or hang
   reset) and the start button comes back
 5 a press right after is refused with the cooldown; nothing starts
 8 restart the connector inside cooldown 1: still one pinned message; a press is refused
   by the cooldown (a "daily" refusal fails: only 1 of 2 incidents is used)
 6 after the cooldown a press starts incident 2; with no action the system resets itself
   after JUDGE_HANG_S: no fault, alert normal, "Reset after" posted, the button is back
 7 after the cooldown, the next press is refused by the daily cap
Leak mode checks: 1, the press, and
 9 kind and parameters of the active fault come from GET /admin/state (empty
   parameters fail); the verified investigate session's first user text holds neither;
   the agent containers pass lib/containers (and /kb is read-only); the results of
   cinipal-logs/cinipal-metrics calls, Loki (line, labels, metadata) and Prometheus
   (names, label values) in the run window state no answer.

Exit codes: 0 all passed, 1 a check failed, 2 the environment was not ready, 3 lock mismatch.

Expected first failure on today's code (feature D2 is not built): check 1 FAILS
(no pinned message with block fake_incident_start in #incidents). Before that, step 0
may stop with exit 2 when the connector does not get the JUDGE_* timers from compose.
"""
import argparse
import re
import sys
import threading
import time

from lib.lock import check_lock
from lib.config import env, load_dotenv
from lib import scen_helpers as H
from lib.dockerwatch import DockerWatch
from lib.incident import inject_click, prepare
from lib.inject import block_action, post_hook
from lib.report import FAIL, PASS, Report
from lib.scenarios import KINDS, banned_hits, channel_pattern, kind_id_hits
from lib.slack import buttons, find_by_block_id, message_text

HUB = "incidents"
LIMIT_CHANNEL = 150    # press -> new channel (alert fire up to 90 s + webhook)
LIMIT_ROOT_CAUSE = 300
SECONDS_RE = re.compile(r"\b(\d+)\s*(?:s|sec|secs|second|seconds)\b", re.I)


class EnvNotReady(Exception):
    pass


class CheckFailed(Exception):
    pass


class Judge:
    def __init__(self, mode: str):
        self.mode = mode
        self.report = Report(f"judges-{mode}")
        self.board = H.AlertBoard()
        self.cool = int(env("JUDGE_COOLDOWN_S", "120"))
        self.hang = int(env("JUDGE_HANG_S", "150"))
        self.cap = int(env("JUDGE_DAILY_CAP", "2"))
        self.failed = False
        self.ev: dict = {"mode": mode, "agent_mode": env("AGENT_MODE"),
                         "timers": {"cooldown": self.cool, "hang": self.hang, "cap": self.cap}, "presses": []}

    # ---------- recording ----------

    def check(self, n, name, ok, note="", seconds=None, limit=None, stop=False) -> bool:
        self.report.record(n, name, PASS if ok else FAIL, seconds, limit, note)
        if not ok:
            self.failed = True
            if stop:
                raise CheckFailed(note)
        return bool(ok)

    # ---------- reads ----------

    def faults(self) -> list[dict]:
        return H.active_faults(H.demo_state())

    def start_msg(self) -> dict:
        return (H.thread(self.reader, self.hub, self.start_ts) or [{}])[0]

    def bot_replies_since(self, t: float) -> list[dict]:
        msgs = H.thread(self.reader, self.hub, self.start_ts)[1:]
        return [m for m in msgs if m.get("user") == self.ctx.bot_user_id and float(m.get("ts", 0)) >= t - 2]

    def wait_reply(self, t: float, pattern: re.Pattern, timeout: float = 30):
        def look():
            for m in self.bot_replies_since(t):
                if pattern.search(H.unescape_slack(message_text(m))):
                    return m
            return None
        return H.wait_for(look, timeout, 3)

    def new_channels(self, since: float) -> list[dict]:
        return H.inc_channels_since(self.reader, since, creator=self.standin_bot)

    def start_button(self, msg: dict) -> dict | None:
        return next((b for b in buttons(msg) if b.get("action_id") == "start_fake_incident"), None)

    def running_text(self, msg: dict) -> str:
        return H.unescape_slack(message_text(msg))

    # ---------- actions ----------

    def user_name(self, user_id: str) -> str:
        if user_id not in self.user_names:
            self.user_names[user_id] = self.reader.user_info(user_id).get("name") or "judge"
        return self.user_names[user_id]

    def press_payload(self, user_id: str, msg: dict | None = None) -> dict:
        """The click payload, built before any timing matters (the name lookup is a Slack call)."""
        msg = msg or self.start_message
        btn = self.start_button(msg) or self.start_btn
        return block_action(msg, self.hub, "start_fake_incident", btn.get("value"), user_id, self.user_name(user_id),
                            team_id=self.ctx.team_id, channel_name=HUB)

    def send_press(self, payload: dict, user_id: str) -> int:
        t = time.time()
        status = post_hook(payload)
        self.ev["presses"].append({"t": t, "user": user_id, "status": status})
        return status

    def press(self, user_id: str, msg: dict | None = None) -> int:
        return self.send_press(self.press_payload(user_id, msg), user_id)

    # ---------- step 0 ----------

    def step0(self):
        try:
            self.ctx = prepare(require_hooks=True)
        except SystemExit as e:
            if e.code == 3:
                raise
            raise EnvNotReady(f"prepare() stopped with exit code {e.code}") from None
        except Exception as e:  # noqa: BLE001
            raise EnvNotReady(f"prepare(): {type(e).__name__}: {e}") from None
        self.reader = self.ctx.reader
        self.standin_bot = self.reader.call("auth.test").get("user_id")
        self.user_names: dict[str, str] = {}
        ids = H.compose_container_ids("connector")
        if len(ids) != 1:
            raise EnvNotReady(f"want one running connector container, found {len(ids)}")
        self.connector_id = ids[0]
        keys = (("JUDGE_COOLDOWN_S", self.cool), ("JUDGE_HANG_S", self.hang), ("JUDGE_DAILY_CAP", self.cap))
        got = {key: H.container_env_value(self.connector_id, key) for key, _ in keys}
        missing = [key for key, _ in keys if got[key] is None]
        if missing:
            raise EnvNotReady(f"the connector container lacks the JUDGE_* settings {missing} in its env: "
                              "connector/compose.yml must pass JUDGE_COOLDOWN_S, JUDGE_HANG_S and JUDGE_DAILY_CAP")
        for key, want in keys:
            if got[key] != str(want):
                raise EnvNotReady(f"the connector has {key}={got[key]!r}, the test uses {want}; "
                                  "pass the timers to `up` (see e2e/mk/tests-cd.mk)")
        want_mode = "replay" if self.mode == "guards" else "real"
        if env("AGENT_MODE") != want_mode:
            self.report.notes.append(f"AGENT_MODE is {env('AGENT_MODE')!r}; mode {self.mode} expects {want_mode!r}")
        self.hub = H.channel_id_by_name(self.reader, HUB)
        if not self.hub:
            raise EnvNotReady(f"no #{HUB} channel")
        humans = [u for u in H.human_users(self.reader) if u != self.ctx.human_id]
        self.j1 = self.ctx.human_id
        self.j2 = humans[0] if humans else self.ctx.human_id
        if self.j2 == self.j1:
            self.report.notes.append("only one person in the workspace: J2 is the same user as J1")
        if not self.board_calm(120):
            raise EnvNotReady(f"alerts are not calm after the reset: {self.board.samples[-1].get('states')}")

    def board_calm(self, timeout) -> bool:
        return bool(H.wait_for(lambda: all(s is not None and s not in ("firing", "pending")
                                           for s in self.board.read().values()), timeout, 3))

    # ---------- check 1 ----------

    def check1(self, label="1"):
        pinned, source = H.pinned_messages(self.reader, self.hub)
        mine = [m for m in find_by_block_id(pinned, "fake_incident_start") if m.get("user") == self.ctx.bot_user_id]
        problems = []
        if len(mine) != 1:
            problems.append(f"{len(mine)} pinned start messages from the bot (pins via {source}), want 1")
        else:
            m = mine[0]
            btns = buttons(m)
            if [b.get("action_id") for b in btns] != ["start_fake_incident"]:
                problems.append(f"buttons {[b.get('action_id') for b in btns]}, want exactly start_fake_incident")
            if "fake incident" not in message_text(m).lower():
                problems.append("the message does not say 'fake incident'")
        ok = self.check(label, "#incidents has exactly one pinned 'Start a fake incident' message from the bot",
                        not problems, "; ".join(problems) or f"pins via {source}", stop=True)
        old = getattr(self, "start_ts", None)
        self.start_ts = mine[0]["ts"]
        if old and old != self.start_ts:
            self.report.notes.append(f"the start message changed after the restart ({old} -> {self.start_ts})")
        self.start_message = self.start_msg()
        self.start_btn = self.start_button(self.start_message) or self.start_button(mine[0])
        return ok

    # ---------- check 2 (and the start for leak mode) ----------

    def start_incident(self, n, double: bool) -> dict:
        """Press (twice at the same moment, when double). Returns {kind, params, cid, name, t}."""
        before = {i.get("channel_id") for i in H.standin_incidents()}
        users = [self.j1, self.j2] if double else [self.j1]
        payloads = [self.press_payload(u) for u in users]   # names looked up before the clock starts
        statuses = [None] * len(users)
        gate = threading.Barrier(len(users))

        def fire(i):
            try:
                gate.wait(10)
            except threading.BrokenBarrierError:
                pass
            statuses[i] = self.send_press(payloads[i], users[i])

        t = time.time()
        threads = [threading.Thread(target=fire, args=(i,)) for i in range(len(users))]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
        problems = []
        if any(s is not None and (not isinstance(s, int) or s >= 300) for s in statuses):
            problems.append(f"the test hook gave {statuses}")
        H.wait_for(lambda: self.faults() or None, 15, 1)
        time.sleep(5)
        faults = self.faults()
        inc = {"t": t, "kind": None, "params": {}, "cid": None, "name": None}
        if len(faults) != 1 or faults[0].get("kind") not in KINDS:
            problems.append(f"active faults {faults}, want exactly one kind of the table")
        else:
            inc.update(kind=faults[0]["kind"], params=faults[0].get("params") or {})

        def look():
            for i in H.standin_incidents():
                if i.get("channel_id") not in before and (i.get("channel_name") or "").startswith("inc-"):
                    return i
            return None

        found = H.wait_for(look, LIMIT_CHANNEL, 2) if not problems else None
        if found:
            inc.update(cid=found["channel_id"], name=found.get("channel_name"))
            pattern = channel_pattern(KINDS[inc["kind"]].alert)
            if not pattern.match(inc["name"] or ""):
                problems.append(f"channel {inc['name']!r} does not match {pattern.pattern}")
            if self.reader.info(inc["cid"]).get("creator") != self.standin_bot:
                problems.append("the channel was not made by the incident tool")
            time.sleep(20)
            new = self.new_channels(t)
            if [c["id"] for c in new] != [inc["cid"]]:
                problems.append(f"new inc- channels since the press: {[c['name'] for c in new]}")
            if len(self.faults()) != 1:
                problems.append(f"active faults now {self.faults()}")
        elif not problems:
            problems.append(f"no new incident channel {LIMIT_CHANNEL} s after the press")
        self.ev.setdefault("incidents", []).append(inc)
        what = "A double press (both at the same moment) starts one fault and one channel" if double else \
            "A press starts one fault of the table and one channel"
        self.check(f"{n}a", what, not problems, "; ".join(problems) or f"{inc['kind']} in #{inc['name']}",
                   time.time() - t, None, stop=True)
        return inc

    def check2_rest(self, inc):
        cid, name = inc["cid"], inc["name"]

        def running():
            m = self.start_msg()
            txt = self.running_text(m)
            return ("running" in txt.lower() and (f"<#{cid}" in txt or (name and name in txt))
                    and not self.start_button(m)) and m

        m = H.wait_for(running, 60, 3)
        self.check("2b", "The start message shows Running and the channel, with no active button", bool(m),
                   "" if m else f"text: {self.running_text(self.start_msg())[:200]!r}")
        users = {self.j1, self.j2}
        busy = re.compile(r"one incident at a time", re.I)
        other_refusal = re.compile(r"cooldown|daily", re.I)

        def sort_replies():
            starts, refusals, rest = [], [], []
            for r in self.bot_replies_since(inc["t"]):
                txt = H.unescape_slack(message_text(r))
                if busy.search(txt):
                    refusals.append(r)
                elif any(f"<@{u}>" in txt for u in users) and not other_refusal.search(txt):
                    starts.append(r)
                else:
                    rest.append(r)
            return starts, refusals, rest

        H.wait_for(lambda: all(sort_replies()[:2]), 30, 3)
        time.sleep(6)   # a late third reply must also be seen
        starts, refusals, rest = sort_replies()
        problems = []
        if len(starts) != 1:
            problems.append(f"{len(starts)} start replies naming a presser, want 1")
        if len(refusals) != 1:
            problems.append(f"{len(refusals)} 'One incident at a time' replies, want 1")
        if rest:
            problems.append(f"other replies: {[H.unescape_slack(message_text(r))[:80] for r in rest]}")
        self.check("2c", "The double press gets exactly one start reply (names the presser) and exactly one "
                   "'One incident at a time' reply", not problems, "; ".join(problems))
        visible = self.running_text(self.start_msg()) + "\n" + "\n".join(
            H.unescape_slack(message_text(r)) for r in self.bot_replies_since(inc["t"]))
        leaks = kind_id_hits(visible) + [v for v in inc["params"].values() if v and str(v) in visible]
        self.check("2d", "The start message and its replies hold no kind and no parameter", not leaks,
                   f"found {leaks}" if leaks else "")

    # ---------- checks 3 to 8 ----------

    def check3(self, inc):
        t = time.time()
        status = self.press(self.j2)
        reply = self.wait_reply(t, re.compile(r"one incident at a time", re.I))
        problems = [] if reply else ["no 'One incident at a time' reply"]
        if not isinstance(status, int) or status >= 300:
            problems.append(f"the test hook gave {status!r}")
        faults = self.faults()
        if len(faults) != 1 or faults[0].get("kind") != inc["kind"] or (faults[0].get("params") or {}) != inc["params"]:
            problems.append(f"active faults {faults}")
        time.sleep(10)
        new = self.new_channels(inc["t"])
        if [c["id"] for c in new] != [inc["cid"]]:
            problems.append(f"new inc- channels: {[c['name'] for c in new]}")
        self.check(3, "A press during the run is refused: one incident at a time", not problems, "; ".join(problems),
                   time.time() - t)

    def check4(self, inc) -> tuple[float, float]:
        """Returns (end seen, start button back)."""
        cid = inc["cid"]
        deadline = inc["t"] + self.hang + 150
        clicked = None
        path = None
        while time.time() < deadline:
            if not clicked:
                for m in H.from_user(self.reader.history(cid), self.ctx.bot_user_id):
                    btn = next((b for b in buttons(m) if b.get("action_id") == "approve_fix"), None)
                    if btn:
                        clicked = {"t": time.time(), "status": inject_click(self.ctx, cid, m, "approve_fix", btn.get("value"))}
                        break
            i = next((x for x in H.standin_incidents() if x.get("channel_id") == cid), {})
            if i.get("resolved_at") and not self.faults():
                path = "resolved"
                break
            time.sleep(4)
        t_end = time.time()
        problems = []
        if not path:
            problems.append(f"not resolved {self.hang + 150} s after the press")
        if self.board.read().get(KINDS[inc["kind"]].alert) != "normal":
            problems.append(f"{KINDS[inc['kind']].alert} is not normal")
        audit = H.audit_list()
        msgs = H.from_user(self.reader.history(cid), self.ctx.bot_user_id)
        reset_msgs = [m for m in msgs if "reset after" in message_text(m).lower()]
        # The hang reset clears the audit list, so its message decides first.
        how = "hang reset" if reset_msgs else ("Approve fixed it" if audit else "unknown")
        if how == "unknown" and path:
            problems.append("resolved, but neither an audited Approve nor a 'Reset after' message")
        idle = H.wait_for(lambda: self.start_button(self.start_msg()) and time.time(), 30, 3)
        if not idle:
            problems.append("the start message has no start_fake_incident button 30 s after the end")
        self.ev["incident1_end"] = {"how": how, "clicked": clicked, "audit": audit}
        self.check(4, "The incident resolves (after Approve, or by the hang reset) and the start button is back",
                   not problems, "; ".join(problems) or how, t_end - inc["t"], self.hang + 150)
        return t_end, idle or time.time()

    def refused(self, n, name, t, pattern: re.Pattern, extra=None):
        status = self.press(self.j1)
        reply = self.wait_reply(t, pattern, 20)
        problems = []
        if not isinstance(status, int) or status >= 300:
            problems.append(f"the test hook gave {status!r}")
        if not reply:
            texts = [H.unescape_slack(message_text(r))[:120] for r in self.bot_replies_since(t)]
            problems.append(f"no matching refusal; bot replies: {texts}")
        elif extra:
            problems += extra(H.unescape_slack(message_text(reply)))
        time.sleep(5)
        if self.faults():
            problems.append(f"a fault started: {self.faults()}")
        if self.new_channels(t):
            problems.append(f"a channel opened: {[c['name'] for c in self.new_channels(t)]}")
        self.check(n, name, not problems, "; ".join(problems) or H.unescape_slack(message_text(reply))[:160],
                   time.time() - t)

    def check5(self):
        def seconds_ok(text):
            if re.search(r"one incident at a time", text, re.I):
                return ["the reply says one incident at a time: the end was not seen"]
            m = SECONDS_RE.search(text)
            if m and not 0 < int(m.group(1)) <= self.cool + 2:
                return [f"{m.group(1)} s left, but the cooldown is {self.cool} s"]
            return []
        self.refused(5, "A press right after the end is refused with the cooldown time left", time.time(),
                     re.compile(r"cooldown|\b\d+\s*(?:s|sec|secs|second|seconds)\b", re.I), seconds_ok)

    def check6(self, t_idle1) -> tuple[dict, float]:
        wait = t_idle1 + self.cool + 3 - time.time()
        if wait > 0:
            time.sleep(wait)
        inc = self.start_incident(6, double=False)
        cid = inc["cid"]
        alert = KINDS[inc["kind"]].alert
        deadline = inc["t"] + self.hang + 120
        state = {}

        def reset_done():
            msgs = H.from_user(self.reader.history(cid), self.ctx.bot_user_id)
            hit = [m for m in msgs if "reset after" in message_text(m).lower()]
            if not hit:
                state["why"] = "no 'Reset after' message yet"
                return None
            state["reset_ts"] = float(hit[0]["ts"])
            if self.faults():
                state["why"] = "a fault is still active"
                return None
            if self.board.read().get(alert) != "normal":
                state["why"] = f"{alert} is not normal"
                return None
            if not self.start_button(self.start_msg()):
                state["why"] = "the start button is not back"
                return None
            return time.time()

        done = H.wait_for(reset_done, deadline - time.time(), 6)
        problems = [] if done else [state.get("why", "no reset")]
        if state.get("reset_ts") and state["reset_ts"] < inc["t"] + self.hang - 5:
            problems.append(f"the reset came {state['reset_ts'] - inc['t']:.0f} s after the press, "
                            f"before the hang limit of {self.hang} s")
        self.check("6b", f"With no action, the system resets itself after {self.hang} s: no fault, alert normal, "
                   "'Reset after' posted, the button is back", not problems, "; ".join(problems),
                   (done or time.time()) - inc["t"], self.hang + 120)
        return inc, done or time.time()

    def check8(self, t_end1):
        """Inside cooldown 1 (only 1 of 2 incidents used): the refusal must be the cooldown."""
        t = time.time()
        res = H.docker("restart", self.connector_id, timeout=180)
        up = H.wait_for(H.connector_connected, 120, 2) if res.returncode == 0 else None
        if not self.check("8a", "The connector restarts and its Socket Mode connection is back", bool(up),
                          "" if up else f"docker restart rc={res.returncode}", time.time() - t, 120):
            return
        self.check1("8b")
        left = t_end1 + self.cool - time.time()

        def cooldown_only(text):
            problems = []
            if re.search(r"daily", text, re.I):
                problems.append("the refusal names the daily cap, but only 1 incident of 2 is used: "
                                "the cooldown was lost in the restart")
            if re.search(r"one incident at a time", text, re.I):
                problems.append("the refusal says one incident at a time: the end was lost in the restart")
            if left < 8:
                problems.append(f"the press came only {left:.0f} s before the cooldown ends; too late to judge")
            return problems
        self.refused("8c", "After the restart inside cooldown 1, a press is refused by the cooldown "
                     "(guards saved on disk)", time.time(),
                     re.compile(r"cooldown|daily|one incident|\b\d+\s*(?:s|sec|secs|second|seconds)\b", re.I),
                     cooldown_only)

    def check7(self, t_end2):
        wait = t_end2 + self.cool + 3 - time.time()
        if wait > 0:
            time.sleep(wait)
        self.refused(7, f"After the cooldown, the next press is refused by the daily cap of {self.cap}",
                     time.time(), re.compile(r"daily", re.I))

    # ---------- check 9 (leak mode) ----------

    def check9(self, inc, watch):
        cid = inc["cid"]
        rc = H.wait_for(lambda: next(iter(find_by_block_id(
            H.from_user(self.reader.history(cid), self.ctx.bot_user_id), "cinipal_root_cause")), None), LIMIT_ROOT_CAUSE, 4)
        t_scan = time.time()
        problems = [] if rc else [f"no root cause message in {LIMIT_ROOT_CAUSE} s"]
        # The answer comes from the demo app's own state, read when the press started the fault.
        values = [str(v) for v in (inc.get("params") or {}).values() if v]
        if not inc.get("kind"):
            problems.append("no active fault kind in GET /admin/state")
        if not values:
            problems.append(f"GET /admin/state shows no parameters for {inc.get('kind')!r}: nothing to check against")
        try:
            proof, sid = H.session_proof(watch, cid)
        except Exception as e:  # noqa: BLE001
            proof, sid = None, None
            problems.append(f"session read failed: {type(e).__name__}: {e}")
        inv = proof.investigate if proof else None
        if proof and inv is None:
            problems.append("no verified investigate session: " + "; ".join(proof.notes)[:500])
        if inv is not None:
            first = inv.first_user_text() or ""
            if not first.strip():
                problems.append("the investigate session has no readable first user text")
            leaks = ([inc["kind"]] if inc["kind"] and inc["kind"] in first else []) + kind_id_hits(first) + \
                [v for v in values if v in first]
            if leaks:
                problems.append(f"the agent input holds {sorted(set(leaks))}")
        if proof:
            for s in proof.good:
                for c in H.logs_metrics_calls(s):
                    hits = banned_hits(str(c.get("result") or ""))
                    if hits:
                        problems.append(f"a cinipal-logs/cinipal-metrics result states the answer: {hits}")
                        break
            for s in proof.all:
                for c in s.tool_calls():
                    if "/admin/" in str(c.get("input")):
                        problems.append(f"a tool call touches /admin/: {str(c.get('input'))[:120]}")
        try:
            problems += H.agent_problems(watch, cid, ("investigate",))
        except Exception as e:  # noqa: BLE001
            problems.append(f"container check failed: {type(e).__name__}: {e}")
        try:
            lines = H.loki_lines(inc["t"] - 2, t_scan)
            problems += [f"loki: {x}" for x in H.loki_leaks(lines)[:3]]
            series = H.prom_series(inc["t"] - 2, t_scan)
            problems += [f"prometheus: {x}" for x in H.prom_leaks(series)[:3]]
        except Exception as e:  # noqa: BLE001
            problems.append(f"Loki or Prometheus read failed: {type(e).__name__}: {e}")
        self.ev["leak"] = {"incident": inc, "investigate_session_id": sid,
                           "sessions": proof.summary() if proof else None, "containers": watch.containers(cid)}
        self.check(9, "Leak check: the verified agent input, tool results, logs and metrics hold neither the kind "
                   "nor any parameter of the fault; the agent containers are real and locked down",
                   not problems, "; ".join(problems)[:900] or f"kind {inc['kind']}, {len(values)} parameter values")

    # ---------- run ----------

    def run(self) -> int:
        code, outcome = 0, "pass"
        watch = None
        try:
            self.step0()
            if self.mode == "leak":
                watch = DockerWatch()
                watch.start()
                self.check1()
                inc = self.start_incident(2, double=False)
                self.check9(inc, watch)
            else:
                self.check1()
                inc = self.start_incident(2, double=True)
                self.check2_rest(inc)
                self.check3(inc)
                t_end1, t_idle1 = self.check4(inc)
                self.check5()
                self.check8(t_end1)
                inc2, t_end2 = self.check6(t_idle1)
                self.check7(t_end2)
            if self.failed:
                code, outcome = 1, "fail"
        except EnvNotReady as e:
            print(f"ENVIRONMENT NOT READY: {e}", flush=True)
            self.report.notes.append(f"environment not ready: {e}")
            code, outcome = 2, "environment not ready"
        except CheckFailed:
            code, outcome = 1, "fail"
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001 - a crash is a failed check
            self.report.record("x", "test crashed", FAIL, note=f"{type(e).__name__}: {e}")
            code, outcome = 1, "fail"
        finally:
            if watch:
                watch.stop()
            try:
                H.reset()
            except Exception:  # noqa: BLE001
                pass
            if self.mode == "guards":
                self.report.notes.append("The connector's judge state now has the daily cap used up. "
                                         "Wipe /data/judge-state.json and restart with the normal timers before a demo.")
            self.report.write({"judge-evidence.json": self.ev, "alert-states.json": self.board.samples}, outcome)
        if code == 0:
            print("ALL JUDGE CHECKS PASSED", flush=True)
        return code


def main() -> int:
    H.lock_env_with_urls()
    check_lock()
    load_dotenv()
    parser = argparse.ArgumentParser(description="Feature D2: the judge button")
    parser.add_argument("--mode", choices=["guards", "leak"], required=True)
    args = parser.parse_args()
    return Judge(args.mode).run()


if __name__ == "__main__":
    sys.exit(main())
