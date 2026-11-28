"""The incident flow (spec 4.3, points 1 to 9). Slow work runs in threads."""

import os
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from slack_sdk import WebClient

from . import messages as M
from .agent import container_name, run_turn
from .eventlog import EventLog

PREFIX = os.environ.get("INCIDENT_CHANNEL_PREFIX", "inc-")
ORDERS_SYNC_URL = os.environ.get("ORDERS_SYNC_URL", "http://orders-sync:8080")
ALERT_WAIT_SECONDS = 20
STATUS_MIN_GAP = 2.0  # seconds between two status updates
SKIP_SUBTYPES = {"channel_join", "channel_topic", "channel_purpose", "channel_name"}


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

    # ---------- helpers ----------

    def post(self, channel: str, msg: tuple[str, list]) -> str:
        text, blocks = msg
        return self.client.chat_postMessage(channel=channel, text=text, blocks=blocks)["ts"]

    def update(self, channel: str, ts: str, msg: tuple[str, list]) -> None:
        text, blocks = msg
        self.client.chat_update(channel=channel, ts=ts, text=text, blocks=blocks)

    def fail(self, channel: str, what: str, detail: str) -> None:
        self.events.add(channel, "error", {"what": what, "detail": M.redact(detail)[:1000]})
        try:
            self.post(channel, M.error_message(what, detail))
        except Exception as e:
            print(f"could not post error message: {M.redact(e)}", flush=True)

    def start(self, target, *args) -> None:
        threading.Thread(target=target, args=args, daemon=True).start()

    # ---------- point 1: a new channel ----------

    def on_channel_created(self, channel: dict) -> None:
        cid, name = channel.get("id", ""), channel.get("name", "")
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
            return
        body = result.get("result") or {}
        try:
            rc_ts = self.post(cid, M.root_cause_message(body))
            self.events.add(cid, "root_cause_posted", {"message_ts": rc_ts, "result": body})
            fix = body.get("fix") or {"action": "none", "target": "?", "reason": "no fix in the result"}
            proposal_id = "prop-" + uuid.uuid4().hex[:12]
            ts = self.post(cid, M.fix_proposal_message(fix, proposal_id))
            allowed = M.is_allowed_fix(fix)
            if allowed:
                with self.lock:
                    self.proposals[proposal_id] = {"state": "pending", "channel": cid, "ts": ts, "fix": fix}
            self.events.add(cid, "fix_proposed", {
                "proposal_id": proposal_id, "action": fix.get("action"), "target": fix.get("target"),
                "allowed": allowed, "message_ts": ts,
            })
            self.update(cid, status_ts, M.status_message("Investigation done. The root cause and the fix proposal are below."))
        except Exception as e:
            self.fail(cid, "I could not post the result.", str(e))

    def agent_turn(self, cid: str, turn: str, status_ts: str, input_obj: dict) -> dict | None:
        """Run one turn, show progress in the status message. Returns the
        nucipal_result, or None after it posted an error.

        Spec 4.3.1: `agent_started` is logged once, when the `init` line of
        the `investigate` turn arrives. The `verify` turn logs nothing here."""
        state = {"logged": False, "last": 0.0}
        container = container_name(cid, turn)

        def log_start(session_id: str, key_source: str) -> None:
            if turn != "investigate" or state["logged"]:
                return
            state["logged"] = True
            self.sessions[cid] = session_id
            auth = "api_key" if key_source in ("ANTHROPIC_API_KEY", "apiKeyHelper") else "subscription"
            self.events.add(cid, "agent_started", {
                "session_id": session_id, "container": container,
                "host": socket.gethostname(), "auth": auth, "api_key_source": key_source,
            })

        def on_line(obj: dict) -> None:
            if obj.get("type") == "system" and obj.get("subtype") == "init" and obj.get("session_id"):
                log_start(obj["session_id"], str(obj.get("apiKeySource", "")))
            text = M.progress_from_line(obj)
            if text and time.time() - state["last"] >= STATUS_MIN_GAP:
                state["last"] = time.time()
                self.update(cid, status_ts, M.status_message(text))

        res = run_turn(cid, turn, input_obj, on_line)
        if not res.get("ok"):
            self.update_quiet(cid, status_ts, M.status_message(f"The agent turn `{turn}` failed."))
            self.fail(cid, f"The agent turn `{turn}` failed.", res.get("error", "unknown error"))
            return None
        if res.get("session_id"):
            self.sessions[cid] = res["session_id"]
        return res

    def update_quiet(self, cid: str, ts: str, msg: tuple[str, list]) -> None:
        try:
            self.update(cid, ts, msg)
        except Exception as e:
            print(f"status update failed: {M.redact(e)}", flush=True)

    # ---------- points 6 to 8: the click ----------

    def on_click(self, body: dict, approve: bool) -> None:
        """Runs in a thread after ack()."""
        action = (body.get("actions") or [{}])[0]
        proposal_id = action.get("value", "")
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_nucipal_click_source", "slack")
        with self.lock:
            p = self.proposals.get(proposal_id)
            if not p or p["state"] != "pending":
                print(f"click on proposal {proposal_id} ignored: not pending", flush=True)
                return
        try:
            user = self.client.users_info(user=user_id)["user"]
        except Exception as e:
            print(f"click ignored: users.info failed: {M.redact(e)}", flush=True)
            return
        if user.get("is_bot") or user_id == "USLACKBOT":
            print(f"click ignored: {user_id} is a bot", flush=True)
            return
        with self.lock:  # check again: a second click may have come in
            if p["state"] != "pending":
                return
            p["state"] = "approved" if approve else "denied"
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

    # ---------- point 6: run the fix, then verify ----------

    def execute(self, cid: str, p: dict, proposal_id: str, user_id: str) -> None:
        fix = p["fix"]
        req = urllib.request.Request(
            f"{ORDERS_SYNC_URL}/admin/fix/rebuild-price-cache", data=b"", method="POST",
            headers={"X-Approved-By": user_id, "X-Proposal-Id": proposal_id},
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
            "action": fix["action"], "target": fix["target"], "http_status": status, "proposal_id": proposal_id,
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
        self.events.add(cid, "agent_resumed", {
            "session_id": session_id, "container": container_name(cid, "verify"), "host": socket.gethostname(),
        })
        res = self.agent_turn(cid, "verify", status_ts, {
            "incident_id": cid, "session_id": session_id,
            "fix": {"action": fix["action"], "executed_at": executed_at, "approved_by": user_id},
        })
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
