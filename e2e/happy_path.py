"""The happy-path test of spec section 6.

    python happy_path.py --agent real|replay --click inject|wait

Exit codes: 0 all checks passed, 1 a check failed, 2 the environment was not ready.
Written from docs/build-spec.md only.
"""
import argparse
import copy
import json
import re
import sys
import time

from lib.config import ALERT_NAME, FIXTURE_CLICK, env, has_token_text, load_dotenv, service_urls
from lib.diagnosis import check_evidence, check_root_cause
from lib.grafana import AlertWatch
from lib.report import FAIL, PASS, SKIPPED, Report, poll
from lib.services import HAPPY_ORDER, Events, find_investigate_result, get_json, healthy, post, to_epoch
from lib.slack import GuardError, SlackReader, buttons, find_by_block_id, guard, message_text, owner_user_id

CLICK_WAIT_SECONDS = 15 * 60


class EnvNotReady(Exception):
    pass


class CheckFailed(Exception):
    pass


def since(t_ref: float, t_done: float) -> float:
    return max(0.0, t_done - t_ref)


class HappyPath:
    def __init__(self, agent: str, click: str):
        self.agent, self.click = agent, click
        self.urls = service_urls()
        self.report = Report(f"{agent}-{click}")
        self.alert = AlertWatch(self.urls["grafana"], ALERT_NAME)
        self.events = Events(self.urls["connector"])
        self.prefix = env("INCIDENT_CHANNEL_PREFIX", "inc-")
        self.reader: SlackReader | None = None
        self.channel: str | None = None
        self.channel_name: str | None = None
        self.messages: list[dict] = []
        self.agent_result: dict = {}
        self.t: dict[str, float] = {}

    # ---------- helpers ----------

    def ok(self, n, name, seconds, limit, note=""):
        self.report.record(n, name, PASS, seconds, limit, note)

    def fail(self, n, name, seconds, limit, note):
        self.report.record(n, name, FAIL, seconds, limit, note)
        raise CheckFailed(note)

    def from_bot(self, msg: dict, auth: dict) -> bool:
        return msg.get("user") == auth["user_id"] or (auth.get("bot_id") and msg.get("bot_id") == auth["bot_id"])

    def read_history(self) -> list[dict]:
        self.messages = self.reader.history(self.channel)
        return self.messages

    # ---------- step 0 ----------

    def step0(self):
        print("Step 0: clean start", flush=True)
        if not self.urls["loki"] or not self.urls["prom"]:
            raise EnvNotReady("LOKI_URL and PROM_URL must be set (see demo/README.md)")
        for key in ("SLACK_TEAM_DOMAIN", "SLACK_BOT_TOKEN", "STANDIN_SLACK_BOT_TOKEN"):
            if not env(key):
                raise EnvNotReady(f"{key} is empty")
        if env("AGENT_MODE", "real") != self.agent:
            self.report.notes.append(f"AGENT_MODE in this env is {env('AGENT_MODE')!r} but --agent is {self.agent!r}; "
                                     "make sure the connector runs with the same mode")
            print(f"  warning: {self.report.notes[-1]}", flush=True)
        if self.click == "inject" and env("E2E_TEST_HOOKS") != "1":
            raise EnvNotReady("--click inject needs E2E_TEST_HOOKS=1")

        for name, path in (("orders_sync", "/healthz"), ("standin", "/healthz"), ("grafana", "/api/health")):
            good, why = healthy(self.urls[name] + path)
            if not good:
                raise EnvNotReady(f"{name} not healthy at {self.urls[name]}{path}: {why}")
        try:
            health = get_json(self.urls["connector"] + "/healthz")
        except Exception as e:  # noqa: BLE001
            raise EnvNotReady(f"connector not healthy: {type(e).__name__}") from None
        if health.get("socket_mode") != "connected":
            raise EnvNotReady(f"connector socket_mode is {health.get('socket_mode')!r}, want 'connected'")

        # Hard rule 2: auth.test and the domain guard before any other Slack call.
        try:
            self.nucipal = guard(env("SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
            self.standin = guard(env("STANDIN_SLACK_BOT_TOKEN"), env("SLACK_TEAM_DOMAIN"))
        except GuardError as e:
            raise EnvNotReady(f"Slack guard: {e}") from None
        if health.get("bot_user_id") and health["bot_user_id"] != self.nucipal["user_id"]:
            raise EnvNotReady("connector bot_user_id differs from the SLACK_BOT_TOKEN bot user")
        self.reader = SlackReader(env("STANDIN_SLACK_BOT_TOKEN"))
        print(f"  Slack guard ok: {self.standin['url']}", flush=True)

        resp = post(self.urls["orders_sync"] + "/admin/reset")
        if resp.status_code >= 300:
            raise EnvNotReady(f"POST /admin/reset gave HTTP {resp.status_code}")
        resp = post(self.urls["standin"] + "/archive-old", timeout=60)
        if resp.status_code >= 300:
            raise EnvNotReady(f"POST /archive-old gave HTTP {resp.status_code}")
        state = poll(time.time() + 120, lambda: self.alert.state() == "normal", every=3)
        if not state:
            raise EnvNotReady(f"alert {ALERT_NAME} is not normal after reset (last state {self.alert.samples[-1].get('state')!r})")

        self.incidents_before = {i.get("channel_id") for i in get_json(self.urls["standin"] + "/incidents")}
        if self.click == "inject":
            self.click_user = env("SLACK_HUMAN_USER_ID") or owner_user_id(self.reader)
            if not self.click_user:
                raise EnvNotReady("no SLACK_HUMAN_USER_ID and no workspace owner found")
        print("  Step 0 done: services healthy, reset done, alert normal", flush=True)

    # ---------- step 1 and the 12 checks ----------

    def step1(self):
        self.t["fault"] = time.time()
        resp = post(self.urls["orders_sync"] + "/admin/fault/nightly-price-import")
        if resp.status_code >= 300:
            raise EnvNotReady(f"POST /admin/fault/nightly-price-import gave HTTP {resp.status_code}")
        print("Step 1: fault started. The test now only reads until the click.", flush=True)

    def check1(self):
        name, limit = "Alert StalePrices is firing in Grafana", 90
        done = poll(self.t["fault"] + limit, lambda: self.alert.state() == "firing" and time.time())
        if not done:
            self.fail(1, name, since(self.t["fault"], time.time()), limit, f"last state {self.alert.samples[-1].get('state')!r}")
        self.t[1] = done
        self.ok(1, name, since(self.t["fault"], done), limit)

    def check2(self):
        name, limit = "New public inc- channel by the incident tool, with the alert message", 30
        state = {"note": "no new incident in the stand-in list"}

        def look():
            if not self.channel:
                for inc in get_json(self.urls["standin"] + "/incidents"):
                    if inc.get("channel_id") not in self.incidents_before and (inc.get("channel_name") or "").startswith(self.prefix):
                        self.channel, self.channel_name = inc["channel_id"], inc["channel_name"]
                if not self.channel:
                    return None
            info = self.reader.info(self.channel)
            if info.get("is_private") or not info.get("is_channel"):
                state["note"] = "channel is not a public channel"
                return None
            if info.get("creator") != self.standin["user_id"]:
                state["note"] = f"creator {info.get('creator')} is not the incident tool bot"
                return None
            alerts = [m for m in find_by_block_id(self.read_history(), "incident_alert") if self.from_bot(m, self.standin)]
            if not alerts:
                state["note"] = "no incident_alert message from the incident tool yet"
                return None
            return time.time()

        done = poll(self.t[1] + limit, look, every=1)
        if not done:
            self.fail(2, name, since(self.t[1], time.time()), limit, state["note"])
        self.t[2] = done
        self.ok(2, name, since(self.t[1], done), limit, f"#{self.channel_name} ({self.channel})")

    def check3(self):
        name, limit = "Nucipal bot is a member of the channel", 15
        done = poll(self.t[2] + limit, lambda: self.nucipal["user_id"] in self.reader.members(self.channel) and time.time(), every=1)
        if not done:
            self.fail(3, name, since(self.t[2], time.time()), limit, "bot not in conversations.members")
        self.t[3] = done
        self.ok(3, name, since(self.t[2], done), limit)

    def check4(self):
        name, limit = "Session started by itself (agent_started, auth subscription)", 30
        state = {"note": "no agent_started event"}

        def look():
            ev = self.events.first(self.channel, "agent_started")
            if not ev:
                return None
            data = ev.get("data") or {}
            if not data.get("session_id") or not data.get("container") or data.get("auth") != "subscription":
                state["note"] = f"agent_started data incomplete: keys={sorted(data)} auth={data.get('auth')!r}"
                return None
            return to_epoch(ev.get("ts")) or time.time()

        done = poll(self.t[3] + limit, look)
        if not done:
            self.fail(4, name, since(self.t[3], time.time()), limit, state["note"])
        self.t[4] = max(done, self.t[3])
        self.ok(4, name, since(self.t[3], done), limit)

    def check5(self):
        name, limit = "Bot posted the root cause in Slack", 240
        found = poll(self.t[2] + limit, lambda: [m for m in find_by_block_id(self.read_history(), "nucipal_root_cause")
                                                 if self.from_bot(m, self.nucipal)])
        if not found:
            self.fail(5, name, since(self.t[2], time.time()), limit, "no nucipal_root_cause message from the bot")
        self.root_msg = found[0]
        self.t[5] = float(self.root_msg["ts"])
        measured = since(self.t[2], self.t[5])
        if measured > limit:
            self.fail(5, name, measured, limit, "posted after the limit")
        self.ok(5, name, measured, limit)

    def checks6and7(self):
        n6, n7 = "Root cause is right (price-cache, trigger price-import)", "Evidence log excerpts exist in Loki for this run"
        if self.agent == "replay":
            self.report.record(6, n6, SKIPPED, note="--agent replay")
            self.report.record(7, n7, SKIPPED, note="--agent replay")
            return
        t_start = time.time()

        def look():
            hit = find_investigate_result(self.events.fetch(self.channel))
            if not hit:
                payload = (self.root_msg.get("metadata") or {}).get("event_payload")
                hit = payload if isinstance(payload, dict) and isinstance(payload.get("root_cause"), dict) else None
            return hit

        result = poll(t_start + 15, look)
        self.agent_result["investigate"] = result
        good, note = check_root_cause(result)
        if not result:
            note += " (looked in the event log data and the root cause message metadata)"
        if not good:
            self.fail(6, n6, None, None, note)
        self.ok(6, n6, None, None, note)
        good, note, details = check_evidence(result, self.urls["loki"], self.t["fault"] - 5, time.time() + 5)
        self.agent_result["evidence_check"] = details
        if not good:
            self.fail(7, n7, None, None, note)
        self.ok(7, n7, None, None, note)

    def check8(self):
        name, limit = "Fix proposal with Approve and Deny, rebuild_price_cache on orders-sync", 60
        state = {"note": "no nucipal_fix_proposal message from the bot"}

        def look():
            msgs = [m for m in find_by_block_id(self.read_history(), "nucipal_fix_proposal")
                    if self.from_bot(m, self.nucipal) and float(m["ts"]) > self.t[5]]
            if not msgs:
                return None
            msg = msgs[0]
            btns = buttons(msg)
            ids = sorted(b.get("action_id") for b in btns)
            if len(btns) != 2 or ids != ["approve_fix", "deny_fix"]:
                state["note"] = f"buttons are {ids}, want exactly approve_fix and deny_fix"
                return None
            labels = {b["action_id"]: ((b.get("text") or {}).get("text") or "").lower() for b in btns}
            if "approve" not in labels["approve_fix"] or "deny" not in labels["deny_fix"]:
                state["note"] = f"button labels are {labels}"
                return None
            values = {b.get("value") for b in btns}
            if len(values) != 1 or not next(iter(values)):
                state["note"] = f"button values differ or are empty: {values}"
                return None
            ev = self.events.first(self.channel, "fix_proposed")
            data = (ev or {}).get("data") or {}
            if data.get("action") or data.get("target"):
                action, target = data.get("action"), data.get("target")
            else:
                text = message_text(msg)
                action = "rebuild_price_cache" if "rebuild_price_cache" in text else None
                target = "orders-sync" if "orders-sync" in text else None
            if action != "rebuild_price_cache" or target != "orders-sync":
                state["note"] = f"action={action!r} target={target!r}"
                return None
            return msg

        msg = poll(self.t[5] + limit, look, every=1)
        if not msg:
            self.fail(8, name, since(self.t[5], time.time()), limit, state["note"])
        self.fix_msg = msg
        self.proposal_id = buttons(msg)[0]["value"]
        self.t[8] = float(msg["ts"])
        measured = since(self.t[5], self.t[8])
        if measured > limit:
            self.fail(8, name, measured, limit, "posted after the limit")
        self.ok(8, name, measured, limit, f"proposal {self.proposal_id}")

    def check9(self):
        name = "Nothing written before the click (audit empty, alert firing)"
        t = time.time()
        audit = get_json(self.urls["orders_sync"] + "/admin/audit")
        state = self.alert.state()
        if audit != [] or state != "firing":
            self.fail(9, name, None, None, f"audit has {len(audit) if isinstance(audit, list) else audit!r} entries, alert {state!r}")
        self.ok(9, name, since(self.t[8], t), None, "at check 8")

    # ---------- the click ----------

    def build_click(self) -> dict:
        approve = next(b for b in buttons(self.fix_msg) if b.get("action_id") == "approve_fix")
        user = self.reader.user_info(self.click_user)
        user_name = user.get("name") or "ana"
        base = json.loads(FIXTURE_CLICK.read_text()) if FIXTURE_CLICK.is_file() else {}
        payload = copy.deepcopy(base)
        team_id = self.standin["team_id"]
        message = {k: v for k, v in self.fix_msg.items()}
        payload.update({
            "type": "block_actions",
            "team": {**(base.get("team") or {}), "id": team_id, "domain": env("SLACK_TEAM_DOMAIN")},
            "user": {**(base.get("user") or {}), "id": self.click_user, "username": user_name,
                     "name": user_name, "team_id": team_id},
            "api_app_id": message.get("app_id") or (message.get("bot_profile") or {}).get("app_id") or base.get("api_app_id"),
            "token": "e2e-test-hook",
            "trigger_id": base.get("trigger_id") or "0000000000.0000000000.e2e",
            "response_url": "https://hooks.slack.com/actions/e2e-unused",
            "container": {"type": "message", "message_ts": self.fix_msg["ts"], "channel_id": self.channel, "is_ephemeral": False},
            "channel": {"id": self.channel, "name": self.channel_name},
            "message": message,
            "actions": [{
                "type": "button", "action_id": "approve_fix", "block_id": approve["_block_id"],
                "value": approve.get("value"), "action_ts": f"{time.time():.6f}",
                "text": approve.get("text") or {"type": "plain_text", "text": "Approve"},
            }],
            "state": {"values": {}},
        })
        return payload

    def do_click(self):
        if self.click == "inject":
            payload = self.build_click()
            self.t["click"] = time.time()
            resp = post(self.urls["connector"] + "/test/slack-action", json=payload)
            print(f"Click injected as {self.click_user}: HTTP {resp.status_code}", flush=True)
            if resp.status_code >= 300:
                self.fail(10, "Click accepted by the connector test hook", None, None, f"HTTP {resp.status_code}")
            return
        team_id = self.standin["team_id"]
        print(f"Please click Approve in Slack: https://app.slack.com/client/{team_id}/{self.channel}", flush=True)
        print(f"Waiting up to {CLICK_WAIT_SECONDS // 60} minutes.", flush=True)
        ev = poll(time.time() + CLICK_WAIT_SECONDS, lambda: self.events.first(self.channel, "fix_approved"), every=3)
        if not ev:
            self.fail(10, "A person clicked Approve", None, CLICK_WAIT_SECONDS, "no fix_approved event")
        self.click_user = (ev.get("data") or {}).get("user_id")
        self.t["click"] = to_epoch(ev.get("ts")) or time.time()

    def check10(self):
        name, limit = "After the click: buttons gone, clicker named, exactly one audited fix", 15
        state = {"note": ""}
        want_source = "test-hook" if self.click == "inject" else "slack"

        def look():
            msg = next((m for m in self.read_history() if m.get("ts") == self.fix_msg["ts"]), None)
            if not msg:
                state["note"] = "fix proposal message not found"
                return None
            if buttons(msg):
                state["note"] = "buttons still there"
                return None
            if f"<@{self.click_user}>" not in message_text(msg):
                state["note"] = f"message does not name <@{self.click_user}>"
                return None
            audit = get_json(self.urls["orders_sync"] + "/admin/audit")
            if len(audit) != 1:
                state["note"] = f"audit has {len(audit)} entries, want 1"
                return None
            entry = audit[0]
            if entry.get("approved_by") != self.click_user or entry.get("proposal_id") != self.proposal_id:
                state["note"] = f"audit entry approved_by={entry.get('approved_by')!r} proposal_id={entry.get('proposal_id')!r}"
                return None
            ev = self.events.first(self.channel, "fix_approved")
            source = ((ev or {}).get("data") or {}).get("click_source")
            if source != want_source:
                state["note"] = f"fix_approved click_source={source!r}, want {want_source!r}"
                return None
            return {"done": time.time(), "audit_ts": to_epoch(entry.get("ts"))}

        hit = poll(self.t["click"] + limit, look, every=1)
        if not hit:
            self.fail(10, name, since(self.t["click"], time.time()), limit, state["note"])
        self.t["fix"] = hit["audit_ts"] or hit["done"]
        self.ok(10, name, since(self.t["click"], hit["done"]), limit, f"approved by {self.click_user}")

    def check11(self):
        name, limit = "Alert back to normal in Grafana", 120
        done = poll(self.t["fix"] + limit, lambda: self.alert.state() == "normal" and time.time(), every=3)
        if not done:
            self.fail(11, name, since(self.t["fix"], time.time()), limit, f"last state {self.alert.samples[-1].get('state')!r}")
        self.ok(11, name, since(self.t["fix"], done), limit)

    def check12(self):
        name, limit = "Incident resolved, recovery posted, no error event, no token text", 180
        state = {"note": ""}

        def look():
            msgs = self.read_history()
            if has_token_text(json.dumps(msgs)):
                return "token"
            events = self.events.fetch(self.channel)
            if any(e.get("type") == "error" for e in events):
                return "error"
            if not [m for m in find_by_block_id(msgs, "incident_resolved") if self.from_bot(m, self.standin)]:
                state["note"] = "no incident_resolved message from the incident tool"
                return None
            topic = (self.reader.info(self.channel).get("topic") or {}).get("value") or ""
            if "Status: resolved" not in topic:
                state["note"] = f"topic is {topic!r}"
                return None
            rec = [m for m in find_by_block_id(msgs, "nucipal_recovery") if self.from_bot(m, self.nucipal)]
            if not rec:
                state["note"] = "no nucipal_recovery message from the bot"
                return None
            numbers = re.findall(r"\d+(?:\.\d+)?", message_text(rec[0]))
            if len(numbers) < 2:
                state["note"] = "recovery message does not show a metric before and after"
                return None
            types = [e.get("type") for e in events]
            missing = [t for t in HAPPY_ORDER if t not in types]
            if missing:
                state["note"] = f"events missing: {missing}"
                return None
            firsts = [types.index(t) for t in HAPPY_ORDER]
            if firsts != sorted(firsts):
                state["note"] = f"events out of happy-path order: {types}"
                return None
            return time.time()

        done = poll(self.t["fix"] + limit, look, every=1)
        if done == "token":
            self.fail(12, name, None, limit, "token text found in a Slack message")
        if done == "error":
            self.fail(12, name, None, limit, "an error event is in the event log")
        if not done:
            self.fail(12, name, since(self.t["fix"], time.time()), limit, state["note"])
        self.ok(12, name, since(self.t["fix"], done), limit)

    # ---------- run ----------

    def collect(self, outcome: str):
        events = []
        if self.channel:
            try:
                events = self.events.fetch(self.channel)
            except Exception as e:  # noqa: BLE001
                self.report.notes.append(f"could not read events at the end: {e}")
            if self.reader:
                try:
                    self.read_history()
                except Exception as e:  # noqa: BLE001
                    self.report.notes.append(f"could not read Slack at the end: {e}")
        if "investigate" not in self.agent_result:
            self.agent_result["investigate"] = find_investigate_result(events)
        self.agent_result["verify"] = next((e.get("data") for e in events
                                            if e.get("type") in ("recovery_posted", "agent_finished")), None)
        self.report.write({
            "slack-messages.json": {"channel": self.channel, "channel_name": self.channel_name, "messages": self.messages},
            "events.json": events,
            "agent-result.json": self.agent_result,
            "alert-states.json": self.alert.samples,
        }, outcome)

    def run(self) -> int:
        try:
            self.step0()
            self.step1()
        except EnvNotReady as e:
            print(f"ENVIRONMENT NOT READY: {e}", flush=True)
            self.report.notes.append(f"environment not ready: {e}")
            self.collect("environment not ready")
            return 2
        except Exception as e:  # noqa: BLE001
            print(f"ENVIRONMENT NOT READY: {type(e).__name__}: {e}", flush=True)
            self.report.notes.append(f"environment not ready: {type(e).__name__}: {e}")
            self.collect("environment not ready")
            return 2
        try:
            for step in (self.check1, self.check2, self.check3, self.check4, self.check5, self.checks6and7,
                         self.check8, self.check9, self.do_click, self.check10, self.check11, self.check12):
                step()
        except CheckFailed:
            self.collect("fail")
            return 1
        except Exception as e:  # noqa: BLE001 - a crash in a check is a failed check
            n = len(self.report.checks) + 1
            self.report.record(n, "check crashed", FAIL, note=f"{type(e).__name__}: {e}")
            self.collect("fail")
            return 1
        self.collect("pass")
        print("ALL CHECKS PASSED", flush=True)
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Nucipal happy-path test (spec section 6)")
    parser.add_argument("--agent", choices=["real", "replay"], required=True)
    parser.add_argument("--click", choices=["inject", "wait"], required=True)
    args = parser.parse_args()
    load_dotenv()
    return HappyPath(args.agent, args.click).run()


if __name__ == "__main__":
    sys.exit(main())
