"""The incident flow (spec 4.3, points 1 to 9) and questions in the channel (feature A).

Slow work runs in threads. All agent turns of one channel (investigate, verify, ask,
runbook) go through one queue per channel, so they run one after the other, never two at once.
"""

import hashlib
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote, urlencode

from slack_sdk import WebClient

from common.alert_filters import (
    FILTER_MODES,
    FILTER_ROUTE_BLOCK,
    channel_pattern_matches,
    default_channel_pattern,
    effective_filter_mode,
)
from common.github_identity import CONNECT_GITHUB_MESSAGE, github_signin_path, is_github_write
from common.requester import (
    ensure_input_requester, requester_for_investigation, requester_id as identity_from_requester, slack_requester,
    validate_requester,
)
from connectors.demo import DEFAULT_ORDERS_SYNC_URL, ensure_builtin_connections_for_store
from connectors.store import ConnectionRecord, DestinationNotApprovedError, PostgresConnectionStore
from secrets_store import SecretStore
from secrets_store.store import secret_repo_for_store
from tools.mcp_exposure import exposed_tools
from tools.decision_stats import DecisionStore, answer_decision_count_question
from tools.executor import ActionExecutor, execution_outcome, request_not_sent
from tools.inject import write_credential_state
from tools.overrides import overrides_for_store
from tools.registry import (
    ToolBlockedError,
    ToolKind,
    ToolPermission,
    demo_connection_id,
    demo_fix_risk_level,
    registry_for_store,
    rollback_first,
    seed_builtin_tools,
)

from . import (
    access, actions, agent, approvals, audit, budget, calls, caps, causal, depth, instructions, kb, limits, metering,
    milestones, parallel_tests, postmortem, retention, scratchpad, setup_checklist, spend, triage, verify,
)
from . import agent as agent_mod
from . import messages as M
from . import tool_permissions
from .actions import ActionState
from .actor import ActorResult, org_approval_actor, org_user_id
from .agent import current_turn_id, run_turn, turn_context
from .eventlog import EventLog
from .slack_connection import SlackJoinManager
from .slack_scopes import slack_auto_join_enabled
from .feedback import FeedbackHandler
from .issues import Issues
from .knowledge_proposals import KnowledgeProposals
from .outbound import OutboundClient
from .policy import (
    CheckResult,
    agent_visible_tools,
    check as policy_check,
    policy_store_for_store,
    seed_default_policies,
    write_refusal,
)
from .reinvestigate import Reinvestigator
from .roles import Communicator
from .rules import IntakeRule, default_intake_rule, match_intake_rule, should_investigate
from .runbook import Runbooks
from .sandbox import SandboxManager
from .skill_activation import skill_names_in_stream_line
from .skills import SkillInvalid, SkillStore
from .store import DEFAULT_ORG_ID, InvalidSessionTransitionError, StaleWorkerError
from .store import action_history as store_action_history
from .store import oauth_tokens as store_oauth_tokens
from .store import alerts as store_alerts
from .store import channel_settings as store_channel_settings
from .store import events as store_events
from .store import feedback as store_feedback
from .store import decisions as store_decisions
from .paging.adapter import is_human_handled
from .paging.decisions import PAGING_CLOSE, approval_refusal, dispatch_approved_close
from .paging.decisions import recommend as recommend_page_decision
from .paging.routing import route_incoming_page
from .store import paging as store_paging
from .store import hypotheses as store_hypotheses
from .store import intake as store_intake
from .store import investigations as store_investigations
from .store import knowledge as store_knowledge
from .store import knowledge_proposals as store_knowledge_proposals
from .store import ledger as store_ledger
from .store import limits as store_limits
from .store import proposals as store_proposals
from .store import sessions as store_sessions
from .store import tasks as store_tasks
from .store import trail as store_trail
from .store import workflows as store_workflows
from .tasks import TaskManager
from .workflow import WorkflowRuntime, dispatch_external_write, turn_container_name

PREFIX = os.environ.get("INCIDENT_CHANNEL_PREFIX", "inc-")
ORDERS_SYNC_URL = DEFAULT_ORDERS_SYNC_URL
ALERT_WAIT_SECONDS = 20
MAX_RESULT_BYTES = 64 * 1024
ALERT_STOP_WAIT_SECONDS = 40
STATUS_MIN_GAP = 2.0  # seconds between two status updates
SKIP_SUBTYPES = {"channel_join", "channel_topic", "channel_purpose", "channel_name"}

ASK_TIMEOUT = 170          # seconds; the agent script stops claude after 150 s
MAX_QUESTION_CHARS = 2000


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def parse_rca_command(text: str) -> str | None:
    """Return the alert reference of `@Cinipal /rca <ref>`, '' for a missing one, or None."""
    parts = str(text or "").split()
    if not parts or parts[0] != "/rca":
        return None
    return parts[1] if len(parts) > 1 else ""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Flow:
    def __init__(
        self,
        client: WebClient,
        bot_user_id: str,
        bot_id: str,
        events: EventLog,
        store=None,
        org_id: str = DEFAULT_ORG_ID,
        actor_client=None,
        limit_store=None,
        paging_adapter=None,
        clock: Callable[[], datetime] | None = None,
        tool_registry=None,
        policy_store=None,
        connection_store=None,
        sleep: Callable[[float], None] = time.sleep,
        secret_store: SecretStore | None = None,
        setup_required_integrations=None,
        require_confirmed_slack_approval: bool | None = None,
        public_url: str | None = None,
        paging_adapter_loader=None,
    ):
        self.client = client
        self.bot_user_id = bot_user_id
        self.join_manager = SlackJoinManager(auto_join=slack_auto_join_enabled())
        self.bot_id = bot_id
        self.events = events
        self.store = store if store is not None else events.store
        self.limit_store = limit_store if limit_store is not None else self.store
        self.paging_adapter = paging_adapter
        self.paging_adapter_loader = paging_adapter_loader
        self.clock = clock
        self.sleep = sleep
        self.org_id = org_id
        self.outbound = OutboundClient(self.store, org_id)
        self.actor_client = actor_client
        self.require_confirmed_slack_approval = (
            (bool(os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip())
             or env_flag("CINIPAL_REQUIRE_CONFIRMED_SLACK_APPROVAL", False))
            if require_confirmed_slack_approval is None
            else bool(require_confirmed_slack_approval)
        )
        self.public_url = (
            public_url
            or os.environ.get("CINIPAL_PUBLIC_URL")
            or os.environ.get("WEB_APP_URL")
            or "http://localhost:3100"
        ).rstrip("/")
        self.secret_store = secret_store
        self.tool_registry = tool_registry or registry_for_store(self.store)
        self.tool_overrides = overrides_for_store(self.store)
        self.setup_required_integrations = setup_required_integrations
        if tool_registry is None:
            builtins = ensure_builtin_connections_for_store(self.store, org_id, secret_store=self.secret_store)
            seed_builtin_tools(self.tool_registry, org_id, connection_ids={row.name: row.id for row in builtins})
        self.policy_store = policy_store or policy_store_for_store(self.store)
        if policy_store is None:
            seed_default_policies(self.policy_store, org_id, registry=self.tool_registry)
        self.connection_store = connection_store
        if connection_store is None and getattr(self.store, "database_url", None):
            self.connection_store = PostgresConnectionStore(self.store.database_url)
        agent_mod.set_blocked_reads_provider(self.blocked_reads)
        self.lock = threading.Lock()
        self.created_channels: set[str] = set()
        self.seen_channels: set[str] = set()
        self.investigations: dict[tuple[str, str], str] = {}  # (channel id, thread_ts) -> investigation id
        self.session_rows: dict[str, str] = {}  # investigation id -> sessions.id
        self.sessions: dict[str, str] = {}  # channel id -> agent session id
        self.session_owners: dict[str, str] = {}  # channel id -> owner_user_id
        self.session_owner_labels: dict[str, str] = {}  # channel id -> human-readable owner label
        self.workflow = WorkflowRuntime(self.store, self.org_id, flow=self)
        self.sandbox = SandboxManager(events=self.events, store=self.store, org_id=org_id)
        self.tasks = TaskManager(self)  # M01-04: work that outlives a restart
        self.names: dict[str, str] = {}  # channel id -> channel name
        self.asked: set[tuple[str, str]] = set()  # (channel id, message ts) of mentions already handled
        self.asking: set[tuple[str, str]] = set()  # mentions being handled now (no reply posted yet)
        self.rca_starting: set[str] = set()  # alert ids whose on-demand investigation is being created
        self.triage_escalating: set[str] = set()  # investigation ids with a Continue Investigation run starting
        self.channel_settings: dict[str, dict] = {}  # channel id -> {proactive_posting, pin_summary, ...}
        self.summary_ts: dict[str, str] = {}  # channel id -> ts of the single agent summary message
        self.pending_postmortem_edits: set[str] = set()  # channels waiting for a postmortem follow-up
        self.summary_lines: dict[str, str] = {}  # channel id -> latest text shown in the summary message
        self.scratchpad_retries: set[tuple[str, str]] = set()  # (channel_id, turn) marked for one retry
        self.decision_store = DecisionStore()  # M12-12: triage decision counts for chat queries
        # Channels whose judge incident ended (judge.py) -> the text that replaces their fix buttons.
        self.ended_channels: dict[str, str] = {}
        # Set by main.py (judge.agent_failed): called with the channel id when the investigate
        # turn failed after all retries, so a judge incident ends at once.
        self.on_investigate_failed: Callable[[str], None] | None = None
        # Set by main.py (judge.starter_for_channel): returns Slack user id if the channel
        # was started by a Judge button press (D16: counted as human-triggered).
        self.get_judge_starter: Callable[[str], str | None] | None = None
        self.cap_notifier = caps.CapNotifier(self.store, post_fn=self.post)
        self.restore()
        self.runbooks = Runbooks(self)  # feature B: the runbook draft after "Recovered"
        self.knowledge_proposals = KnowledgeProposals(self)  # M10-03: doc/guidance/memory proposals
        self.skills = SkillStore(self.store, org_id)
        self.feedback = FeedbackHandler(self)  # M10-13: thumbs feedback on reports and answers
        self.issues = Issues(self)
        self.reinvestigator = Reinvestigator(self)  # M10-14
        self.communicator = Communicator(update_fn=self.update_quiet)

    def stop_investigation(self, investigation_or_channel: str, *, actor_id: str, actor_role: str | None = None) -> dict:
        from . import follow_up_stop
        return follow_up_stop.stop_investigation(
            self, investigation_or_channel, actor_id=actor_id, actor_role=actor_role
        )

    def follow_up(
        self, investigation_id: str, *, question: str, asked_by: str, actor_role: str | None = None, runner=None
    ) -> dict:
        from . import follow_up_stop
        return follow_up_stop.accept_followup(
            self, investigation_id, question=question, asked_by=asked_by, actor_role=actor_role, runner=runner
        )

    def _action_clock(self):
        return self.clock() if self.clock else datetime.now(timezone.utc)

    def _investigation_requester(self, investigation_id: str | None) -> dict:
        inv = (
            store_investigations.get_investigation(self.store, self.org_id, investigation_id)
            if investigation_id else None
        )
        return requester_for_investigation(inv)

    def _requester_for_turn(self, input_obj: dict, investigation_id: str | None) -> dict:
        """Validate an explicit turn requester or derive it from the durable investigation."""
        if input_obj.get("requester") is not None:
            requester = validate_requester(input_obj["requester"])
            input_obj["requester"] = requester
            return requester
        inv = (
            store_investigations.get_investigation(self.store, self.org_id, investigation_id)
            if investigation_id else None
        )
        return ensure_input_requester(input_obj, inv)

    def _action_audit_context(
        self,
        cid: str,
        inv_id: str | None,
        *,
        approver_id: str | None = None,
        origin: str | None = None,
        credential_used: str | None = None,
    ) -> dict:
        """Build M12-01 action audit fields (requester, approver, policy, origin, alert)."""
        inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) if inv_id else None
        requester_id = identity_from_requester(requester_for_investigation(inv)) or "agent"
        resolved_origin = origin if origin in audit.ORIGINS else ((inv or {}).get("origin") or "slack")
        if resolved_origin not in audit.ORIGINS:
            resolved_origin = "slack"
        alert_id = (inv or {}).get("alert_record_id")
        if not alert_id and (inv or {}).get("trigger_source") in ("alert", "judge"):
            alert_id = cid
        ctx: dict = {
            "requester_id": requester_id,
            "policy_applied": "none",
            "policy_reason": "no_policy_configured",
            "permission": "needs_approval",
            "origin": resolved_origin,
        }
        if approver_id:
            ctx["approver_id"] = approver_id
        if alert_id:
            ctx["alert_id"] = alert_id
        if credential_used:
            ctx["credential_used"] = credential_used
        return ctx

    def _check_budget(self, turn: str) -> budget.BudgetCheckResult:
        cls = budget.class_for_turn(turn)
        now = self.clock() if self.clock is not None else datetime.now(timezone.utc)
        return budget.check_and_take(self.store, self.org_id, cls, now=now)
    def _proposal_entry(self, row: dict) -> dict:
        fix = {
            **row["args"],
            "reason": row["reason"],
            "risk_level": row["risk_level"],
            "duration": row["duration_estimate"],
            "revertible": row["revertible"],
            "revert_plan": row["revert_plan"],
            "expected_outcome": row["expected_outcome"],
            "evidence": row["evidence"],
        }
        return {
            "state": row["state"],
            "channel": row["slack_channel_id"],
            "ts": row["slack_ts"],
            "fix": fix,
            "plan": {**M.fix_plan(fix), "params": row["args"]["params"]},
            "investigation_id": row["investigation_id"],
            "frozen_permission": row.get("frozen_permission"),
        }

    def ensure_investigation(
        self,
        cid: str,
        thread_ts: str = "",
        owner_id: str | None = None,
        *,
        trigger_class: str = "auto",
        trigger_source: str = "alert",
        starter_id: str | None = None,
        parent_investigation_id: str | None = None,
        origin: str = "slack",
        name: str = "",
    ) -> str:
        key = (cid, thread_ts)
        with self.lock:
            existing = self.investigations.get(key)
        if existing:
            return existing
        inv = store_investigations.get_or_create_by_slack_thread(
            self.store,
            self.org_id,
            cid,
            thread_ts,
            owner_id=owner_id,
            trigger_class=trigger_class,
            trigger_source=trigger_source,
            starter_id=starter_id,
            parent_investigation_id=parent_investigation_id,
            origin=origin,
            name=name,
        )
        with self.lock:
            self.investigations[key] = inv["id"]
        return inv["id"]

    def close_investigations(self, cid: str) -> None:
        """The incident of this channel is over: its open investigations close (M04-09 retention)."""
        for inv in store_investigations.list_investigations(self.store, self.org_id, slack_channel_id=cid):
            if inv.get("closed_at") is None:
                store_investigations.update_investigation(
                    self.store, self.org_id, inv["id"], status="closed", closed_at=datetime.now(timezone.utc),
                )

    def _transition_session(self, inv_id: str, next_status: str) -> None:
        with self.lock:
            sid = self.session_rows.get(inv_id)
        if not sid:
            latest = store_sessions.get_latest_session(self.store, self.org_id, inv_id)
            if not latest:
                return
            sid = latest["id"]
            with self.lock:
                self.session_rows[inv_id] = sid
        try:
            store_sessions.transition_session(self.store, self.org_id, sid, next_status)
        except (InvalidSessionTransitionError, KeyError) as e:
            print(f"session transition skipped ({inv_id} -> {next_status}): {e}", flush=True)

    def restore(self) -> None:
        """After a restart: restore investigations, sessions and handled mentions from Postgres."""
        inv_to_slack: dict[str, tuple[str, str]] = {}
        active = store_investigations.resumable_slack_investigations(self.store, self.org_id)
        for inv, _ in active:
            cid = inv.get("slack_channel_id")
            tts = inv.get("thread_ts")
            if cid is not None and tts is not None:
                self.investigations[(cid, tts)] = inv["id"]
                inv_to_slack[inv["id"]] = (cid, tts)

        for sess in sorted((sess for _, sess in active if sess), key=lambda row: row["updated_at"], reverse=True):
            inv_id = sess["investigation_id"]
            if inv_id not in self.session_rows:
                self.session_rows[inv_id] = sess["id"]
            agent_sid = sess.get("agent_session_id")
            owner_uid = sess.get("owner_user_id")
            slack_key = inv_to_slack.get(inv_id)
            if slack_key:
                cid, tts = slack_key
                if agent_sid and (tts == "" or cid not in self.sessions):
                    self.sessions[cid] = agent_sid
                if owner_uid and (tts == "" or cid not in self.session_owners):
                    self.session_owners[cid] = owner_uid

        current_reruns: dict[str, tuple[str, dict]] = {}
        for inv, sess in active:  # newest first
            cid = inv.get("slack_channel_id")
            if not cid or inv.get("thread_ts") is not None or not inv.get("parent_investigation_id"):
                continue
            if sess:  # a refused re-run has no session
                current_reruns.setdefault(cid, (inv["id"], sess))
        for cid, (inv_id, sess) in current_reruns.items():
            self.investigations[(cid, "")] = inv_id
            if sess.get("agent_session_id"):
                self.sessions[cid] = sess["agent_session_id"]
            if sess.get("owner_user_id"):
                self.session_owners[cid] = sess["owner_user_id"]

        table_setting_channels: set[str] = set()
        for row in store_channel_settings.list_channel_settings(self.store, self.org_id):
            self.channel_settings[row["channel_id"]] = row
            table_setting_channels.add(row["channel_id"])

        for ev in store_events.list_events(self.store, self.org_id,
                                           event_types=("agent_started", "ask_received", "ask_outside",
                                                        "investigation_refused", "channel_setting", "summary_posted")):
            cid, data = ev.get("incident_id") or "", ev.get("data") or {}
            if ev.get("type") == "agent_started":
                if data.get("session_id") and cid not in self.sessions:
                    self.sessions[cid] = data["session_id"]
                if data.get("owner_user_id") and cid not in self.session_owners:
                    self.session_owners[cid] = data["owner_user_id"]
            elif ev.get("type") in ("ask_received", "ask_outside", "investigation_refused") and data.get("ts"):
                self.asked.add((cid, data["ts"]))
            elif ev.get("type") == "channel_setting" and cid and cid not in table_setting_channels:
                cur = self.channel_settings.get(cid) or store_channel_settings.default_settings(self.org_id, cid)
                proactive = data.get("proactive_posting", cur["proactive_posting"])
                pin = data.get("pin_summary", cur["pin_summary"])
                if data.get("setting") == "proactive_posting" and "value" in data:
                    proactive = bool(data["value"])
                elif data.get("setting") == "pin_summary" and "value" in data:
                    pin = bool(data["value"])
                self.channel_settings[cid] = {
                    "org_id": self.org_id,
                    "channel_id": cid,
                    "proactive_posting": bool(proactive),
                    "pin_summary": bool(pin),
                    "updated_by": data.get("user_id") or cur.get("updated_by"),
                    "updated_at": ev.get("ts") or cur.get("updated_at"),
                }
            elif ev.get("type") == "summary_posted" and cid and data.get("message_ts"):
                self.summary_ts[cid] = data["message_ts"]

        # Fallback: rebuild session_id and owner_user_id from a JSONL events file if present on disk.
        events_path = getattr(self.events, "path", None)
        if events_path:
            p = Path(events_path)
            if p.is_file():
                try:
                    for raw_line in p.read_text(encoding="utf-8").splitlines():
                        line = raw_line.strip()
                        if not line:
                            continue
                        try:
                            ev = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(ev, dict) or ev.get("type") != "agent_started":
                            continue
                        cid = ev.get("incident_id") or ""
                        data = ev.get("data") or {}
                        if not cid or not isinstance(data, dict):
                            continue
                        if data.get("session_id") and cid not in self.sessions:
                            self.sessions[cid] = data["session_id"]
                        if data.get("owner_user_id") and cid not in self.session_owners:
                            self.session_owners[cid] = data["owner_user_id"]
                except OSError as e:
                    print(f"could not read events file {events_path}: {M.redact(e)}", flush=True)

        print(
            f"restored from Postgres: {len(self.sessions)} sessions, "
            f"{len(self.asked)} mentions, "
            f"{len(self.channel_settings)} channel settings, "
            f"{len(self.tasks.list(states=store_tasks.OPEN_STATES))} open tasks",
            flush=True,
        )

    # ---------- channel posting controls (M15-03) ----------

    def get_channel_settings(self, cid: str) -> dict:
        with self.lock:
            cached = self.channel_settings.get(cid)
        if cached is not None:
            return dict(cached)
        row = store_channel_settings.get_channel_settings(self.store, self.org_id, cid)
        if row is not None:
            with self.lock:
                self.channel_settings[cid] = row
            return dict(row)
        return store_channel_settings.default_settings(self.org_id, cid)

    def is_proactive_posting(self, cid: str) -> bool:
        return bool(self.get_channel_settings(cid)["proactive_posting"])

    def is_pin_summary(self, cid: str) -> bool:
        return bool(self.get_channel_settings(cid)["pin_summary"])

    def set_channel_setting(
        self, cid: str, setting: str, value: bool, *, user_id: str = ""
    ) -> dict:
        if setting not in ("proactive_posting", "pin_summary"):
            raise ValueError(f"unknown channel setting: {setting}")
        kwargs = {setting: bool(value), "updated_by": user_id or None}
        updated = store_channel_settings.upsert_channel_settings(
            self.store, self.org_id, cid, **kwargs
        )
        with self.lock:
            self.channel_settings[cid] = updated
        self.events.add(
            cid,
            "channel_setting",
            {
                "channel_id": cid,
                "setting": setting,
                "value": bool(value),
                "proactive_posting": updated["proactive_posting"],
                "pin_summary": updated["pin_summary"],
                "user_id": user_id,
            },
            investigation_id=self.investigations.get((cid, "")),
        )
        return dict(updated)

    def _summary_payload(self, cid: str, line: str) -> tuple[str, list]:
        settings = self.get_channel_settings(cid)
        inv_id = self.investigations.get((cid, ""))
        return M.summary_message(
            line,
            proactive_posting=settings["proactive_posting"],
            pin_summary=settings["pin_summary"],
            investigation_id=inv_id,
        )

    def _is_pinned(self, cid: str, ts: str) -> bool:
        """Check whether message `ts` is pinned in `cid` via pins.list (list-then-act pattern from judge.py)."""
        try:
            items = self.client.pins_list(channel=cid).get("items", [])
        except Exception as e:
            print(f"pins.list failed in {cid}: {M.redact(e)}", flush=True)
            return False
        for item in items:
            msg = item.get("message") or {}
            if msg.get("ts") == ts:
                return True
        return False

    def _pin_summary(self, cid: str, ts: str) -> None:
        if self._is_pinned(cid, ts):
            return
        try:
            self.client.pins_add(channel=cid, timestamp=ts)
        except Exception as e:
            resp = getattr(e, "response", None)
            err = resp.get("error") if isinstance(resp, dict) or hasattr(resp, "get") else None
            if err != "already_pinned":
                print(f"could not pin summary in {cid}: {M.redact(e)}", flush=True)

    def _unpin_summary(self, cid: str, ts: str) -> None:
        if not self._is_pinned(cid, ts):
            return
        try:
            self.client.pins_remove(channel=cid, timestamp=ts)
        except Exception as e:
            resp = getattr(e, "response", None)
            err = resp.get("error") if isinstance(resp, dict) or hasattr(resp, "get") else None
            if err != "no_pin":
                print(f"could not unpin summary in {cid}: {M.redact(e)}", flush=True)

    def ensure_summary(
        self, cid: str, line: str, *, investigation_id: str | None = None
    ) -> str:
        """Create the channel's one agent summary message, or update it in place if it already exists."""
        with self.lock:
            existing_ts = self.summary_ts.get(cid)
            self.summary_lines[cid] = line
        payload = self._summary_payload(cid, line)
        if existing_ts:
            self.update(cid, existing_ts, payload)
            ts = existing_ts
        else:
            ts = self.post(cid, payload, proactive=False)
            assert ts is not None
            with self.lock:
                self.summary_ts[cid] = ts
            self.events.add(cid, "summary_posted", {"message_ts": ts}, investigation_id=investigation_id)
        if self.is_pin_summary(cid):
            self._pin_summary(cid, ts)
        return ts

    def update_summary(self, cid: str, ts: str, line: str, *, quiet: bool = False) -> None:
        if not ts:
            return
        with self.lock:
            self.summary_lines[cid] = line
        payload = self._summary_payload(cid, line)
        if quiet:
            self.update_quiet(cid, ts, payload)
        else:
            self.update(cid, ts, payload)

    def _extract_summary_line(self, body: dict, cid: str) -> str:
        with self.lock:
            saved = self.summary_lines.get(cid)
        if saved:
            return saved
        for blk in (body.get("message") or {}).get("blocks") or []:
            if blk.get("block_id") == "cinipal_status":
                raw = str((blk.get("text") or {}).get("text") or "")
                prefix = ":hourglass_flowing_sand: "
                return raw[len(prefix):] if raw.startswith(prefix) else raw
        return "Incident summary."

    def on_setting_click(self, body: dict, setting: str) -> None:
        """Handle clicks on the summary message's setting buttons (setting_proactive / setting_pin)."""
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id", "")
        ts = (body.get("container") or {}).get("message_ts") or (body.get("message") or {}).get("ts") or ""
        user_id = (body.get("user") or {}).get("id", "")
        if not cid or setting not in ("proactive_posting", "pin_summary"):
            return
        current = self.get_channel_settings(cid)
        new_val = not bool(current[setting])
        updated = self.set_channel_setting(cid, setting, new_val, user_id=user_id)
        with self.lock:
            target_ts = ts or self.summary_ts.get(cid) or ""
            if target_ts:
                self.summary_ts[cid] = target_ts
        if target_ts:
            line = self._extract_summary_line(body, cid)
            self.update_quiet(
                cid,
                target_ts,
                M.summary_message(
                    line,
                    proactive_posting=updated["proactive_posting"],
                    pin_summary=updated["pin_summary"],
                ),
            )
            if setting == "pin_summary":
                if new_val:
                    self._pin_summary(cid, target_ts)
                else:
                    self._unpin_summary(cid, target_ts)

    # ---------- helpers ----------

    # Every message goes through redact_all: agent text never carries a token to Slack.
    def post(self, channel: str, msg: tuple[str, list], proactive: bool = True) -> str | None:
        if org_user_id(channel):
            return None
        if proactive and not self.is_proactive_posting(channel):
            self.events.add(
                channel,
                "post_skipped",
                {"reason": "proactive_posting_off", "proactive": True},
                investigation_id=self.investigations.get((channel, "")),
            )
            return None
        text, blocks = M.redact_all(msg)
        return self.client.chat_postMessage(channel=channel, text=text, blocks=blocks)["ts"]

    def update(self, channel: str, ts: str, msg: tuple[str, list]) -> None:
        text, blocks = M.redact_all(msg)
        self.client.chat_update(channel=channel, ts=ts, text=text, blocks=blocks)

    def ephemeral(self, channel: str, user_id: str, text: str) -> None:
        try:
            self.client.chat_postEphemeral(channel=channel, user=user_id, text=M.redact(text))
        except Exception as e:
            print(f"ephemeral post failed: {M.redact(e)}", flush=True)

    def approval_web_url(self, request_id: str) -> str:
        """The web approval fallback required for an unconfirmed chat identity."""
        return f"{self.public_url}/approve/{quote(str(request_id), safe='')}"

    def web_approval_message(self, request_id: str, *, linked: bool) -> str:
        url = self.approval_web_url(request_id)
        state = "linked but not confirmed" if linked else "not linked to a confirmed Cinipal user"
        return (
            f"This Slack account is {state}, so the click did not run anything. "
            f"Approve the request in the web app instead: <{url}|Approve in Cinipal>."
        )

    def _not_linked_message(self, reason: str, *, action: str = "approve actions") -> str:
        if reason == "account_disabled":
            return f"Your Cinipal account is disabled. Sign in or contact an admin to {action}."
        if reason == "no_approval_right":
            return (f"You do not have the approval right, so you cannot {action}. "
                    "Ask the operator to add your Slack user ID to `CINIPAL_ADMIN_SLACK_IDS`.")
        return (
            "Your Slack account is not linked to a Cinipal user. "
            f"Sign in to the web app to get a link code, then run `/cinipal link <code>` to {action}."
        )

    def _refusal_message(self, actor: ActorResult, *, action: str) -> str:
        if actor.mapped and not actor.has_role():
            return f"Your Cinipal role does not allow you to {action}. Contact an admin."
        return self._not_linked_message(actor.reason, action=action)

    def resolve_slack_actor(
        self, user_id: str, *, team_id: str = "", approval_proposal: dict | None = None
    ) -> tuple[dict | None, ActorResult | None, str]:
        """Verify the Slack user is human and (when configured) resolve them via the control API."""
        if not user_id:
            return None, None, "no user id"
        try:
            user = self.client.users_info(user=user_id)["user"]
        except Exception as e:
            return None, None, f"users.info failed: {M.redact(e)}"[:300]
        if user.get("is_bot") or user_id == "USLACKBOT":
            return None, ActorResult(mapped=False, is_bot=True, reason="bot"), "the user is a bot"
        if self.actor_client is None:
            return user, None, ""
        resolved_team = team_id or str(user.get("team_id") or "")
        profile = user.get("profile") or {}
        email = profile.get("email") or None
        authorize_type = getattr(type(self.actor_client), "authorize_approval", None)
        if approval_proposal is not None and callable(authorize_type):
            actor = self.actor_client.authorize_approval(
                user_id, slack_team_id=resolved_team, is_bot=False, email=email, proposal=approval_proposal,
            )
        else:
            actor = self.actor_client.resolve(
                user_id, slack_team_id=resolved_team, is_bot=False, email=email
            )
        return user, actor, ""

    def on_slash_command(self, command: dict, respond) -> None:
        """Handle `/cinipal tools` (read-only tool list) and `/cinipal link <code>`, which binds a
        Slack user to their signed-in org account."""
        text = (command.get("text") or "").strip()
        parts = text.split()
        if [part.lower() for part in parts] == ["tools"]:
            self._respond_tool_list(command, respond)
            return
        if len(parts) != 2 or parts[0].lower() != "link":
            respond(text="Usage: `/cinipal tools` or `/cinipal link <code>`", response_type="ephemeral")
            return
        if self.actor_client is None:
            respond(text="Account linking is not configured on this connector.", response_type="ephemeral")
            return
        user_id = command.get("user_id") or ""
        team_id = command.get("team_id") or ""
        try:
            user = self.client.users_info(user=user_id)["user"]
        except Exception as e:
            respond(text=f"Could not verify your Slack user: {M.redact(e)}", response_type="ephemeral")
            return
        if user.get("is_bot") or user_id == "USLACKBOT":
            respond(text="Bots cannot link a Slack account.", response_type="ephemeral")
            return
        email = (user.get("profile") or {}).get("email") or None
        resolved_team = team_id or str(user.get("team_id") or "")
        _ok, msg = self.actor_client.redeem_link_code(
            parts[1], user_id, slack_team_id=resolved_team, is_bot=False, email=email
        )
        respond(text=msg, response_type="ephemeral")

    def setup_gate_decision(self) -> dict:
        """Current setup-gate decision. No row means the legacy/demo path is not gated."""
        return setup_checklist.refresh_checklist(
            self.store,
            self.org_id,
            connection_store=self.connection_store,
            required=self.setup_required_integrations,
            create=False,
        )

    def _setup_gate_open(
        self, cid: str, *, thread_ts: str | None = None, user: str | None = None, ts: str | None = None
    ) -> bool:
        decision = self.setup_gate_decision()
        if not decision.get("open"):
            return False
        missing = [row.get("integration") for row in decision.get("missing") or []]
        data = {"reason": "setup_checklist_open", "missing_integrations": missing}
        if thread_ts:
            data["thread_ts"] = thread_ts
        if ts:
            data["ts"] = ts
        if user:
            data["user"] = user
        self.events.add(cid, "investigation_refused", data)
        try:
            if thread_ts:
                self.reply(cid, thread_ts, M.setup_checklist_message(decision))
            else:
                self.join(cid)
                self.post(cid, M.setup_checklist_message(decision))
        except Exception as e:
            print(f"could not post the setup checklist: {M.redact(e)}", flush=True)
        return True

    def on_connect_click(self, body: dict) -> None:
        """Point the clicker at the web integrations connection flow."""
        user = (body.get("user") or {}).get("id") or ""
        channel = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id") or ""
        action = (body.get("actions") or [{}])[0]
        integration = str(action.get("value") or "this integration")
        if channel and user:
            self.ephemeral(
                channel,
                user,
                f"Connection setup for {integration} is not available in Slack yet. "
                f"Open the integrations page to connect it: {M.INTEGRATIONS_URL}",
            )

    def _respond_tool_list(self, command: dict, respond) -> None:
        """REQ-SLK-017: only the write tools that are switched on for the org."""
        if self.actor_client is not None:
            slack_user, actor, why = self.resolve_slack_actor(
                command.get("user_id") or "", team_id=command.get("team_id") or ""
            )
            if slack_user is None:
                print(f"tool list ignored: {why}", flush=True)
                return
            if actor is not None and not actor.has_role():
                respond(text=self._refusal_message(actor, action="see the tools"), response_type="ephemeral")
                return
        enabled = agent_visible_tools(
            self.org_id,
            policies=self.policy_store,
            registry=self.tool_registry,
            kind=ToolKind.WRITE,
            connection_store=self.connection_store,
            has_write_credential=self._has_write_credential,
        )
        labels = {"needs_approval": "Needs approval", "always_allow": "Always allow"}
        lines = sorted(
            f"• `{tool.name}`: {labels[tool_permissions.org_permission(tool, self.policy_store).value]}"
            for tool in enabled
        )
        text = "\n".join(["*Write tools switched on:*", *lines]) if lines else "No write tools are switched on."
        respond(text=f"{text}\nAn admin changes these in the web app.", response_type="ephemeral")

    def blocked_reads(self, incident_id: str, investigation_id: str | None) -> list[str]:
        return tool_permissions.blocked_read_tools(
            self.tool_registry, self.policy_store, self.org_id, task_id=investigation_id,
            override_task_id=incident_id, override_lookup=self.tool_overrides.get,
        )

    def on_skill_command(self, command: dict, respond) -> None:
        name = (command.get("command") or "").removeprefix("/")
        try:
            body = self.skills.read_body(name)
        except SkillInvalid:
            body = None
        if body is None:
            commands = ", ".join(f"`/{skill}`" for skill, _ in sorted(self.skills.published_commands()))
            respond(text=f"Available skill commands: {commands or 'none.'}", response_type="ephemeral")
            return
        cid, user = command.get("channel_id"), command.get("user_id")
        if not cid or not user:
            respond(text="Slack did not provide a channel or user.", response_type="ephemeral")
            return
        slack_user, actor, _ = self.resolve_slack_actor(user, team_id=command.get("team_id") or "")
        if slack_user is None or (actor is not None and not actor.has_role()):
            refusal = self._refusal_message(actor, action="run skills") if slack_user and actor else (
                "Could not verify your Slack user."
            )
            respond(text=refusal, response_type="ephemeral")
            return
        thread_ts = command.get("thread_ts")
        source = "slack_dm" if command.get("channel_name") == "directmessage" else "slack_mention"
        trigger_class = metering.classify_trigger(source, actor)
        starter_id = metering.resolve_starter_id(trigger_class, actor, fallback_starter_id=user)
        with self.lock:
            inv_id = self.investigations.get((cid, "")) or self.investigations.get((cid, thread_ts or ""))
        if inv_id is None:
            cap = caps.check_manual_work(self.store, self.org_id, "chat", starter_id=starter_id)
            if not cap.allowed:
                respond(text=M.cap_refused_message(
                    reason=cap.reason or "cap_monthly",
                    resets_at_iso=cap.resets_at.isoformat() if cap.resets_at else None,
                    manual=True,
                )[0], response_type="ephemeral")
                return
        budget_res = self._check_budget("ask")
        if budget_res.refused:
            text, blocks = M.budget_refused_message(
                budget_class=budget_res.budget_class,
                window=budget_res.window or "hour",
                limit=budget_res.limit or 0,
                resets_at_iso=budget_res.to_dict()["resets_at"],
            )
            respond(text=text, blocks=blocks, response_type="ephemeral")
            return
        try:
            looking = M.ask_looking_message()
            reply_ts = self.reply(cid, thread_ts, looking) if thread_ts else self.post(cid, looking, proactive=False)
        except Exception as exc:
            print(f"could not post skill reply: {M.redact(exc)}", flush=True)
            respond(text="I could not post a reply in this channel.", response_type="ephemeral")
            return

        standalone = inv_id is None
        if inv_id is None:
            inv_id = self.ensure_investigation(
                cid, thread_ts or reply_ts, owner_id=starter_id or user,
                trigger_class=trigger_class, trigger_source=source, starter_id=starter_id,
            )
        skill_input = (command.get("text") or "")[:MAX_QUESTION_CHARS]
        skill_confirmed = bool(actor is not None and actor.mapped and actor.user_id)
        skill_requester = slack_requester(
            user,
            person_id=actor.user_id if skill_confirmed and actor is not None else None,
            identity_confirmed=skill_confirmed,
        )
        self.answer_question(
            cid, thread_ts or reply_ts, reply_ts, skill_input, user, time.time(), inv_id,
            requester_id=starter_id or user, trigger_source=source, thread_ts=thread_ts,
            requester=skill_requester, skill=name, skill_body=body, standalone_skill=standalone,
        )

    def fail(self, channel: str, what: str, detail: str, *, outcome: str | None = None, not_sent: bool = False) -> None:
        self.events.add(channel, "error", {"what": what, "detail": M.redact(detail)[:1000]})
        try:
            self.post(channel, M.error_message(what, detail, outcome=outcome, not_sent=not_sent))
        except Exception as e:
            print(f"could not post error message: {M.redact(e)}", flush=True)

    def start(self, target, *args) -> None:
        threading.Thread(target=target, args=args, daemon=True).start()

    # ---------- progressive skill discovery (M10-07) ----------

    def skill_discovery_block(self) -> dict:
        """A fresh per-turn snapshot of the published skill discovery list.

        The list is capped at 200 skills (a plan choice): the most recently used skills first,
        then by name. A failure of the knowledge store must not stop an incident turn.
        """
        try:
            return self.skills.discovery_block()
        except Exception as e:
            print(f"skill discovery failed: {M.redact(e)}", flush=True)
            return {"title": "Available skills", "skills": []}

    def alert_name_for_investigation(self, cid: str, investigation_id: str | None) -> str | None:
        """The alert rule of the investigation, for follow-up turns and skill telemetry."""
        try:
            rows = store_events.list_events(
                self.store,
                self.org_id,
                incident_id=cid,
                investigation_id=investigation_id,
                event_type="investigate_input",
            )
            if not rows and investigation_id is not None:
                rows = store_events.list_events(
                    self.store,
                    self.org_id,
                    incident_id=cid,
                    event_type="investigate_input",
                )
            for row in reversed(rows):
                rule = (row.get("data") or {}).get("alert_rule")
                if rule:
                    return rule
        except Exception as e:
            print(f"skill alert-name lookup failed: {M.redact(e)}", flush=True)
        return None

    def record_skill_invocations(
        self,
        cid: str,
        turn: str,
        stream_obj: dict,
        input_obj: dict,
        investigation_id: str | None,
    ) -> list[str]:
        """Write one `skill_invoked` event for each published skill activation in a stream line."""
        names = []
        found = skill_names_in_stream_line(stream_obj)
        # A blocked read produces no events (REQ-GOV-005), even when the model tries the command.
        if found and "cinipal-knowledge" in self.blocked_reads(cid, investigation_id):
            return names
        for skill_name in found:
            try:
                if not self.skills.is_published(skill_name):
                    continue
                names.append(skill_name)
                self.record_skill_invocation(cid, turn, skill_name, input_obj, investigation_id)
            except Exception as e:
                print(f"skill invocation event failed for {skill_name}: {M.redact(e)}", flush=True)
        return names

    def record_skill_invocation(self, cid: str, turn: str, name: str, input_obj: dict,
                                investigation_id: str | None) -> None:
        self.events.add(cid, "skill_invoked", {
            "skill_name": name,
            "investigation_id": investigation_id,
            "alert_name": input_obj.get("alert_name"),
            "turn": turn,
            "at": now_iso(),
        }, investigation_id=investigation_id)
        self.skills.mark_used(name)

    # ---------- durable per-investigation workflow queue (M01-02 / DBOS) ----------

    def next_container(
        self,
        cid: str,
        turn: str,
        *,
        workflow_id: str | None = None,
        attempt: int | None = None,
    ) -> str:
        return self.workflow.next_container(cid, turn, workflow_id=workflow_id, attempt=attempt)

    def run_agent(
        self,
        cid: str,
        turn: str,
        make_input: Callable[[], dict | None],
        on_line: Callable[[dict, str], None],
        timeout: int | None = None,
        name: str | None = None,
        investigation_id: str | None = None,
        *,
        channel_partition: bool = False,
        durable_input: dict | None = None,
        input_spec: dict | None = None,
    ) -> dict:
        """Run one turn after the earlier turns of this investigation, and wait for its result.

        make_input() runs when the turn's time comes (so it sees the session of the turn
        before it). It returns the input, or None: then no container runs and the result
        has `skipped: true`. on_line(obj, container name) gets each stream line."""
        return self.submit_agent(
            cid, turn, make_input, on_line, timeout, name, investigation_id=investigation_id,
            **({"channel_partition": True} if channel_partition else {}),
            **({"durable_input": durable_input} if durable_input is not None else {}),
            **({"input_spec": input_spec} if input_spec is not None else {}),
        ).result()

    def submit_agent(
        self,
        cid: str,
        turn: str,
        make_input: Callable[[], dict | None],
        on_line: Callable[[dict, str], None],
        timeout: int | None = None,
        name: str | None = None,
        investigation_id: str | None = None,
        *,
        channel_partition: bool = False,
        durable_input: dict | None = None,
        input_spec: dict | None = None,
    ) -> Any:
        """Enqueue one turn on the durable investigation workflow queue; handle gives `.result()`."""
        resolved_inv_id = investigation_id
        if resolved_inv_id is None:
            with self.lock:
                resolved_inv_id = self.investigations.get((cid, ""))
        return self.workflow.submit_agent_turn(
            cid,
            turn,
            make_input,
            on_line,
            timeout=timeout,
            name=name,
            investigation_id=resolved_inv_id,
            **({"channel_partition": True} if channel_partition else {}),
            **({"durable_input": durable_input} if durable_input is not None else {}),
            **({"input_spec": input_spec} if input_spec is not None else {}),
        )

    def restore_agent_input(self, cid, investigation_id, spec):
        turn = spec["turn"]
        session = store_sessions.get_latest_session(self.store, self.org_id, investigation_id) if investigation_id else None
        agent_session = (session or {}).get("agent_session_id") or self.sessions.get(cid)
        if turn == "ask":
            options = spec["options"]
            if spec.get("check_retention") and self._ask_retention_swept(cid):
                return None
            if spec.get("session_id"):
                agent_session = spec["session_id"]
            elif options.get("skill") and not (session or {}).get("agent_session_id"):
                agent_session = None
            if agent_session or options.get("skill"):
                return self._ask_input(cid, agent_session, spec["question"], spec["user"], investigation_id, **options)
            return None
        if turn == "runbook":
            if not agent_session:
                return None
            return {
                **spec["input"], "session_id": agent_session, "recovered_at": now_iso(),
                "instruction_layers": self.instruction_layers(cid, investigation_id),
            }
        raise ValueError(f"Unsupported queued turn input type: {turn}")

    def _execute_turn_once(
        self,
        *,
        cid: str,
        turn: str,
        make_input,
        on_line,
        timeout: int | None = None,
        name: str | None = None,
        investigation_id: str | None = None,
        workflow_id: str | None = None,
        worker_id: str = "",
        lease_epoch: int | None = None,
    ) -> dict:
        try:
            input_obj = make_input()
            if input_obj is None:
                return {"type": "cinipal_result", "ok": False, "skipped": True, "error": "no input for this turn"}
            resolved_inv_id = investigation_id
            if resolved_inv_id is None:
                with self.lock:
                    resolved_inv_id = self.investigations.get((cid, ""))
            if (
                resolved_inv_id
                and turn != "ask"
                and store_investigations.is_stop_requested(self.store, self.org_id, resolved_inv_id)
            ):
                return {"type": "cinipal_result", "ok": False, "error": "stopped", "stopped": True}
            tools = exposed_tools(self.store, self.tool_registry, self.org_id)
            if tools:
                input_obj = {**input_obj, "external_mcp_tools": tools}
            self._requester_for_turn(input_obj, resolved_inv_id)
            wf_id = workflow_id or f"turn-{cid}-{turn}-{uuid.uuid4().hex[:8]}"
            sandbox = (store_investigations.get_sandbox(self.store, self.org_id, resolved_inv_id)
                       if resolved_inv_id else None)
            volume = ({"volume": sandbox["volume_name"]}
                      if sandbox and sandbox["volume_name"] != agent.state_volume(cid) else {})
            policy = calls.get_policy("model_turn", timeout_s=timeout)
            current_container = {"name": name or ""}

            def _run_attempt(attempt: int, timeout_s: int | float) -> dict:
                attempt_name = name if (attempt == 1 and name) else turn_container_name(cid, turn, wf_id, attempt)
                current_container["name"] = attempt_name
                if resolved_inv_id:
                    self.sandbox.register_turn(
                        resolved_inv_id,
                        attempt_name,
                        owner_id=(store_investigations.get_investigation(self.store, self.org_id, resolved_inv_id) or {}).get("owner_id"),
                    )
                    if cid and cid != resolved_inv_id:
                        self.sandbox.register_turn(cid, attempt_name)
                step_run_id: str | None = None
                if resolved_inv_id:
                    step_run = store_workflows.begin_step_run(
                        self.store,
                        self.org_id,
                        resolved_inv_id,
                        workflow_id=wf_id,
                        step_name=turn,
                        worker_id=worker_id,
                        container_name=attempt_name,
                        is_safe=True,
                        lease_epoch=lease_epoch,
                        clear_prior_failed=True,
                    )
                    step_run_id = step_run["id"]
                turn_id = step_run_id or str(uuid.uuid4())
                started_session = None

                meter = None
                try:
                    meter = metering.TurnMeter(
                        self.store,
                        self.org_id,
                        turn,
                        investigation_id=resolved_inv_id,
                        incident_id=cid,
                    )
                    meter.start()
                except Exception as e:
                    print(f"metering start failed: {M.redact(e)}", flush=True)
                    meter = None

                skill_names = {}
                if turn == "ask" and input_obj.get("skill"):
                    skill = input_obj["skill"]
                    skill_names[skill] = None
                    if attempt == 1:
                        try:
                            self.record_skill_invocation(cid, turn, skill, input_obj, resolved_inv_id)
                        except Exception as e:
                            print(f"skill invocation event failed for {skill}: {M.redact(e)}", flush=True)

                def _on_line(obj: dict, n: str = attempt_name, m: metering.TurnMeter | None = meter) -> None:
                    nonlocal started_session
                    if turn == "investigate" and obj.get("type") == "system" and obj.get("subtype") == "init":
                        started_session = obj.get("session_id") or started_session
                    if obj.get("type") == "cinipal_helper_call":
                        if resolved_inv_id:
                            self._record_helper_call(resolved_inv_id, turn, obj)
                        return
                    try:
                        names = self.record_skill_invocations(cid, turn, obj, input_obj, resolved_inv_id)
                        skill_names.update(dict.fromkeys(names))
                    except Exception as e:
                        print(f"skill invocation scan failed: {M.redact(e)}", flush=True)
                    if m is not None:
                        try:
                            m.on_line(obj)
                        except Exception as e:
                            print(f"metering line update failed: {M.redact(e)}", flush=True)
                    on_line(obj, n)

                res = None
                try:
                    with turn_context(self.org_id, resolved_inv_id, turn_id):
                        current = (store_investigations.get_investigation(self.store, self.org_id, resolved_inv_id)
                                   if resolved_inv_id else None)
                        if current and (current["status"] == "stopping" or (turn != "ask" and current["stop_requested"])):
                            res = {"ok": False, "error": "stopped", "stopped": True}
                        elif step_run_id is not None:
                            with store_workflows.step_run_context(step_run_id):
                                res = run_turn(cid, turn, input_obj, _on_line, attempt_name, timeout_s, **volume)
                        else:
                            res = run_turn(cid, turn, input_obj, _on_line, attempt_name, timeout_s, **volume)
                except StaleWorkerError:
                    raise
                except Exception as exc:
                    if step_run_id is not None:
                        try:
                            store_workflows.fail_step_run(
                                self.store,
                                self.org_id,
                                step_run_id,
                                error=M.redact(str(exc)),
                                worker_id=worker_id,
                                lease_epoch=lease_epoch,
                            )
                        except StaleWorkerError:
                            pass
                    raise
                finally:
                    if started_session:
                        self.events.add_audit(
                            cid, "agent_finished",
                            {"session_id": started_session, "turn_id": turn_id, "ok": bool(res and res.get("ok"))},
                            investigation_id=resolved_inv_id,
                        )
                res = {**res, "turn_id": turn_id}
                if res.get("ok") and turn == "investigate":
                    res = {**res, "result": verify.redact_result(res.get("result") or {})}
                if skill_names:
                    res = {**res, "invoked_skills": list(skill_names)}
                if meter is not None:
                    try:
                        meter.finish(res)
                    except Exception as e:
                        print(f"metering finish failed: {M.redact(e)}", flush=True)

                if step_run_id is not None:
                    if res.get("ok"):
                        store_workflows.complete_step_run(
                            self.store,
                            self.org_id,
                            step_run_id,
                            result=verify.redact_result(res) if turn in (verify.TURN, postmortem.TURN, postmortem.EDIT_TURN) else res,
                            worker_id=worker_id,
                            lease_epoch=lease_epoch,
                        )
                    else:
                        store_workflows.fail_step_run(
                            self.store,
                            self.org_id,
                            step_run_id,
                            error=M.redact(str(res.get("error") or "")),
                            worker_id=worker_id,
                            lease_epoch=lease_epoch,
                        )
                return res

            def _on_attempt(ev: dict) -> None:
                self.events.add(
                    cid,
                    "call_attempt",
                    {
                        "call_kind": ev["call_kind"],
                        "turn": turn,
                        "container": current_container["name"],
                        "attempt": ev["attempt"],
                        "timeout_s": ev["timeout_s"],
                        "ok": ev["ok"],
                        "error": ev["error"],
                        "error_kind": ev["error_kind"],
                        "will_retry": ev["will_retry"],
                        "delay_s": ev["delay_s"],
                    },
                    investigation_id=resolved_inv_id,
                )
                if ev["will_retry"]:
                    self.events.add(
                        cid,
                        "agent_retry",
                        {
                            "call_kind": ev["call_kind"],
                            "turn": turn,
                            "container": current_container["name"],
                            "attempt": ev["attempt"],
                            "retry": ev["attempt"],
                            "timeout_s": ev["timeout_s"],
                            "delay_s": ev["delay_s"],
                            "error": ev["error"],
                        },
                        investigation_id=resolved_inv_id,
                    )

            res = calls.run_with_policy(
                policy,
                _run_attempt,
                on_attempt=_on_attempt,
                sleep=self.sleep,
            )
            if turn != verify.TURN and not input_obj.get("skill") and res.get("ok") and res.get("session_id"):
                self._remember_session(cid, resolved_inv_id, res["session_id"])
            return res
        except StaleWorkerError:
            raise
        except Exception as e:  # the caller posts the error
            return {"type": "cinipal_result", "ok": False, "error": f"the agent turn crashed: {M.redact(e)}"}

    def _remember_session(self, cid: str, inv_id: str | None, session_id: str) -> None:
        """Keep the newest agent session, also for a task that resumes it after a restart."""
        if self.sessions.get(cid) == session_id:
            return
        self.sessions[cid] = session_id
        if not inv_id:
            return
        with self.lock:
            row_id = self.session_rows.get(inv_id)
        if row_id:
            store_sessions.set_agent_session_id(self.store, self.org_id, row_id, session_id)
        store_tasks.set_agent_session(self.store, self.org_id, inv_id, session_id)

    # ---------- point 1: a new channel ----------

    def intake_rules(self) -> list[IntakeRule]:
        try:
            rows = store_intake.list_intake_rules(self.store, self.org_id)
            return [
                IntakeRule(row["pattern"], row["channel_type"], row["action"], row["auto_deploy"], row["id"])
                for row in rows
            ] or [default_intake_rule(PREFIX)]
        except Exception as e:
            print(f"intake rule lookup failed: {M.redact(e)}", flush=True)
            return [default_intake_rule(PREFIX)]

    def _claim_channel_intake(self, cid: str) -> bool:
        with self.lock:
            if cid in self.seen_channels:
                return False
            self.seen_channels.add(cid)
            return True

    def matching_alert_filter(self, name: str) -> dict | None:
        """First configured alert filter whose Slack channel pattern owns this channel."""
        try:
            rows = store_alerts.list_filters(self.store, self.org_id)
        except Exception as e:
            print(f"alert filter lookup failed: {M.redact(e)}", flush=True)
            return None
        for row in rows:
            pattern = str(row.get("slack_channel_pattern") or "").strip()
            if pattern and channel_pattern_matches(pattern, name):
                return row
        return None

    def uses_triage_for_channel(self, name: str) -> bool:
        """Watched alert channels triage first; unfiltered legacy incident channels stay deep.

        The locked legacy demo opens `inc-*` channels before alert-filter ingestion is
        configured. Those keep the old always-deep path. A channel outside the legacy
        prefix reached this point only through an explicit watched pattern or auto-join,
        so it is an alert channel. Once a filter explicitly owns even the legacy pattern,
        that filter opts the channel into triage; `handle_pages` remains the deep path.
        """
        row = self.matching_alert_filter(name)
        if row is not None:
            if row.get("level") != "investigate" or not bool(row.get("auto_investigate", True)):
                return False
            return depth.starts_with_triage(effective_filter_mode(row.get("level"), row.get("mode")))
        return not name.startswith(PREFIX)

    def investigation_mode_for(self, name: str, alert_route: dict | None = None) -> str:
        """Depth mode for this alert: Handle pages and Always deep skip triage."""
        route = alert_route or {}
        if route.get("filter_mode") in FILTER_MODES:
            return str(route["filter_mode"])
        if route.get("deep_path") or route.get("filter_level") == "handle_pages":
            return "always_deep"
        fid = str(route.get("filter_id") or "")
        if fid:
            try:
                for row in store_alerts.list_filters(self.store, self.org_id):
                    if str(row.get("id") or "") == fid:
                        return effective_filter_mode(row.get("level"), row.get("mode"))
            except Exception as e:
                print(f"alert filter mode lookup failed: {M.redact(e)}", flush=True)
        row = self.matching_alert_filter(name) if name else None
        if row is not None:
            return effective_filter_mode(row.get("level"), row.get("mode"))
        if name.startswith(PREFIX):
            return "always_deep"
        return "adaptive"

    def record_investigation_depth(
        self, inv_id: str, mode: str, *, escalated: bool = False,
    ) -> None:
        store_investigations.update_investigation(
            self.store,
            self.org_id,
            inv_id,
            investigation_mode=mode,
            metered_as=depth.metered_as_for(mode, escalated=escalated),
        )

    def _start_channel_investigation(self, cid: str, name: str, *, already_joined: bool = False) -> None:
        if not name.startswith(PREFIX + "preflight-") and self._setup_gate_open(cid):
            return
        if name.startswith(PREFIX + "preflight-"):
            target = self.run_preflight
        elif self.uses_triage_for_channel(name):
            target = self.run_triage_incident
        else:
            target = self.run_incident
        if already_joined:
            self.start(target, cid, name, True)
        else:
            self.start(target, cid, name)

    def on_channel_created(self, channel: dict) -> None:
        cid, name = channel.get("id", ""), channel.get("name", "")
        if not cid or not name:
            return
        with self.lock:
            self.names[cid] = name
            if cid in self.created_channels:
                return
            self.created_channels.add(cid)

        rules = self.intake_rules()
        custom_rules = rules[0].id is not None
        rule = match_intake_rule(name, rules, auto_deploy_only=True) if custom_rules else None
        manual_rule = custom_rules and rule is None and match_intake_rule(name, rules) is not None
        matched_pattern = rule.pattern if rule else None
        if not custom_rules:
            # Keep the M05-03 filter patterns (including their legacy prefix fallback).
            matched_pattern = self.matching_channel_pattern(name)
        elif rule is None and not manual_rule:
            # A custom rule controls its own channels; use only explicit M05 patterns elsewhere.
            matched_pattern = self.matching_channel_pattern(name, default_pattern="")
        auto_joined = self.channel_auto_joined(cid)
        self.events.add(
            cid,
            "channel_seen",
            {
                "name": name,
                "creator": channel.get("creator"),
                "matched_pattern": matched_pattern or "",
                "auto_join": auto_joined,
            },
        )
        if manual_rule or (matched_pattern is None and not auto_joined):
            return
        if not self._claim_channel_intake(cid):
            return
        if rule is not None and not should_investigate(rule):
            self.start(self.join, cid)
        else:
            self._start_channel_investigation(cid, name)

    def on_member_joined_channel(self, event: dict) -> None:
        cid = event.get("channel")
        if event.get("user") != self.bot_user_id or not cid:
            return
        with self.lock:
            if cid in self.seen_channels:
                return
        try:
            name = self.channel_name(cid)
        except Exception as e:
            print(f"invite channel lookup failed: {M.redact(e)}", flush=True)
            return
        if not name:
            return
        rule = match_intake_rule(name, self.intake_rules())
        if rule is not None and should_investigate(rule) and self._claim_channel_intake(cid):
            self._start_channel_investigation(cid, name, already_joined=True)

    def join(self, cid: str) -> None:
        res = self.join_manager.join_channel(self.client, cid)
        if res.get("joined"):
            self.events.add(cid, "bot_joined", {"bot_user_id": self.bot_user_id})

    # ---------- points 2 to 5: investigate ----------

    def wait_for_alert(self, cid: str) -> tuple[str, dict]:
        """Point 2: wait up to 20 s for the first message of the incident tool."""
        deadline = time.time() + ALERT_WAIT_SECONDS
        while time.time() < deadline:
            msgs = self.client.conversations_history(channel=cid, limit=50).get("messages", [])
            for m in reversed(msgs):  # oldest first
                if m.get("subtype") in SKIP_SUBTYPES or m.get("bot_id") == self.bot_id:
                    continue
                if m.get("user") == self.bot_user_id:
                    continue
                blocks = m.get("blocks") or ()
                alert_record_id = next((block["block_id"].partition(":")[2] for block in blocks
                                        if block.get("block_id", "").startswith("cinipal_alert_record:")), None)
                for block in blocks:
                    key, _, route = block.get("block_id", "").partition(":")
                    if key != FILTER_ROUTE_BLOCK:
                        continue
                    fid, _, level = route.partition(":")
                    if level in ("investigate", "handle_pages"):
                        try:
                            fid = str(uuid.UUID(fid))
                        except ValueError:
                            continue
                        alert_rule = None
                        mode = "always_deep" if level == "handle_pages" else "adaptive"
                        try:
                            for row in store_alerts.list_filters(self.store, self.org_id):
                                if str(row.get("id") or "") == fid:
                                    alert_rule = (row.get("conditions") or {}).get("alert_rule")
                                    mode = effective_filter_mode(level, row.get("mode"))
                                    break
                        except Exception as e:
                            print(f"alert filter mode lookup failed: {M.redact(e)}", flush=True)
                        route_data = {
                            "filter_id": fid, "filter_level": level, "deep_path": level == "handle_pages",
                            "filter_mode": mode, "alert_message_ts": m.get("ts") or "",
                        }
                        if alert_rule:
                            route_data["alert_rule"] = alert_rule
                        if alert_record_id:
                            route_data["alert_record_id"] = alert_record_id
                        return m.get("text", ""), route_data
                route = {"alert_message_ts": m.get("ts") or ""}
                if alert_record_id:
                    route["alert_record_id"] = alert_record_id
                return m.get("text", ""), route
            time.sleep(2)
        return "", {}

    def linked_runbook_input(self, alert_text: str, *, rule: str | None = None) -> dict | None:
        """The alert-linked runbook for an investigate input, capped per file at 20,000 chars."""
        rule = rule or kb.alert_rule_from_text(alert_text)
        if not rule:
            return None
        try:
            linked = store_knowledge.linked_document_for_alert(self.store, self.org_id, rule)
        except Exception as e:
            print(f"knowledge alert-link lookup failed: {M.redact(e)}", flush=True)
            return None
        if not linked:
            return None
        return {
            "alert_rule": rule,
            "path": linked["path"],
            "title": linked.get("title") or "",
            "text": str(linked.get("text") or ""),
        }

    def memory_input(self, *queries: str | None) -> list[dict]:
        memories = {}
        try:
            for query in filter(None, queries):
                for hit in store_knowledge.search_documents(self.store, self.org_id, query, kind="memory"):
                    path = hit["path"]
                    if path in memories:
                        continue
                    body = store_knowledge.get_published_document_body(self.store, self.org_id, path)
                    if body:
                        memories[path] = {"path": path, "title": hit["title"], "text": body[:4000]}
                    if len(memories) == 5:
                        return list(memories.values())
        except Exception as e:
            print(f"memory lookup failed: {M.redact(e)}", flush=True)
        return list(memories.values())

    # ---------- alert triage, verdicts and reuse (M05-04) ----------

    def _iso_datetime(self, value) -> str:
        return value.isoformat() if hasattr(value, "isoformat") else str(value or "")

    def _investigation_permalink(self, row: dict) -> str:
        cid = str(row.get("slack_channel_id") or "")
        thread_ts = str(row.get("thread_ts") or "")
        if cid and not thread_ts and row.get("id"):
            try:
                posted = store_events.list_events(
                    self.store, self.org_id, investigation_id=row["id"], event_type="root_cause_posted"
                )
                if posted:
                    thread_ts = str((posted[-1].get("data") or {}).get("message_ts") or "")
            except Exception as e:
                print(f"root-cause link lookup failed: {M.redact(e)}", flush=True)
        if cid and thread_ts:
            return f"https://app.slack.com/archives/{cid}/p{thread_ts.replace('.', '')}"
        base = os.environ.get("WEB_APP_URL", "").strip().rstrip("/")
        if base and row.get("id"):
            return f"{base}/investigations/{row['id']}"
        return ""

    def _latest_analysis_result(self, investigation_id: str) -> tuple[dict | None, str]:
        entries = store_ledger.list_ledger_entries(
            self.store, self.org_id, investigation_id, kind="analysis"
        )
        for entry in reversed(entries):
            payload = entry.get("payload") or {}
            result = triage.result_from_analysis_payload(payload)
            if result is not None:
                return result, str(payload.get("turn") or "")
        return None, ""

    def _finding_for_investigation(self, row: dict) -> dict | None:
        result, turn = self._latest_analysis_result(row["id"])
        key = triage.reusable_root_cause_key(row.get("root_cause_key"))
        if not key and result is not None:
            key = triage.reusable_root_cause_key(triage.root_cause_key(result))
        kb_id = triage.kb_entry_id(result)
        if not key and not kb_id:
            return None
        created = self._iso_datetime(row.get("created_at"))
        label = str(row.get("name") or f"investigation {row['id'][:8]}")
        return {
            **row,
            "investigation_id": row["id"],
            "root_cause_key": key,
            "created_at": created,
            "date": created[:10],
            "label": label,
            "link": self._investigation_permalink(row),
            "fixes": triage.fixes_of_result(result),
            "summary": str((result or {}).get("summary") or ((result or {}).get("root_cause") or {}).get("summary") or ""),
            "kb_entry_id": kb_id,
            "analysis_turn": turn,
        }

    def earlier_findings(self, *, exclude_id: str | None = None, limit: int = 50) -> list[dict]:
        """Reusable earlier findings for the triage model, keyed by stored investigation ids."""
        try:
            rows = store_investigations.list_root_cause_candidates(self.store, self.org_id, limit=limit)
        except Exception as e:
            print(f"root-cause candidate lookup failed: {M.redact(e)}", flush=True)
            return []
        findings = []
        for row in rows:
            if row["id"] == exclude_id:
                continue
            finding = self._finding_for_investigation(row)
            if finding is not None:
                findings.append(finding)
        return findings

    def _triage_input(
        self,
        cid: str,
        name: str,
        alert_text: str,
        inv_id: str,
        alert_route: dict,
        findings: list[dict],
    ) -> dict:
        available_actions = [
            row.name
            for row in agent_visible_tools(
                self.org_id,
                task_id=inv_id,
                policies=self.policy_store,
                registry=self.tool_registry,
                kind=ToolKind.WRITE,
                override_task_id=cid,
                override_lookup=self.tool_overrides.get,
                connection_store=self.connection_store,
                has_write_credential=self._has_write_credential,
            )
        ]
        input_obj = {
            "incident_id": cid,
            "channel_name": name,
            "alert_text": alert_text,
            "started_at": now_iso(),
            "available_actions": available_actions,
            "available_skills": self.skill_discovery_block(),
            "instruction_layers": self.instruction_layers(cid, inv_id),
            "earlier_findings": [
                {
                    "investigation_id": finding["investigation_id"],
                    "root_cause_key": finding["root_cause_key"],
                    "created_at": finding["created_at"],
                    "fixes": finding["fixes"],
                    "summary": finding["summary"],
                    "kb_entry_id": finding["kb_entry_id"],
                }
                for finding in findings
            ],
            **(alert_route or {}),
        }
        alert_name = alert_route.get("alert_rule") or kb.alert_rule_from_text(alert_text)
        if alert_name:
            input_obj["alert_name"] = alert_name
        linked_runbook = self.linked_runbook_input(alert_text, rule=alert_route.get("alert_rule"))
        if linked_runbook:
            input_obj["linked_runbook"] = linked_runbook
        if alert_name:
            input_obj["linked_knowledge"] = store_knowledge.linked_documents_for_alert(self.store, self.org_id, alert_name)
        memories = self.memory_input(alert_name)
        if memories:
            input_obj["memories"] = memories
        self._add_page_criteria(input_obj, inv_id)
        return input_obj

    def run_standalone_triage(self, inv_id: str, name: str, text: str, mode: str) -> dict:
        inputs = self._triage_input(inv_id, name, text, inv_id, {"filter_mode": mode}, self.earlier_findings(exclude_id=inv_id))
        result = self.agent_turn(inv_id, "triage", "", inputs, investigation_id=inv_id) or {}
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error") or "Triage failed"}
        body = verify.redact_result(result.get("result") or {})
        outcome = body.get("outcome")
        if outcome in ("silence", "group", "route", "deeper"):
            store_investigations.set_triage_outcome(self.store, self.org_id, inv_id, outcome, M.redact(body.get("reason") or ""))
        self.events.add(inv_id, "triage_posted", {"outcome": outcome, "investigation_mode": mode}, investigation_id=inv_id)
        if mode == "adaptive" and depth.triage_should_escalate(body):
            return {"ok": True, "triage_only": False}
        summary = str(body.get("summary") or body.get("reason") or body.get("verdict") or "Triage completed")
        milestones.record_report_revision(self.store, self.org_id, inv_id,
                                          {"root_cause": {"summary": summary}}, reason="initial")
        session = store_sessions.get_latest_session(self.store, self.org_id, inv_id)
        if session and session["status"] == "running":
            if result.get("session_id"):
                store_sessions.set_agent_session_id(self.store, self.org_id, session["id"], result["session_id"])
            store_sessions.transition_session(self.store, self.org_id, session["id"], "idle")
        store_investigations.complete_channel_less(self.store, self.org_id, inv_id)
        return {"ok": True, "triage_only": True}

    def _alert_record_from_text(self, alert_text, route):
        reference = route.get("alert_record_id")
        if not reference:
            match = re.search(r"(?im)^\s*\*?Fingerprint\*?:\s*`?([\w.:-]+)", alert_text)
            reference = match[1] if match else None
        return store_alerts.find_alert(self.store, self.org_id, reference) if reference else None

    def _paging_context(self, inv_id):
        inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) or {}
        reference = inv.get("alert_record_id")
        alert = store_alerts.find_alert(self.store, self.org_id, reference) if reference else None
        labels = (alert or {}).get("labels") or {}
        page_id = labels.get("page_id") or labels.get("pagerduty_incident_id") or ""
        return alert, page_id if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(page_id)) else None

    def _add_page_criteria(self, input_obj, inv_id):
        alert, page_id = self._paging_context(inv_id)
        if page_id and alert.get("alert_time"):
            criteria = store_decisions.criteria_at(self.store, self.org_id, alert["alert_time"])
            input_obj["escalation_criteria"] = criteria["text"] if criteria else ""
            connection = store_paging.get_connection(self.store, self.org_id) or {}
            if (connection.get("live_enabled") and input_obj.get("filter_level") == "handle_pages"
                    and not store_paging.get_hold(self.store, self.org_id, page_id)):
                try:
                    adapter = self.get_paging_adapter()
                    if adapter:
                        route_incoming_page(adapter, page_id, store=self.store, org_id=self.org_id,
                                            filter_level="handle_pages", now=self._action_clock())
                except Exception as exc:
                    print(f"paging state lookup failed: {M.redact(exc)}", flush=True)

    def _record_page_recommendation(self, cid, inv_id, body):
        alert, page_id = self._paging_context(inv_id)
        if not page_id or not alert.get("alert_time"):
            return
        row = recommend_page_decision(
            self.store, self.org_id, inv_id, alert_id=alert["id"], page_id=page_id,
            fired_at=alert["alert_time"], recommendation=body.get("decision"),
            channel_id=cid, clock=self._action_clock,
        )
        if row is not None:
            proposal = row.get("approval_request_id")
            approval_url = self.approval_web_url(str(proposal)) if proposal else None
            self.post_for_investigation(cid, inv_id, M.paging_decision_message(row, inv_id, approval_url=approval_url))

    def _apply_alert_verdict(self, cid, inv_id, verdict):
        shades = {"address_now": "red_circle", "address_soon": "large_orange_circle",
                  "alert_needs_update": "white_circle"}
        row = store_investigations.get_investigation(self.store, self.org_id, inv_id) or {}
        stamp = row.get("thread_ts")
        if verdict not in shades or not stamp or row.get("trigger_source") != "alert":
            return
        previous = store_events.list_events(self.store, self.org_id, investigation_id=inv_id, event_type="alert_verdict")
        prior_name = shades.get((previous[-1].get("data") or {}).get("verdict")) if previous else None
        try:
            if prior_name and prior_name != shades[verdict]:
                self.client.reactions_remove(channel=cid, timestamp=stamp, name=prior_name)
            if prior_name != shades[verdict]:
                self.client.reactions_add(channel=cid, timestamp=stamp, name=shades[verdict])
            self.events.add(cid, "alert_verdict", {"verdict": verdict, "thread_ts": stamp}, investigation_id=inv_id)
        except Exception as exc:
            print(f"alert verdict reaction failed: {M.redact(exc)}", flush=True)

    def run_triage_incident(self, cid: str, name: str, already_joined: bool = False) -> None:
        """Run the cheap read-only triage turn and post exactly one verdict in the alert thread."""
        if spend.org_limit_reached(self.store, self.org_id, clock=self._action_clock):
            self.post(cid, M.ask_problem_message("The organization spending limit has been reached."))
            return
        try:
            if not already_joined:
                self.join(cid)
            alert_text, alert_route = self.wait_for_alert(cid)
        except Exception as e:
            self.fail(cid, "I could not start triage on this alert.", str(e))
            return
        mode = self.investigation_mode_for(name, alert_route)
        if alert_route.get("deep_path") or mode == "always_deep":
            self.run_incident(cid, name, True, prefetched_alert=(alert_text, alert_route))
            return
        thread_ts = str(alert_route.get("alert_message_ts") or "")
        if not alert_text or not thread_ts:
            self.events.add(cid, "triage_failed", {"reason": "no_alert_message"})
            return

        alert = self._alert_record_from_text(alert_text, alert_route)
        if alert and alert.get("investigation_id"):
            inv_id = alert["investigation_id"]
            store_investigations.update_investigation(
                self.store, self.org_id, inv_id, slack_channel_id=cid, thread_ts=thread_ts,
            )
            with self.lock:
                self.investigations[(cid, thread_ts)] = inv_id
        else:
            inv_id = self.ensure_investigation(
                cid, thread_ts, trigger_class="auto", trigger_source="alert", origin="slack", name=name,
            )
        if store_events.list_events(self.store, self.org_id, investigation_id=inv_id, event_type="triage_posted"):
            return
        self.record_investigation_depth(inv_id, mode, escalated=False)

        budget_res = self._check_budget("triage")
        if budget_res.refused:
            self.events.add(cid, "triage_refused", {
                "reason": "budget_exceeded",
                "budget_class": budget_res.budget_class,
                "window": budget_res.window,
                "limit": budget_res.limit,
                "count": budget_res.count,
                "resets_at": budget_res.to_dict()["resets_at"],
            }, investigation_id=inv_id)
            try:
                self.reply(cid, thread_ts, M.budget_refused_message(
                    budget_class=budget_res.budget_class,
                    window=budget_res.window or "hour",
                    limit=budget_res.limit or 0,
                    resets_at_iso=budget_res.to_dict()["resets_at"],
                ))
            except Exception as e:
                print(f"could not post triage budget refusal: {M.redact(e)}", flush=True)
            return

        volume_name = f"cinipal-agent-state-{cid}"
        store_investigations.assign_sandbox(self.store, self.org_id, inv_id, volume_name)
        store_ledger.append_ledger_entry(
            self.store, self.org_id, inv_id, "sandbox", {"volume_name": volume_name}
        )
        store_ledger.append_ledger_entry(
            self.store, self.org_id, inv_id, "message", {"role": "alert", "text": alert_text, **alert_route}
        )
        try:
            sess = store_sessions.create_session(
                self.store,
                self.org_id,
                inv_id,
                status="running",
                started_by="alert",
            )
        except store_sessions.SessionCapacityError as exc:
            self.reply(cid, thread_ts, M.ask_problem_message(str(exc)))
            return
        with self.lock:
            self.session_rows[inv_id] = sess["id"]

        findings = self.earlier_findings(exclude_id=inv_id)
        input_obj = self._triage_input(cid, name, alert_text, inv_id, alert_route, findings)
        self.events.add(cid, "triage_input", {
            "alert_rule": kb.alert_rule_from_text(alert_text),
            "earlier_finding_ids": [finding["investigation_id"] for finding in findings],
            **(alert_route or {}),
        }, investigation_id=inv_id)
        result = self.agent_turn(cid, "triage", "", input_obj, investigation_id=inv_id)
        if result is None:
            self._transition_session(inv_id, "failed")
            self.events.add(cid, "triage_failed", {"reason": "agent_turn_failed"}, investigation_id=inv_id)
            return
        self._transition_session(inv_id, "idle")
        body = result.get("result") or {}
        verdict = str(body.get("verdict") or "")
        if verdict not in triage.VERDICTS:
            self.events.add(cid, "triage_failed", {"reason": "invalid_verdict", "verdict": verdict}, investigation_id=inv_id)
            return

        key = triage.clean_root_cause_key(triage.root_cause_key(body))
        reuse_key = triage.reusable_root_cause_key(key)
        if key:
            store_investigations.update_investigation(self.store, self.org_id, inv_id, root_cause_key=key)
        candidates = list(findings)
        candidate_ids = {finding["investigation_id"] for finding in candidates}
        if reuse_key:
            try:
                for row in store_investigations.list_by_root_cause_key(self.store, self.org_id, reuse_key):
                    if row["id"] == inv_id or row["id"] in candidate_ids:
                        continue
                    finding = self._finding_for_investigation(row)
                    if finding is not None:
                        candidates.append(finding)
                        candidate_ids.add(row["id"])
            except Exception as e:
                print(f"exact root-cause lookup failed: {M.redact(e)}", flush=True)
        reused = triage.find_reuse(candidates, reuse_key, body.get("matched_finding"), exclude_id=inv_id)

        store_ledger.append_ledger_entry(
            self.store,
            self.org_id,
            inv_id,
            "analysis",
            {"turn": "triage", "result": body},
        )
        if reused and alert:
            store_alerts.link_answer(self.store, self.org_id, alert["id"], reused["investigation_id"], "shared_root_cause")
        text, blocks = M.triage_message(body, inv_id, reused_finding=reused)
        try:
            message_ts = self.reply(cid, thread_ts, (text, blocks))
        except Exception as e:
            self.fail(cid, "I could not post the triage verdict.", str(e))
            return
        self.events.add(cid, "triage_posted", {
            "message_ts": message_ts,
            "thread_ts": thread_ts,
            "verdict": verdict,
            "root_cause_key": key,
            "matched_finding": body.get("matched_finding"),
            "reused_investigation_id": (reused or {}).get("investigation_id"),
            "investigation_mode": mode,
            "metered_as": "triage",
        }, investigation_id=inv_id)
        outcome = body.get("outcome")
        if outcome in ("silence", "group", "route", "deeper"):
            store_investigations.set_triage_outcome(self.store, self.org_id, inv_id, outcome, M.redact(body.get("reason") or ""))
        self._apply_alert_verdict(cid, inv_id, verdict)
        if not depth.triage_should_escalate(body) or reused:
            self._record_page_recommendation(cid, inv_id, body)
        if mode == "adaptive" and not reused and depth.triage_should_escalate(body):
            self._continue_triage_investigation(
                cid, inv_id, user_id="", actor=None, click_id="", auto=True,
            )

    def run_incident(
        self,
        cid: str,
        name: str,
        already_joined: bool = False,
        *,
        rerun: dict | None = None,
        escalation: dict | None = None,
        prefetched_alert: tuple[str, dict] | None = None,
    ) -> None:
        """`rerun` is a Reinvestigate click; `escalation` continues one triage investigation."""
        if not escalation and spend.org_limit_reached(self.store, self.org_id, clock=self._action_clock):
            self.post(cid, M.ask_problem_message("The organization spending limit has been reached."))
            return
        judge_user = self.get_judge_starter(cid) if self.get_judge_starter and not rerun and not escalation else None
        requester = (rerun or escalation or {}).get("user_id") or judge_user
        actor = None
        if escalation:
            actor = escalation["actor"]
            if escalation.get("auto"):
                trigger_source = "alert"
                trigger_class = metering.classify_trigger(trigger_source, None)
                starter_id = None
                principal = None
            else:
                trigger_source = "slack_mention"
                trigger_class = metering.classify_trigger(trigger_source, actor)
                starter_id = metering.resolve_starter_id(trigger_class, actor, fallback_starter_id=requester)
                principal = actor if actor is not None else starter_id
        elif rerun:
            actor = rerun["actor"]
            trigger_source = "slack_mention"
            trigger_class = metering.classify_trigger(trigger_source, actor)
            starter_id = metering.resolve_starter_id(trigger_class, actor, fallback_starter_id=requester)
            principal = actor if actor is not None else starter_id
        elif judge_user:
            if self.actor_client is not None:
                _, actor, _ = self.resolve_slack_actor(judge_user)
                if actor is not None and (actor.is_bot or not actor.mapped):
                    actor = None
            trigger_source = "judge"
            trigger_class = metering.classify_trigger(trigger_source, actor)
            starter_id = metering.resolve_starter_id(
                trigger_class, actor, fallback_starter_id=judge_user
            )
            principal = actor if actor is not None else starter_id
        else:
            trigger_source = "alert"
            trigger_class = metering.classify_trigger(trigger_source, None)
            starter_id = None
            principal = None

        cap_surface = "incident" if trigger_class == "human" else trigger_source
        cap_decision = caps.check_cap(
            self.store,
            self.org_id,
            trigger_class,
            surface=cap_surface,
            starter_id=starter_id,
        )
        if not cap_decision.allowed and cap_decision.reason == "cap_monthly":
            resets_iso = (
                cap_decision.resets_at.astimezone(timezone.utc).isoformat(timespec="seconds")
                if cap_decision.resets_at is not None
                else None
            )
            self.events.add(cid, "investigation_refused", {
                "reason": cap_decision.reason,
                "scope_type": cap_decision.scope_type,
                "scope_id": cap_decision.scope_id,
                "window": cap_decision.window,
                "resets_at": resets_iso,
                "trigger_class": trigger_class,
                "trigger_source": trigger_source,
            })
            try:
                if not already_joined:
                    self.join(cid)
                self.post(cid, M.cap_refused_message(
                    reason=cap_decision.reason or "cap_monthly",
                    resets_at_iso=resets_iso,
                    manual=(trigger_class == "human"),
                ))
            except Exception as e:
                print(f"could not post cap refusal in {cid}: {M.redact(e)}", flush=True)
            if trigger_class == "auto":
                self._escalate_alert(
                    cid,
                    reason=limits.ESCALATE_REASON_LIMIT_REACHED,
                    limit_result=None,
                    trigger_source=trigger_source,
                )
            return

        linked_alert = None
        if not escalation and not rerun and (prefetched_alert is not None or self.matching_alert_filter(name)):
            if prefetched_alert is None:
                try:
                    if not already_joined:
                        self.join(cid)
                        already_joined = True
                    prefetched_alert = self.wait_for_alert(cid)
                except Exception as exc:
                    self.fail(cid, "I could not read the triggering alert.", str(exc))
                    return
            linked_alert = self._alert_record_from_text(*prefetched_alert)
        if escalation:
            inv_id = escalation["investigation_id"]
        elif rerun:
            # A channel has one (cid, "") investigation; a re-run has no thread, so it posts in the channel.
            inv_id = store_investigations.create_investigation(
                self.store,
                self.org_id,
                owner_id=starter_id,
                slack_channel_id=cid,
                trigger_class=trigger_class,
                trigger_source=trigger_source,
                starter_id=starter_id,
                parent_investigation_id=rerun["parent_id"],
                parent_id=rerun["parent_id"],
                reinvestigation_of=rerun["parent_id"],
                origin="slack",
                name=name,
            )["id"]
            store_feedback.link_investigation_lineage(self.store, self.org_id, rerun["parent_id"], inv_id)
        elif linked_alert and linked_alert.get("investigation_id"):
            inv_id = linked_alert["investigation_id"]
            thread_ts = prefetched_alert[1].get("alert_message_ts") or ""
            store_investigations.update_investigation(
                self.store, self.org_id, inv_id, slack_channel_id=cid, thread_ts=thread_ts,
            )
            with self.lock:
                self.investigations[(cid, thread_ts)] = inv_id
        else:
            inv_id = self.ensure_investigation(
                cid,
                "",
                owner_id=starter_id,
                trigger_class=trigger_class,
                trigger_source=trigger_source,
                starter_id=starter_id,
                origin="slack",
                name=name,
            )
        decision = limits.check_before_start(
            self.limit_store,
            self.org_id,
            trigger_class,
            principal,
            investigation_id=inv_id,
            trigger_source=trigger_source,
            starter_id=starter_id,
        )
        if decision.refused:
            self.events.add(
                cid,
                "investigation_refused",
                {
                    "reason": decision.reason,
                    "scope": decision.scope,
                    "scope_id": decision.scope_id,
                    "window": decision.window,
                    "resets_at": decision.to_dict()["resets_at"],
                    "limit_value": decision.limit_value,
                    "used": decision.used,
                    "state": decision.state,
                    "trigger_class": trigger_class,
                    "trigger_source": trigger_source,
                    "starter_id": starter_id,
                },
                investigation_id=inv_id,
            )
            route = limits.analysis_route({
                "trigger_class": trigger_class,
                "trigger_source": trigger_source,
                "decision": decision,
            })
            refusal_text = limits.format_refusal_text(decision)
            try:
                if not already_joined:
                    self.join(cid)
            except Exception as e:
                print(f"join before refusal notice failed: {M.redact(e)}", flush=True)
            if trigger_class == "human" and requester:
                self.ephemeral(cid, requester, refusal_text)
            elif route.is_escalate:
                self._escalate_alert(
                    cid,
                    reason=route.reason or limits.ESCALATE_REASON_LIMIT_REACHED,
                    limit_result=decision,
                    investigation_id=inv_id,
                    trigger_source=trigger_source,
                )
            else:
                try:
                    self.post(cid, M.limit_refused_message(refusal_text))
                except Exception as e:
                    print(f"could not post refusal message: {M.redact(e)}", flush=True)
            return
        if decision.is_unavailable:
            try:
                self.events.add(
                    cid,
                    "limit_check_unavailable",
                    {
                        "trigger_class": trigger_class,
                        "trigger_source": trigger_source,
                        "starter_id": starter_id,
                        "error": decision.error,
                    },
                    investigation_id=inv_id,
                )
            except Exception as e:
                print(f"could not log limit_check_unavailable: {M.redact(e)}", flush=True)
        budget_res = self._check_budget("investigate")
        if budget_res.refused:
            self.events.add(
                cid,
                "investigation_refused",
                {
                    "reason": "budget_exceeded",
                    "budget_class": budget_res.budget_class,
                    "window": budget_res.window,
                    "limit": budget_res.limit,
                    "count": budget_res.count,
                    "resets_at": budget_res.to_dict()["resets_at"],
                    "turn": "investigate",
                    "trigger_class": trigger_class,
                    "trigger_source": trigger_source,
                    "starter_id": starter_id,
                },
                investigation_id=inv_id,
            )
            try:
                if not already_joined:
                    self.join(cid)
            except Exception as e:
                print(f"join before budget refusal notice failed: {M.redact(e)}", flush=True)
            try:
                self.post(
                    cid,
                    M.budget_refused_message(
                        budget_class=budget_res.budget_class,
                        window=budget_res.window or "hour",
                        limit=budget_res.limit or 0,
                        resets_at_iso=budget_res.to_dict()["resets_at"],
                    ),
                )
            except Exception as e:
                print(f"could not post budget refusal message: {M.redact(e)}", flush=True)
            return
        if not decision.reserved or self.limit_store is not self.store:
            try:
                metering.record_investigation_unit(
                    self.store,
                    self.org_id,
                    inv_id,
                    trigger_class=trigger_class,
                    trigger_source=trigger_source,
                    starter_id=starter_id,
                    cap_notifier=self.cap_notifier,
                )
            except metering.DuplicateInvestigationUnitError:
                pass
            except Exception as e:
                if not decision.is_unavailable:
                    raise
                print(f"metering unit skipped during fail-open: {M.redact(e)}", flush=True)
        else:
            try:
                self.cap_notifier.check_and_notify(
                    self.org_id,
                    trigger_class=trigger_class,
                    scopes=store_limits.scopes_for_unit(self.org_id, trigger_class, starter_id=starter_id),
                )
            except Exception as e:
                print(f"cap notification check failed: {M.redact(e)}", flush=True)
        volume_name = f"cinipal-agent-state-{cid}"
        store_investigations.assign_sandbox(self.store, self.org_id, inv_id, volume_name)
        store_ledger.append_ledger_entry(
            self.store, self.org_id, inv_id, "sandbox", {"volume_name": volume_name}
        )
        if rerun:
            with self.lock:
                self.investigations[(cid, "")] = inv_id
        try:
            if not already_joined and not escalation:
                self.join(cid)
            if not escalation:
                self.post(cid, M.ack_message(), proactive=True)
            if escalation:
                alert_text = escalation["alert_text"]
                alert_route = escalation.get("alert_route") or {}
            elif rerun:
                alert_text = rerun["alert_text"]
                alert_route = {}
            elif prefetched_alert is not None:
                alert_text, alert_route = prefetched_alert
                alert_text = alert_text or f"(no alert message found in {ALERT_WAIT_SECONDS} s) channel {name}"
            else:
                alert_text, alert_route = self.wait_for_alert(cid)
                alert_text = alert_text or f"(no alert message found in {ALERT_WAIT_SECONDS} s) channel {name}"
            if not escalation:
                store_ledger.append_ledger_entry(
                    self.store, self.org_id, inv_id, "message", {"role": "alert", "text": alert_text, **alert_route}
                )
            existing = store_investigations.get_investigation(self.store, self.org_id, inv_id) or {}
            mode = str(existing.get("investigation_mode") or "") or self.investigation_mode_for(name, alert_route)
            self.record_investigation_depth(inv_id, mode, escalated=bool(escalation) or mode == "always_deep")
            status_ts = (
                escalation["status_ts"] if escalation
                else self.ensure_summary(cid, "Starting the investigation...", investigation_id=inv_id)
            )
        except Exception as e:
            self.fail(cid, "I could not start on this incident.", str(e))
            return

        started_by = "human" if trigger_class == "human" else "alert"
        try:
            sess = store_sessions.create_session(
                self.store,
                self.org_id,
                inv_id,
                status="running",
                owner_user_id=starter_id,
                started_by=started_by,
            )
        except store_sessions.SessionCapacityError as exc:
            self.post(cid, M.ask_problem_message(str(exc)))
            return
        with self.lock:
            self.session_rows[inv_id] = sess["id"]
            if starter_id:
                self.session_owners[cid] = starter_id

        self.workflow.submit_investigate(
            investigation_id=inv_id,
            cid=cid,
            channel_name=name,
            alert_text=alert_text,
            status_ts=status_ts,
            session_row_id=sess["id"],
            alert_route=alert_route,
        ).get_result()

    def _run_investigate_step(
        self,
        cid: str,
        name: str,
        alert_text: str,
        status_ts: str,
        inv_id: str,
        step_run: dict,
        alert_route: dict | None = None,
    ) -> dict:
        if step_run.get("attempt", 1) > 1:
            agent.remove_volume_agents(agent.state_volume(cid))
        available_actions = [
            row.name
            for row in agent_visible_tools(
                self.org_id,
                task_id=inv_id,
                policies=self.policy_store,
                registry=self.tool_registry,
                kind=ToolKind.WRITE,
                override_task_id=cid,
                override_lookup=self.tool_overrides.get,
                connection_store=self.connection_store,
                has_write_credential=self._has_write_credential,
            )
        ]
        input_obj = {
            "incident_id": cid,
            "channel_name": name,
            "alert_text": alert_text,
            "started_at": now_iso(),
            "available_actions": available_actions,
            "available_skills": self.skill_discovery_block(),
            "instruction_layers": self.instruction_layers(cid, inv_id),
            "requester": self._investigation_requester(inv_id),
            **(alert_route or {}),
        }
        alert_name = (alert_route or {}).get("alert_rule") or kb.alert_rule_from_text(alert_text)
        self._add_page_criteria(input_obj, inv_id)
        if alert_name:
            input_obj["alert_name"] = alert_name
        linked_runbook = self.linked_runbook_input(alert_text)
        if linked_runbook:
            input_obj["linked_runbook"] = linked_runbook
        memories = self.memory_input(alert_name)
        if memories:
            input_obj["memories"] = memories
        self.events.add(cid, "investigate_input", {
            "alert_rule": alert_name,
            "linked_runbook_path": linked_runbook.get("path") if linked_runbook else None,
            "linked_runbook_text": linked_runbook.get("text") if linked_runbook else "",
            "memories": memories,
            **(alert_route or {}),
            "instruction_layers": [
                {"layer": block["layer"], "sha256": store_knowledge.sha256_text(block["body"])}
                for block in input_obj["instruction_layers"]
            ],
        }, investigation_id=inv_id)
        result = self.agent_turn(cid, "investigate", status_ts, input_obj,
                                 investigation_id=inv_id)
        if result is None or not result.get("ok"):
            self._transition_session(inv_id, "failed")
            self._record_page_recommendation(cid, inv_id, {})
            milestones.refresh_milestones(self.store, self.org_id, inv_id)
            hook = self.on_investigate_failed
            inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) or {}
            if hook and not inv.get("parent_investigation_id"):  # a failed re-run ends no judge incident
                try:
                    hook(cid)
                except Exception as e:
                    print(f"the investigate-failed callback failed: {M.redact(e)}", flush=True)
            return {"ok": False}
        self._transition_session(inv_id, "idle")
        body = result.get("result") or {}
        if result.get("invoked_skills"):
            body = {**body, "invoked_skills": result["invoked_skills"]}
        return {"ok": True, "body": body, "turn_id": result.get("turn_id") or step_run.get("id")}

    def run_hypothesis_tests(
        self,
        cid: str,
        inv_id: str,
        *,
        channel_name: str = "",
        alert_text: str = "",
        status_ts: str | None = None,
        hypotheses: list[dict] | None = None,
        runner: Callable[[dict, str, str], dict] | None = None,
        max_parallel: int | None = None,
        round_num: int = 1,
        data_scope: list[str] | None = None,
    ) -> dict:
        """Test all open hypotheses for an investigation in parallel child runs (M07-02)."""
        limit = max_parallel if max_parallel is not None else parallel_tests.max_parallel_from_env()
        exec_runner = runner
        if exec_runner is None:
            def _flow_runner(input_obj: dict, cname: str, _child_run_id: str) -> dict:
                return agent_mod.run_turn(
                    cid,
                    "test",
                    input_obj,
                    lambda obj: self._record_helper_call(inv_id, "test", obj),
                    cname,
                    timeout=agent.TIMEOUT,
                    role="investigator",
                    org_id=self.org_id,
                    investigation_id=inv_id,
                )
            exec_runner = _flow_runner

        return parallel_tests.run_parallel_hypothesis_tests(
            self.store,
            self.org_id,
            inv_id,
            incident_id=cid,
            channel_name=channel_name or self.channel_name(cid),
            alert_text=alert_text,
            hypotheses=hypotheses,
            runner=exec_runner,
            max_parallel=limit,
            round_num=round_num,
            data_scope=data_scope,
            events=self.events,
            communicator=self.communicator,
            status_ts=status_ts,
            worker_id=self.workflow.worker_id,
            requester=self._investigation_requester(inv_id),
        )

    def _record_helper_call(self, inv_id: str, turn: str, obj: dict) -> None:
        if obj.get("type") != "cinipal_helper_call":
            return
        tool = obj.get("tool")
        if tool not in ("loki_query_range", "prom_query_range") or not isinstance(obj.get("args"), dict):
            return
        try:
            call_id = str(uuid.UUID(obj["call_id"]))
            started_at = datetime.fromisoformat(obj["started_at"])
            ended_at = datetime.fromisoformat(obj["ended_at"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return
        if started_at.tzinfo is None or ended_at.tzinfo is None or ended_at < started_at:
            return
        result_hash = obj.get("result_hash")
        if not isinstance(result_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", result_hash):
            result_hash = store_ledger.EMPTY_RESULT_HASH
        row_count = obj.get("row_count")
        if type(row_count) is not int or not (0 <= row_count < 2**31):
            return
        print(f"helper trail {inv_id} {turn} {call_id}", flush=True)
        store_ledger.record_tool_call(
            self.store, self.org_id, inv_id, call_id=call_id, turn=turn, tool=tool, args=obj["args"],
            started_at=started_at, ended_at=ended_at, result_hash=result_hash, row_count=row_count, fallback=True,
        )

    def _citation_sources(self, inv_id: str, items: list[dict]) -> list[dict | None]:
        rows = store_ledger.list_evidence_by_investigation(self.store, self.org_id, inv_id)
        _, sources = verify.prepare(items, rows)
        for item, row in zip(items, sources):
            if row is None or any(marker in row["query_text"] for marker in ("[redacted]", "[pii]")):
                continue
            datasource = "loki" if item["kind"] == "log" else "prometheus"
            pane = {
                "datasource": datasource,
                "queries": [{"refId": "A", "datasource": {"uid": datasource, "type": datasource},
                             "expr": row["query_text"]}],
                "range": {"from": str(int(row["range_start"].timestamp() * 1000)),
                          "to": str(int(row["range_end"].timestamp() * 1000))},
            }
            source_url = f"{M.GRAFANA_PUBLIC_URL}/explore?" + urlencode({
                "schemaVersion": 1, "panes": json.dumps({"citation": pane}, separators=(",", ":")),
            })
            if len(source_url) <= M.MAX_SECTION - 1200:
                row["source_url"] = source_url
        return sources

    def _run_post_root_cause_step(
        self,
        cid: str,
        inv_id: str,
        body: dict,
        session_row_id: str,
        _step_run: dict,
        turn_id: str | None = None,
    ) -> dict:
        try:
            skill_names = body.get("invoked_skills", ())
            body = verify.redact_result(body)
            body, causal_check = causal.apply_causal_consistency(
                body,
                store=self.store,
                org_id=self.org_id,
                investigation_id=inv_id,
            )
            root_key = triage.clean_root_cause_key(triage.root_cause_key(body))
            if root_key:
                store_investigations.update_investigation(
                    self.store, self.org_id, inv_id, root_cause_key=root_key
                )
            turn_id = turn_id or _step_run.get("id") or str(uuid.uuid4())
            evidence = body.get("evidence") or []
            if os.environ.get("AGENT_MODE") == "replay":
                verify.seed_replay_evidence(self.store, self.org_id, inv_id, turn_id=turn_id)
            recorded = store_hypotheses.record_investigate_result(
                self.store, self.org_id, inv_id, body, citation_sources=self._citation_sources(inv_id, evidence)
            )
            milestones.record_report_revision(
                self.store, self.org_id, inv_id, body, reason="initial",
            )
            for item, row in zip(evidence, recorded["evidence"]):
                item.update(row["result"], citation_id=row["id"])
            self._persist_scratchpad(
                cid,
                inv_id,
                turn="investigate",
                body=body,
                ref_to_evidence_id=recorded.get("evidence_map") or {},
            )
            # M07-02: when parallel mode is enabled (>1) and open hypotheses remain, test them in parallel.
            # When INVESTIGATE_MAX_PARALLEL=1, the single investigate path is unchanged.
            parallel_limit = parallel_tests.max_parallel_from_env()
            open_hyps = [h for h in recorded["hypotheses"] if h["status"] == "open"]
            test_round = None
            if parallel_limit > 1 and open_hyps:
                test_round = self.run_hypothesis_tests(
                    cid,
                    inv_id,
                    hypotheses=open_hyps,
                    max_parallel=parallel_limit,
                )
            status_ts = self.summary_ts.get(cid)
            if status_ts:
                self.update_summary(cid, status_ts, "verifying", quiet=True)
            if os.environ.get("AGENT_MODE") == "replay":
                def rerun(input_obj):
                    return verify.replay_turn(self.store, self.org_id, inv_id, input_obj)
            else:
                def rerun(input_obj):
                    return self.run_agent(
                        cid, verify.TURN, lambda: input_obj, lambda *_: None, investigation_id=inv_id,
                        **({"durable_input": input_obj} if self.workflow.use_dbos else {}),
                    )

            reasoning = body
            body, verification = verify.gate(
                self.store, self.org_id, inv_id, body, recorded, rerun,
                test_runs=test_round["runs"] if test_round else (),
            )
            milestones.record_report_revision(
                self.store, self.org_id, inv_id, body, reason="verified",
            )
            self.events.add(cid, "findings_verified", {
                "verified": verification["verified"],
                "metric_reproduced": any(
                    item["kind"] == "metric" and item["reproduced"] for item in verification["evidence"]
                ),
            }, investigation_id=inv_id)
            ev_row = recorded["summary_evidence"]
            verified = body["verification"]["verified"]
            trail_id, evidence_ids = store_trail.record_investigation_trail(
                self.store, self.org_id, turn_id, cid, inv_id, reasoning,
                citation_ids=[item["evidence_id"] for item in verification["evidence"]],
                verified=verified,
            )
            # Feature B: "Seen before" is counted by plain code from the KB notes of the cited runbook.
            seen = kb.seen_before((body.get("seen_before") or {}).get("source"))
            rc_message = M.root_cause_message(
                body, seen, investigation_id=inv_id, session_id=session_row_id,
                skill_names=skill_names,
                hypotheses=store_hypotheses.list_hypotheses(self.store, self.org_id, inv_id),
            )
            recommendation = body.get("decision")
            if isinstance(recommendation, dict) and isinstance(recommendation.get("evidence_ids"), list):
                mapped = recorded.get("evidence_map") or {}
                recommendation = {**recommendation, "evidence_ids": [
                    mapped.get(ref, ref) for ref in recommendation["evidence_ids"] if isinstance(ref, str)
                ]}
            self._record_page_recommendation(cid, inv_id, {"decision": recommendation})
            rc_ts = self._post_workflow_message(cid, inv_id, rc_message, _step_run, "root-cause")
            alert, _ = self._paging_context(inv_id)
            conclusion = (body.get("root_cause") or {}).get("summary")
            if conclusion and verified:
                store_decisions.record_conclusion(
                    self.store, self.org_id, inv_id, reason=conclusion, evidence_refs=evidence_ids,
                    fired_at=(alert or {}).get("alert_time"),
                )
            self._apply_alert_verdict(cid, inv_id, body.get("verdict"))
            self.events.add(
                cid,
                "root_cause_posted",
                {
                    "message_ts": rc_ts,
                    "analysis": body,
                    "seen_before": seen,
                    "fix_action": (body.get("fix") or {}).get("action"),
                    "root_cause_key": root_key,
                    "turn_id": turn_id,
                    "trail_id": trail_id,
                    "evidence_ids": evidence_ids,
                    "evidence": evidence,
                    "evidence_refs": [ev_row["id"]] if verified and ev_row and ev_row.get("id") else [],
                    "hypothesis_ids": [h["id"] for h in recorded["hypotheses"]],
                    "causal_ok": causal_check.ok,
                    "causal_issues": causal_check.reasons,
                    "verified": verified,
                    "parallel_test_run_ids": (
                        [r["child_run_id"] for r in test_round["runs"]] if test_round else []
                    ),
                },
                investigation_id=inv_id,
            )
            milestones.record_report_revision(
                self.store, self.org_id, inv_id, body, reason="revised",
            )
            if body.get("memory_candidates"):
                self.knowledge_proposals.propose_memories_from_investigation(
                    cid, inv_id, body["memory_candidates"], root_cause_ts=rc_ts,
                    alert_rule=self.alert_name_for_investigation(cid, inv_id),
                )
            return {
                "ok": True,
                "body": body,
                "rc_ts": rc_ts,
                "rc_message": list(rc_message),
                "session_id": session_row_id,
                "fix_target_mismatch": causal_check.fix_target_mismatch if verified else None,
            }
        except Exception as e:
            self.fail(cid, "I could not post the result.", str(e))
            return {"ok": False, "error": str(e)}

    def _run_propose_fix_step(
        self,
        cid: str,
        inv_id: str,
        body: dict,
        status_ts: str,
        rc_info: dict,
        _step_run: dict,
    ) -> dict:
        if not rc_info.get("ok"):
            return {"ok": False}
        try:
            fix = body.get("fix") or {"action": "none", "target": "?", "reason": "no fix in the result"}
            fix = self._prefer_rollback(fix)
            workflow_id = _step_run.get("workflow_id")
            proposal_id = "prop-" + (uuid.uuid5(uuid.NAMESPACE_URL, f"{inv_id}/{workflow_id}")
                                     if workflow_id else uuid.uuid4()).hex[:12]
            with self.lock:
                ended = self.ended_channels.get(cid)  # the judge incident ended: no active buttons
            target_warning = rc_info.get("fix_target_mismatch")
            plan = M.fix_plan(fix)
            reasoning = str((body.get("root_cause") or {}).get("summary") or "")
            requested_by = {"turn_id": rc_info.get("turn_id"), "session_id": rc_info.get("session_id")}
            row = None
            req_check: CheckResult | None = None
            frozen_perm = None
            if plan["runnable"]:
                req_check = self._check_policy(
                    "request",
                    plan,
                    cid=cid,
                    inv_id=inv_id,
                    task_id=inv_id,
                    log_event=False,
                )
                if req_check.denied:
                    # GOV-005 / DEP-182: blocked tool -> no proposal, no buttons, no action events,
                    # record the policy refusal.
                    self.events.add(
                        cid,
                        "policy_blocked",
                        {**self._action_audit_context(cid, inv_id), **req_check.to_event_data()},
                        investigation_id=inv_id,
                        action_request={
                            "id": proposal_id,
                            "args": {"action": plan["action"], "target": plan["service"], "params": plan["params"]},
                            "reason": str(fix.get("reason") or ""),
                            "evidence": self._proposal_evidence(cid, inv_id, rc_info.get("rc_ts")),
                            "requested_by": requested_by,
                        },
                        action_outcome="blocked",
                        action_reasoning=reasoning,
                    )
                    if req_check.reason.startswith("connection_"):
                        self.events.add(cid, "write_refused", req_check.to_event_data(), investigation_id=inv_id)
                    refusal = M.write_refusal_text(req_check.reason)
                    done_line = "Investigation done. The proposed fix is blocked by the tool permission policy."
                    if refusal:
                        done_line = f"Investigation done. {refusal}"
                        if not self.is_proactive_posting(cid):
                            if reasoning:
                                done_line += f" Root cause: {reasoning}"
                            done_line += f" Recommended action: {plan['action']}."
                        self.post_for_investigation(
                            cid, inv_id,
                            M.fix_proposal_message(
                                fix, proposal_id, target_warning=target_warning, write_refusal=req_check.reason,
                            ),
                            proactive=True,
                        )
                    self.update_summary(cid, status_ts, done_line)
                    rc_msg = rc_info.get("rc_message")
                    rc_tuple = (rc_msg[0], rc_msg[1]) if isinstance(rc_msg, (list, tuple)) and len(rc_msg) == 2 else None
                    if rc_tuple is not None:
                        self.issues.after_root_cause(cid, inv_id, body, rc_info.get("rc_ts"), rc_tuple)
                    return {"ok": True, "proposal_id": None, "blocked": True, "reason": req_check.reason}
                self.events.add(
                    cid,
                    "policy_check",
                    req_check.to_event_data(),
                    investigation_id=inv_id,
                )
                frozen_perm = req_check.permission
            if plan["runnable"]:
                tool = self._resolve_tool_for_plan(plan)
                investigation = store_investigations.get_investigation(self.store, self.org_id, inv_id) or {}
                evidence = self._proposal_evidence(cid, inv_id, rc_info.get("rc_ts"))
                with self.lock:
                    ended = self.ended_channels.get(cid)
                    row = store_proposals.create_proposal(
                        self.store,
                        self.org_id,
                        proposal_id=proposal_id,
                        investigation_id=inv_id,
                        slack_channel_id=cid,
                        slack_ts="",
                        action=plan["action"],
                        target=plan["service"],
                        params=plan["params"],
                        reason=str(fix.get("reason") or ""),
                        requested_at=self._action_clock(),
                        frozen_permission=frozen_perm.value if frozen_perm is not None else None,
                        tool_id=getattr(tool, "id", plan["action"]),
                        connection_id=getattr(tool, "connection_id", None),
                        evidence=evidence,
                        source=investigation.get("alert_record_id") or cid,
                        expected_outcome=fix.get("expected_outcome"),
                        risk_level=demo_fix_risk_level(plan["action"], fix.get("risk_level")),
                        duration_estimate=fix.get("duration"),
                        revertible=fix.get("revertible"),
                        revert_plan=fix.get("revert_plan"),
                        requested_by=requested_by,
                    )
                    if not ended:
                        self.tasks.park_fix(cid, inv_id, proposal_id)
                    else:
                        row = actions.transition(
                            self.store, row, ActionState.EXPIRED, None, "judge_incident_ended",
                            clock=self._action_clock,
                        ) or row
                fix = self._proposal_entry(row)["fix"]
            ts = None
            try:
                ts = self._post_workflow_message(
                    cid,
                    inv_id,
                    M.fix_proposal_message(
                        fix,
                        proposal_id,
                        f"*Expired.* {ended}" if ended else None,
                        target_warning=target_warning,
                    ),
                    _step_run,
                    "fix-proposal",
                )
            finally:
                self.events.add(cid, "fix_proposed", {
                    **self._action_audit_context(cid, inv_id),
                    **({"permission": frozen_perm.value, "identity": req_check.identity} if frozen_perm else {}),
                    "proposal_id": proposal_id, "action_id": proposal_id, "action": fix.get("action"),
                    "target": plan["service"] or fix.get("target"), "params": plan["params"],
                    "allowed": plan["runnable"], "message_ts": ts,
                }, investigation_id=inv_id, action_request=row, action_outcome="requested",
                    action_reasoning=reasoning, time=self._action_clock())
            late = None
            if plan["runnable"] and ts:
                with self.lock:
                    late = None if ended else self.ended_channels.get(cid)  # ended while posting
                    row = store_proposals.set_card_ts(self.store, self.org_id, proposal_id, ts)
                if row and row["state"] == ActionState.EXPIRED:
                    self._sync_closed_card(row, late or ended)
            if ended or (plan["runnable"] and late):
                self.events.add(cid, "proposal_after_end", {"proposal_id": proposal_id}, investigation_id=inv_id)
            if body.get("verification", {}).get("verified") is False:
                done_line = "Investigation done: no verified root cause."
            elif self.is_proactive_posting(cid):
                done_line = "Investigation done. The root cause and the fix proposal are below."
            else:
                rc_summary = (body.get("root_cause") or {}).get("summary") or ""
                done_line = f"Investigation done. Root cause: {rc_summary}" if rc_summary else "Investigation done."
            self.update_summary(cid, status_ts, done_line)
        except Exception as e:
            self.fail(cid, "I could not post the result.", str(e))
            return {"ok": False, "error": str(e)}
        rc_msg = rc_info.get("rc_message")
        rc_tuple = (rc_msg[0], rc_msg[1]) if isinstance(rc_msg, (list, tuple)) and len(rc_msg) == 2 else None
        if rc_tuple is not None:
            self.issues.after_root_cause(cid, inv_id, body, rc_info.get("rc_ts"), rc_tuple)
        return {"ok": True, "proposal_id": proposal_id}

    def _proposal_evidence(self, cid: str, inv_id: str, rc_ts: str | None) -> list[dict]:
        link = f"https://app.slack.com/archives/{cid}/p{rc_ts.replace('.', '')}" if rc_ts else None
        return [
            {
                "id": row["id"],
                "query": M.redact(row["query_text"]),
                "range_start": row["range_start"].isoformat() if row["range_start"] else None,
                "range_end": row["range_end"].isoformat() if row["range_end"] else None,
                "result_hash": row["result_hash"],
                "citation_url": link,
            }
            for row in store_ledger.list_evidence_by_investigation(self.store, self.org_id, inv_id)
            if not row["refused"] and row["query_text"] and row["result_hash"]
        ]

    def agent_turn(
        self,
        cid: str,
        turn: str,
        status_ts: str,
        input_obj: dict,
        name: str | None = None,
        investigation_id: str | None = None,
    ) -> dict | None:
        """Run one turn (through the channel queue), show progress in the status message.
        Returns the cinipal_result, or None after it posted an error.

        Spec 4.3.1: `agent_started` is logged when the `init` line of the `investigate`
        turn arrives (once per session: a retry after a rate limit has a new session).
        The `verify` turn logs nothing here."""
        state = {"logged": None, "last": 0.0}

        def log_start(session_id: str, key_source: str, container: str) -> None:
            if turn != "investigate" or state["logged"] == session_id:
                return
            state["logged"] = session_id
            self.sessions[cid] = session_id
            if investigation_id:
                with self.lock:
                    row_id = self.session_rows.get(investigation_id)
                if row_id:
                    store_sessions.set_agent_session_id(self.store, self.org_id, row_id, session_id)
            auth = "api_key" if key_source in ("ANTHROPIC_API_KEY", "apiKeyHelper") else "subscription"
            start_data = {
                "session_id": session_id, "container": container,
                "host": socket.gethostname(), "auth": auth, "api_key_source": key_source,
                "origin": "slack",
                "turn_id": current_turn_id(),
                "requester": self._requester_for_turn(input_obj, investigation_id),
            }
            owner_uid: str | None = None
            started_by = "alert"
            if investigation_id:
                with self.lock:
                    row_id = self.session_rows.get(investigation_id)
                sess_row = store_sessions.get_session(self.store, self.org_id, row_id) if row_id else None
                if sess_row:
                    owner_uid = sess_row.get("owner_user_id")
                    started_by = sess_row.get("started_by") or started_by
                inv_row = store_investigations.get_investigation(self.store, self.org_id, investigation_id)
                if inv_row:
                    start_data["trigger_class"] = inv_row["trigger_class"]
                    start_data["trigger_source"] = inv_row["trigger_source"]
                    start_data["starter_id"] = inv_row["starter_id"]
                    start_data["origin"] = inv_row.get("origin") or "slack"
                    if owner_uid is None:
                        owner_uid = inv_row.get("owner_id")
                    if not sess_row and inv_row.get("trigger_class") == "human":
                        started_by = "human"
            if owner_uid is None:
                with self.lock:
                    owner_uid = self.session_owners.get(cid)
            start_data["owner_user_id"] = owner_uid
            start_data["started_by"] = started_by
            self.events.add(cid, "agent_started", start_data, investigation_id=investigation_id)

        def on_line(obj: dict, container: str) -> None:
            if obj.get("type") == "system" and obj.get("subtype") == "init" and obj.get("session_id"):
                log_start(obj["session_id"], str(obj.get("apiKeySource", "")), container)
            text = M.progress_from_line(obj)
            if text and status_ts and time.time() - state["last"] >= STATUS_MIN_GAP:
                state["last"] = time.time()
                if status_ts == self.summary_ts.get(cid):
                    self.update_summary(cid, status_ts, text)
                else:
                    self.update(cid, status_ts, M.status_message(text))

        res = self.run_agent(
            cid, turn, lambda: input_obj, on_line, name=name, investigation_id=investigation_id,
            **({"durable_input": input_obj} if self.workflow.use_dbos else {}),
        )
        if not res.get("ok"):
            if status_ts:
                if status_ts == self.summary_ts.get(cid):
                    self.update_summary(cid, status_ts, f"The agent turn `{turn}` failed.", quiet=True)
                else:
                    self.update_quiet(cid, status_ts, M.status_message(f"The agent turn `{turn}` failed."))
            self.fail(cid, f"The agent turn `{turn}` failed.", res.get("error", "unknown error"))
            return None
        return res

    def update_quiet(self, cid: str, ts: str, msg: tuple[str, list]) -> None:
        try:
            self.update(cid, ts, msg)
        except Exception as e:
            print(f"status update failed: {M.redact(e)}", flush=True)

    # ---------- Continue Investigation on a triage verdict ----------

    def _refuse_triage_escalation(self, cid: str, user_id: str, inv_id: str, text: str, reason: str) -> None:
        self.events.add(cid, "triage_escalation_refused", {
            "user_id": user_id,
            "investigation_id": inv_id,
            "reason": reason,
        }, investigation_id=inv_id or None)
        if cid and user_id:
            self.ephemeral(cid, user_id, text)

    def _deep_investigation_completed(self, inv_id: str) -> bool:
        if store_events.list_events(
            self.store, self.org_id, investigation_id=inv_id, event_type="root_cause_posted"
        ):
            return True
        for entry in store_ledger.list_ledger_entries(self.store, self.org_id, inv_id, kind="analysis"):
            if (entry.get("payload") or {}).get("turn") == "investigate":
                return True
        return False

    def on_triage_escalate_click(self, body: dict) -> None:
        """Handle one Continue Investigation click; main.py invokes this in a thread."""
        action = (body.get("actions") or [{}])[0]
        inv_id = str(action.get("value") or "")
        click_id = str(body.get("trigger_id") or action.get("action_ts") or "")
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id") or ""
        user = body.get("user") or {}
        user_id = user.get("id", "")
        team_id = (body.get("team") or {}).get("id") or user.get("team_id") or ""

        profile, actor, why = self.resolve_slack_actor(user_id, team_id=team_id)
        if profile is None or (actor is not None and actor.is_bot):
            print(f"triage escalation click ignored: {why or 'the user is a bot'}", flush=True)
            return
        if actor is not None and not (actor.mapped and actor.has_role()):
            return self._refuse_triage_escalation(
                cid,
                user_id,
                inv_id,
                self._refusal_message(actor, action="continue an investigation"),
                "access_denied",
            )

        inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) if inv_id else None
        if inv is None or inv.get("slack_channel_id") != cid:
            return self._refuse_triage_escalation(
                cid, user_id, inv_id, "I could not find the triage result of that investigation.", "unknown_investigation"
            )
        if inv.get("closed_at") is not None or cid in self.ended_channels:
            return self._refuse_triage_escalation(
                cid, user_id, inv_id, "This incident has ended.", "ended"
            )

        started = store_events.list_events(
            self.store, self.org_id, investigation_id=inv_id, event_type="triage_escalation_started"
        )
        if click_id and any(row["data"].get("click_id") == click_id for row in started):
            return
        if started or self._deep_investigation_completed(inv_id):
            return self._refuse_triage_escalation(
                cid, user_id, inv_id, "The investigation was already continued.", "already_started"
            )
        session = store_sessions.get_latest_session(self.store, self.org_id, inv_id)
        if session and session["status"] in ("running", "follow_up_running"):
            return self._refuse_triage_escalation(
                cid, user_id, inv_id, "An investigation of this alert is already running.", "running"
            )

        with self.lock:
            if inv_id in self.triage_escalating:
                busy = True
            else:
                busy = False
                self.triage_escalating.add(inv_id)
        if busy:
            return self._refuse_triage_escalation(
                cid, user_id, inv_id, "An investigation of this alert is already running.", "running"
            )
        try:
            alert_payload = next(
                (
                    entry["payload"]
                    for entry in store_ledger.list_ledger_entries(self.store, self.org_id, inv_id, kind="message")
                    if entry["payload"].get("role") == "alert"
                ),
                {},
            )
            alert_text = alert_payload.get("text")
            if not alert_text:
                return self._refuse_triage_escalation(
                    cid, user_id, inv_id, "I could not find the alert of that investigation.", "missing_alert"
                )
            alert_route = {
                key: alert_payload[key]
                for key in ("filter_id", "filter_level", "deep_path", "filter_mode", "alert_message_ts")
                if key in alert_payload
            }
            thread_ts = str(inv.get("thread_ts") or "")
            if not thread_ts:
                return self._refuse_triage_escalation(
                    cid, user_id, inv_id, "I could not find the alert thread of that investigation.", "missing_thread"
                )
            self._continue_triage_investigation(
                cid, inv_id, user_id=user_id, actor=actor, click_id=click_id, auto=False,
                alert_text=alert_text, alert_route=alert_route, thread_ts=thread_ts, inv=inv,
            )
        except Exception as e:
            self.fail(cid, "I could not continue the investigation.", str(e))
        finally:
            with self.lock:
                self.triage_escalating.discard(inv_id)

    def _continue_triage_investigation(
        self,
        cid: str,
        inv_id: str,
        *,
        user_id: str,
        actor,
        click_id: str,
        auto: bool,
        alert_text: str | None = None,
        alert_route: dict | None = None,
        thread_ts: str = "",
        inv: dict | None = None,
    ) -> None:
        """Start the deep investigate turn after triage, from a click or Adaptive escalate."""
        inv = inv or store_investigations.get_investigation(self.store, self.org_id, inv_id)
        if inv is None:
            return
        if auto:
            with self.lock:
                if inv_id in self.triage_escalating:
                    return
                self.triage_escalating.add(inv_id)
        try:
            if not alert_text or not thread_ts:
                alert_payload = next(
                    (
                        entry["payload"]
                        for entry in store_ledger.list_ledger_entries(self.store, self.org_id, inv_id, kind="message")
                        if entry["payload"].get("role") == "alert"
                    ),
                    {},
                )
                alert_text = alert_text or alert_payload.get("text")
                alert_route = alert_route or {
                    key: alert_payload[key]
                    for key in ("filter_id", "filter_level", "deep_path", "filter_mode",
                                "alert_message_ts", "alert_rule", "alert_record_id")
                    if key in alert_payload
                }
                thread_ts = thread_ts or str(inv.get("thread_ts") or "")
            if not alert_text or not thread_ts:
                if not auto:
                    self._refuse_triage_escalation(
                        cid, user_id, inv_id, "I could not find the alert of that investigation.", "missing_alert"
                    )
                return
            status_ts = self.reply(cid, thread_ts, M.status_message("Continuing the investigation..."))
            self.events.add(cid, "triage_escalation_started", {
                "click_id": click_id,
                "user_id": user_id,
                "thread_ts": thread_ts,
                "status_ts": status_ts,
                "auto": auto,
            }, investigation_id=inv_id)
            try:
                channel_name = self.channel_name(cid)
            except Exception:
                channel_name = str(inv.get("name") or cid)
            self.run_incident(
                cid,
                channel_name,
                True,
                escalation={
                    "investigation_id": inv_id,
                    "alert_text": alert_text,
                    "alert_route": alert_route or {},
                    "status_ts": status_ts,
                    "user_id": user_id,
                    "actor": actor,
                    "auto": auto,
                },
            )
        except Exception as e:
            self.fail(cid, "I could not continue the investigation.", str(e))
        finally:
            if auto:
                with self.lock:
                    self.triage_escalating.discard(inv_id)

    def on_escalate_investigation_click(self, body: dict) -> None:
        """Alias kept close to the Slack action id for tests and callers."""
        self.on_triage_escalate_click(body)

    # ---------- points 6 to 8: the click ----------

    def _action_transition(self, row: dict, state: ActionState, actor: str | None, reason: str, **kwargs):
        return actions.transition(self.store, row, state, actor, reason, clock=self._action_clock, **kwargs)

    def _sync_closed_card(self, row: dict, detail: str | None = None) -> None:
        state = ActionState(row["state"])
        if row["card_ts"]:
            try:
                self.update(
                    row["channel_id"], row["card_ts"],
                    M.fix_proposal_message(
                        self._proposal_entry(row)["fix"], row["id"],
                        f"*{state.label}.* {detail or 'No fix will run.'}",
                    ),
                )
            except Exception as e:
                print(f"status update failed: {M.redact(e)}", flush=True)
                return
            store_proposals.mark_card_synced(self.store, self.org_id, row["id"], state)

    def _observe_shadow_decisions(self) -> None:
        if self.paging_adapter is None:
            return
        for row in store_decisions.unobserved_shadow_decisions(self.store, self.org_id):
            try:
                page = self.paging_adapter.page_state(row["page_id"])
                if is_human_handled(page):
                    store_decisions.record_shadow_observation(self.store, self.org_id, row["id"], page.status)
            except Exception as exc:
                print(f"paging observation failed: {M.redact(exc)}", flush=True)

    def expire_approvals(self) -> None:
        self._observe_shadow_decisions()
        actions.expire_pending(self.store, self.org_id, clock=self._action_clock)
        store_oauth_tokens.delete_expired(self.store, self.org_id, clock=self._action_clock)
        for row in store_proposals.list_proposals(self.store, self.org_id, state=ActionState.RUNNING):
            if row["action"] == PAGING_CLOSE:
                self.finish_paging_approval(row, row["decided_by"] or "", recover=True, reconcile_only=True)
        for row in store_proposals.list_proposals(self.store, self.org_id, unsynced_closed=True):
            self.tasks.closed(row["id"], row["state"])
            self._sync_closed_card(row, self.ended_channels.get(row["channel_id"]))

    def github_signin_url(self, request_id: str) -> str:
        return f"{self.public_url}{github_signin_path(request_id)}"

    def _expire_if_due(self, row: dict) -> dict:
        if row["state"] == ActionState.NEEDS_APPROVAL and row["expires_at"] <= self._action_clock():
            expired = self._action_transition(row, ActionState.EXPIRED, None, "approval_timed_out")
            if expired:
                self.tasks.closed(row["id"], ActionState.EXPIRED)
                self._sync_closed_card(expired)
                return expired
            return store_proposals.get_proposal(self.store, self.org_id, row["id"]) or row
        return row

    def on_judge_end(self, cid: str, reset: bool) -> None:
        """The judge incident of this channel ended (judge.py; `reset`: the demo system was
        reset). Its pending fix proposals stop: the buttons go, and a late click runs nothing."""
        text = M.RESET_TEXT if reset else M.ENDED_TEXT
        if reset:
            self.close_investigations(cid)
        with self.lock:
            self.ended_channels[cid] = text
            stale = actions.expire_pending(self.store, self.org_id, clock=self._action_clock, channel=cid)
        for row in stale:
            self.tasks.closed(row["id"], ActionState.EXPIRED)
            self._sync_closed_card(row, text)
        self.events.add(cid, "proposals_ended", {"reset": reset, "pending_proposals": len(stale)})
        if not reset:
            self.maybe_post_postmortem(cid)

    def _prefer_rollback(self, fix: dict) -> dict:
        action = str(fix.get("action") or "")
        if not action.startswith("deploy_"):
            return fix
        candidates = [
            tool for tool in self.tool_registry.list_tools(self.org_id, kind=ToolKind.WRITE)
            if tool.name == action
        ]
        if len(candidates) != 1:
            return fix
        rollback = rollback_first(candidates[0], self.tool_registry)
        if rollback is None:
            return fix
        return {**fix, "action": rollback.name, "params": {}, "rollback_first": True,
                "reason": f"Roll back the deployment before considering {action}."}

    def _resolve_tool_for_plan(self, plan: dict):
        """Resolve a fix plan to its registered ToolRecord (or action name fallback)."""
        action_name = str(plan.get("action") or "")
        service = plan.get("service")
        scoped = demo_connection_id(service, self.org_id)
        if scoped is None:
            return action_name
        for connection_id in dict.fromkeys((scoped, demo_connection_id(service))):
            row = self.tool_registry.find_by_name(self.org_id, connection_id, action_name)
            if row is not None:
                return row
        return action_name

    def _connection_for_tool(self, tool) -> ConnectionRecord | None:
        connection_id = getattr(tool, "connection_id", None)
        if self.connection_store is None or not connection_id:
            return None
        return self.connection_store.get_connection(str(connection_id), org_id=self.org_id)

    def _alert_connection_id(self, inv_id: str | None) -> str | None:
        inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) if inv_id else None
        alert_id = (inv or {}).get("alert_record_id")
        if not alert_id:
            return None
        alert = store_alerts.find_alert(self.store, self.org_id, alert_id)
        return alert["connection_id"] if alert else ""

    def _escalate_alert(self, cid: str, *, investigation_id: str | None = None, **kwargs) -> None:
        if self.paging_adapter is not None:
            if investigation_id is None:
                investigation = store_investigations.get_by_slack_thread(self.store, self.org_id, cid, "")
                investigation_id = (investigation or {}).get("id")
            refusal = write_refusal(
                self.store, self.org_id, "page", alert_connection_id=self._alert_connection_id(investigation_id),
                require_alert_connection=True,
            )
            if refusal:
                self.events.add(cid, "write_refused", {"action": "page", "reason": refusal},
                                investigation_id=investigation_id)
                self.post(cid, M.limit_refused_message(M.write_refusal_text(refusal)))
                return
        limits.escalate(
            channel_id=cid, post_fn=self.post, events=self.events, investigation_id=investigation_id,
            adapter=self.paging_adapter, **kwargs,
        )

    @staticmethod
    def _fix_connection_config(connection: ConnectionRecord | None) -> dict:
        if connection is None:
            return {"base_url": ORDERS_SYNC_URL}
        config = dict(connection.config)
        if connection.plugin == "orders-sync":
            config.setdefault("headers", {"Authorization": "Bearer $.load.TOKEN"})
        return config

    def _write_credential_state(self, tool, conn: ConnectionRecord) -> str | None:
        names = self._action_executor().secret_names(conn.plugin, tool.name, self._fix_connection_config(conn))
        repo = self.secret_store.repo if self.secret_store is not None else secret_repo_for_store(self.store)
        return write_credential_state(repo, self.org_id, conn.id, names)

    def _has_write_credential(self, tool, conn: ConnectionRecord) -> bool:
        return self.secret_store is not None and self._write_credential_state(tool, conn) == "active"

    def _check_policy(
        self,
        stage: str,
        plan: dict,
        *,
        cid: str,
        inv_id: str | None = None,
        task_id: str | None = None,
        actor: Any = None,
        stored_permission: str | ToolPermission | None = None,
        approved: bool | None = None,
        approval_record: dict | None = None,
        log_event: bool = True,
        connection: ConnectionRecord | None = None,
    ) -> CheckResult:
        """Run the single M03-03 policy.check authority for `stage`."""
        if (approval_record and approval_record.get("action") == PAGING_CLOSE and stage == "approve"):
            from .policy import PolicyDecision, PolicyStage

            page_id = (approval_record.get("params") or {}).get("page_id")
            refusal = approval_refusal(self.store, self.org_id, page_id, self._action_clock)
            return CheckResult(
                PolicyDecision.DENY if refusal else PolicyDecision.ALLOW, refusal or "paging approval allowed",
                PolicyStage.APPROVE, PAGING_CLOSE, self.org_id, task_id=task_id,
                permission=ToolPermission.NEEDS_APPROVAL, tool_kind=ToolKind.WRITE,
            )
        tool = self._resolve_tool_for_plan(plan)
        conn = connection if connection is not None else self._connection_for_tool(tool)
        has_write_credential = None
        connection_state = conn
        if conn is not None and getattr(tool, "kind", None) is ToolKind.WRITE:
            state = self._write_credential_state(tool, conn)
            has_write_credential = self.secret_store is not None and state == "active"
            connection_state = {**conn.public_dict(), "credential_state": "revoked" if state == "revoked" else None}
        action_args = {"action": plan.get("action"), "target": plan.get("service"), "params": plan.get("params")}
        res = policy_check(
            stage,
            tool,
            self.org_id,
            task_id=task_id,
            actor=actor,
            policies=self.policy_store,
            registry=self.tool_registry,
            connection=connection_state,
            connection_store=self.connection_store,
            has_write_credential=has_write_credential,
            stored_permission=stored_permission,
            approved=approved,
            action_args=action_args,
            previous_execution=(
                store_proposals.previous_execution(self.store, self.org_id, inv_id, action_args)
                if stage == "request" else None
            ),
            approval_record=approval_record,
            override_task_id=cid,
            override_lookup=self.tool_overrides.get,
            write_settings_store=self.store,
            alert_connection_id=self._alert_connection_id(inv_id),
        )
        self.events.add(cid, "permission_checked", {**res.to_event_data(), "task_id": cid}, investigation_id=inv_id)
        if log_event:
            self.events.add(cid, "policy_check", res.to_event_data(), investigation_id=inv_id)
        return res

    def _request_action_for_plan(self, plan: dict, *, task_id: str | None = None) -> ToolPermission:
        """Check registry and policy effective permission for the demo write tool behind this fix plan."""
        res = self._check_policy("request", plan, cid=task_id or "", task_id=task_id, log_event=False)
        if res.denied:
            raise ToolBlockedError(res.tool_id or plan.get("action"), self.org_id)
        return res.permission

    def _ended_text(self, p: dict) -> str | None:
        """Call with self.lock held. The text when the proposal belongs to an ended judge
        incident, else None."""
        text = self.ended_channels.get(p["channel"])
        if text and p["state"] in (ActionState.EXPIRED, ActionState.NEEDS_APPROVAL):
            return text
        return None

    def on_root_cause_confirm(self, body: dict) -> None:
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id")
        user_id = (body.get("user") or {}).get("id")
        value = (body.get("actions") or [{}])[0].get("value")
        if not cid or not user_id or not isinstance(value, str):
            return
        try:
            inv_id = str(uuid.UUID(value))
        except ValueError:
            return
        investigation = store_investigations.get_investigation(self.store, self.org_id, inv_id)
        if investigation and investigation["slack_channel_id"] == cid:
            self.events.add(cid, "root_cause_confirmed", {"user_id": user_id}, investigation_id=inv_id)

    def on_click(self, body: dict, approve: bool, *, dismiss: bool = False) -> None:
        """Adapt a Slack interaction to a shared approval decision after ack()."""
        action = (body.get("actions") or [{}])[0]
        proposal_id = (action.get("selected_option") or {}).get("value", "") if dismiss else action.get("value", "")
        user = body.get("user") or {}
        team_id = (body.get("team") or {}).get("id") or user.get("team_id") or ""
        user_id = user.get("id", "")
        source = body.get("_cinipal_click_source", "slack")
        approval_row = (
            store_proposals.get_proposal(self.store, self.org_id, proposal_id)
            if approve and not dismiss and proposal_id else None
        )
        approval_proposal = None if approval_row is None else {
            "action": approval_row.get("action"),
            "tool_id": approval_row.get("tool_id"),
            "org_id": approval_row.get("org_id"),
            "connection_id": approval_row.get("connection_id"),
        }

        def resolve_actor():
            profile, actor, why = self.resolve_slack_actor(
                user_id, team_id=team_id, approval_proposal=approval_proposal,
            )
            if profile is None:
                print(f"click ignored: {why}", flush=True)
                return approvals.Actor(user_id, actor) if actor is not None else None
            return approvals.Actor(
                user_id,
                actor or access.approval_actor(user_id),
                profile.get("real_name") or profile.get("name", ""),
            )

        decide = approvals.dismiss if dismiss else (approvals.approve if approve else approvals.reject)
        decide(
            proposal_id, resolve_actor, source, flow=self,
            reply=lambda channel, text: self.ephemeral(channel, user_id, text),
            on_ended=lambda p, request_id, text: self.ended_click(p, request_id, user_id, approve, source, text),
        )

    def ended_click(self, p: dict, proposal_id: str, user_id: str, approve: bool, source: str, text: str) -> None:
        """A click on a proposal of an ended judge incident: no fix runs; the buttons go away."""
        cid = p["channel"]
        self.events.add(cid, "fix_click_after_end", {"user_id": user_id, "proposal_id": proposal_id,
                                                     "approve": approve, "click_source": source},
                        investigation_id=p.get("investigation_id"))
        self.update_quiet(cid, p["ts"], M.fix_proposal_message(p["fix"], proposal_id, f"*Expired.* {text}"))
        try:
            self.reply(cid, p["ts"], M.ended_click_message(text))
        except Exception as e:
            print(f"could not post the ended reply: {M.redact(e)}", flush=True)

    def dismiss_action(self, body: dict) -> None:
        self.on_click(body, False, dismiss=True)

    # ---------- point 6: run the fix, then verify ----------

    def _is_approved_action(self, action_id: str) -> bool:
        row = store_proposals.get_proposal(self.store, self.org_id, action_id)
        return bool(row) and row["state"] == ActionState.RUNNING

    def _action_executor(self) -> ActionExecutor:
        return ActionExecutor(
            org_id=self.org_id, send=self.outbound.request, is_approved=self._is_approved_action,
            secret_store=self.secret_store,
        )

    def _run_actor(self, user_id: str) -> ActorResult:
        """The approver's identity and role as they are now; unresolved identity grants nothing."""
        if not user_id:
            return ActorResult(mapped=False, is_bot=False, reason="missing_actor")
        if org_user_id(user_id):
            return org_approval_actor(self.store, self.org_id, user_id)
        if self.actor_client is None:
            actor = access.approval_actor(user_id)
        else:
            _user, actor, why = self.resolve_slack_actor(user_id)
            if actor is None:
                print(f"approver not resolved before the run: {why}", flush=True)
                return ActorResult(mapped=False, is_bot=False, reason="actor_unresolved")
        if (
            self.require_confirmed_slack_approval
            and not org_user_id(user_id)
            and not actor.slack_identity_confirmed
        ):
            return ActorResult(mapped=False, is_bot=False, user_id=actor.user_id, org_id=actor.org_id,
                               role=actor.role, reason="slack_unconfirmed")
        return actor

    def get_paging_adapter(self):
        if self.paging_adapter is not None:
            return self.paging_adapter
        return self.paging_adapter_loader() if self.paging_adapter_loader else None

    def finish_paging_approval(self, request, user_id, *, recover=False, reconcile_only=False):
        adapter = self.get_paging_adapter()
        if adapter is None:
            return
        outcome = dispatch_approved_close(
            adapter, self.store, self.org_id, request["id"], clock=self._action_clock, recover=recover,
            reconcile_only=reconcile_only,
        )
        if outcome:
            state = ActionState.EXECUTED if outcome["decision"] == "closed" else ActionState.FAILED
            self._action_transition(request, state, user_id, outcome["reason"])
            inv_id = request["investigation_id"]
            self.post_for_investigation(request["slack_channel_id"], inv_id, M.paging_decision_message(outcome, inv_id))

    def execute(self, cid: str, p: dict, proposal_id: str, user_id: str) -> None:
        """Run the approved fix of a proposal that has no task (it cannot survive a restart)."""
        if (p.get("fix") or {}).get("action") == PAGING_CLOSE:
            request = store_proposals.get_proposal(self.store, self.org_id, proposal_id)
            if request is not None:
                self.finish_paging_approval(request, user_id)
            return
        info = self._send_fix(cid, p, proposal_id, user_id)
        if not info["proceed_verify"]:
            return
        inv_id = info["investigation_id"]
        session_id = self.sessions.get(cid, "")
        res = self._verify_fix(cid, inv_id, info, session_id, self.next_container(cid, "verify"))
        if res.get("recovered"):
            self.runbooks.draft(cid, info["fix"], user_id, investigation_id=inv_id)
            self.after_fix_verified(cid)

    def run_execute_fix_step(self, row: dict, workflow_id: str, _step_run: dict) -> dict:
        """The fix of a task (tasks.py): `row` is its approved proposal."""
        if row["action"] == PAGING_CLOSE:
            self.finish_paging_approval(row, row["decided_by"] or "", recover=True)
            return {"proceed_verify": False}
        return self._send_fix(
            row["slack_channel_id"], self._proposal_entry(row), row["id"], row["decided_by"] or "", workflow_id,
        )

    def run_verify_step(self, task: dict, info: dict, workflow_id: str, step_run: dict) -> dict:
        cid = task["payload"]["channel"]
        name = turn_container_name(cid, "verify", workflow_id, step_run["attempt"])
        return self._verify_fix(cid, task["investigation_id"], info, task["agent_session_id"] or "", name)

    def reconcile_interrupted_fix(self, proposal_id: str, workflow_id: str) -> str | None:
        row = store_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if not row or not store_workflows.get_action_dispatch(self.store, self.org_id, proposal_id):
            return None
        inv_id, cid = row["incident_id"], row["channel_id"]
        with self.workflow.hold_lease(self.org_id, inv_id, workflow_id=workflow_id) as epoch:
            info = self._send_fix_under_lease(
                cid, proposal_id, row["decided_by"] or "", workflow_id, epoch, resume_only=True,
            )
            if info["proceed_verify"]:
                self._finish_fix(cid, info, row["outcome"] or "unknown")
        return store_proposals.get_proposal(self.store, self.org_id, proposal_id)["outcome"]

    def _send_fix(
        self, cid: str, _p: dict, proposal_id: str, user_id: str, workflow_id: str | None = None,
    ) -> dict:
        row = store_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if row is None or row["channel_id"] != cid:
            return {"proceed_verify": False, "blocked": True, "reason": "approval_required"}
        workflow_id = workflow_id or f"fix-{proposal_id}"
        with self.workflow.hold_lease(self.org_id, row["incident_id"], workflow_id=workflow_id) as epoch:
            return self._send_fix_under_lease(cid, proposal_id, user_id, workflow_id, epoch)

    def _send_fix_under_lease(
        self, cid: str, proposal_id: str, user_id: str, workflow_id: str, lease_epoch: int,
        *, resume_only: bool = False,
    ) -> dict:
        """Send the approved fix once through the action executor (tools/executor.py): the path comes
        from the plugin's write tool and the parameter from the stored proposal, never from free text
        of the agent. Returns `proceed_verify` and, when true, what the verify turn needs."""
        stored_row = store_proposals.get_proposal(self.store, self.org_id, proposal_id) if proposal_id else None
        if stored_row is None or stored_row["channel_id"] != cid:
            return {"proceed_verify": False, "blocked": True, "reason": "approval_required"}
        if stored_row["state"] == ActionState.EXPIRED:
            return {"proceed_verify": False, "blocked": True, "reason": "approval_expired"}
        p = self._proposal_entry(stored_row)
        fix, plan = p["fix"], p["plan"]
        inv_id = stored_row["incident_id"]
        dispatch = store_workflows.get_action_dispatch(self.store, self.org_id, proposal_id)
        if stored_row["state"] == ActionState.EXECUTED and (
            not dispatch or dispatch["workflow_id"] != workflow_id or dispatch["status"] != "succeeded"
        ):
            return {"proceed_verify": False, "blocked": True, "reason": "already_executed"}

        param_names = sorted(plan["params"].keys()) if isinstance(plan.get("params"), dict) else []
        executor = self._action_executor()
        tool = self._resolve_tool_for_plan(plan)
        connection = self._connection_for_tool(tool)
        connection_config = self._fix_connection_config(connection)
        plugin_id = connection.plugin if connection is not None else "orders-sync"
        github_write = is_github_write(
            tool_id=stored_row.get("tool_id"),
            action=plan["action"],
            plugin=plugin_id,
            target=plan.get("service"),
            connection_plugin=plugin_id,
        )
        user_token = None
        if github_write:
            user_token = store_oauth_tokens.lookup_approver_token(
                self.store, self.org_id,
                stored_row.get("approved_by_user_id"),
                clock=self._action_clock,
            )
        placeholders = executor.placeholders(plugin_id, plan["action"], connection_config)
        exec_ctx = self._action_audit_context(
            cid, inv_id, approver_id=user_id,
            credential_used=(
                "user" if github_write else (", ".join(placeholders) or "orders_sync_internal")
            ),  # names, never values
        )
        if github_write and not user_token:
            blocked_data = {
                **exec_ctx,
                "reason": "github_identity_required",
                "action": plan["action"],
                "proposal_id": proposal_id,
                "user_id": user_id,
                "identity": "user",
            }
            self.events.add(cid, "write_refused", blocked_data, investigation_id=inv_id)
            if p.get("ts"):
                self.update_quiet(
                    cid, p["ts"],
                    M.fix_proposal_message(
                        fix, proposal_id, signin_url=self.github_signin_url(proposal_id),
                    ),
                )
            return {
                "proceed_verify": False, "blocked": True, "reason": "github_identity_required",
                "message": CONNECT_GITHUB_MESSAGE,
            }
        if dispatch is not None:
            def no_send() -> dict:
                raise RuntimeError("cannot send a prior dispatch")

            return self._dispatch_fix(
                cid, p, proposal_id, user_id, workflow_id, lease_epoch, exec_ctx, no_send, resume_only=resume_only,
            )
        if resume_only:
            return {"proceed_verify": False}
        actor = self._run_actor(user_id)
        run_check = self._check_policy(
            "run",
            plan,
            cid=cid,
            inv_id=inv_id,
            task_id=inv_id,
            actor=actor,
            stored_permission=stored_row["permission_at_request"],
            approved=stored_row["state"] == ActionState.RUNNING,
            approval_record=stored_row,
            log_event=False,
            connection=connection,
        )
        canonical_approver = actor.user_id or user_id
        exec_ctx.update(identity=run_check.identity, permission=run_check.permission.value,
                        approver_id=canonical_approver, approver=canonical_approver,
                        approved_by_user_id=canonical_approver)
        reason = run_check.reason if run_check.denied else None
        if reason is None and (not plan["runnable"] or stored_row["state"] != ActionState.RUNNING):
            reason = "invalid_approval_request"
        if reason is None and self.connection_store is not None:
            if connection is None or stored_row["connection_id"] not in (None, connection.id):
                reason = "connection_not_found"
            elif not connection_config.get("base_url"):
                reason = "connection_missing_base_url"
            else:
                try:
                    self.connection_store.require_destination(self.org_id, connection.id, connection_config["base_url"])
                except (DestinationNotApprovedError, ValueError):
                    reason = "connection_destination_not_approved"
        if reason is not None:
            if reason.startswith("connection_"):
                self.events.add(
                    cid, "write_refused", {**exec_ctx, "reason": reason, "proposal_id": proposal_id},
                    investigation_id=inv_id,
                )
            blocked_data = {
                **exec_ctx,
                **run_check.to_event_data(),
                "reason": reason,
                "action": plan["action"],
                "target": plan["service"],
                "param_names": param_names,
                "proposal_id": proposal_id,
                "user_id": user_id,
            }
            if stored_row["state"] == ActionState.RUNNING:
                self._action_transition(stored_row, ActionState.BLOCKED, None, reason, data=blocked_data)
            else:
                self.events.add(cid, "action_blocked", blocked_data, investigation_id=inv_id)
            if p.get("ts"):
                self.update_quiet(
                    cid,
                    p["ts"],
                    M.fix_proposal_message(
                        fix,
                        proposal_id,
                        f"*Blocked by policy ({reason}). Nothing was run.*",
                        write_refusal=reason,
                    ),
                )
            return {"proceed_verify": False, "blocked": True, "reason": reason}
        self.events.add(
            cid,
            "policy_check",
            {
                **run_check.to_event_data(),
                "proposal_id": proposal_id,
                "user_id": user_id,
            },
            investigation_id=inv_id,
        )

        history_result = {}

        def record_start() -> None:
            self.events.add(
                cid, "action_started", {
                    **exec_ctx, "proposal_id": proposal_id, "action_id": proposal_id,
                    "tool": plan["action"], "target": plan["service"],
                }, investigation_id=inv_id, time=self._action_clock(),
            )

        def send() -> dict:
            try:
                response = executor.execute(
                    action_id=proposal_id,
                    approved_by=user_id,
                    connection_id=(
                        connection.id if connection is not None
                        else stored_row["connection_id"] or demo_connection_id(plan["service"], self.org_id)
                    ),
                    plugin_id=plugin_id,
                    config=connection_config,
                    tool_name=plan["action"],
                    params=plan["params"],
                    integration_key=plan["service"],
                    incident_id=cid,
                    investigation_id=inv_id,
                    result_limit=MAX_RESULT_BYTES,
                    before_send=record_start,
                    user_token=user_token,
                    require_user_token=github_write,
                )
            except Exception as exc:
                history_result.update(http_status=None, error=M.redact(exc)[:500])
                outcome = execution_outcome(error=exc)
                return {
                    "outcome": "failed" if outcome == "not_applied" else "unknown",
                    "detail": outcome,
                    "request_not_sent": request_not_sent(exc),
                }
            history_result.update(http_status=response.status, body=response.body.decode("utf-8", errors="replace"))
            outcome = execution_outcome(response.status, response.body)
            return {
                "outcome": {None: "succeeded", "no_op": "succeeded", "not_applied": "failed"}.get(outcome, "unknown"),
                "detail": outcome,
                "http_status": response.status,
                "response_hash": hashlib.sha256(response.body).hexdigest(),
            }

        return self._dispatch_fix(
            cid, p, proposal_id, user_id, workflow_id, lease_epoch, exec_ctx, send, history_result=history_result,
        )

    def _dispatch_fix(
        self, cid: str, p: dict, proposal_id: str, user_id: str, workflow_id: str,
        lease_epoch: int, exec_ctx: dict, send: Callable[[], dict], *, resume_only: bool = False,
        history_result: dict | None = None,
    ) -> dict:
        inv_id = p["investigation_id"]
        dispatch_res = dispatch_external_write(
            self.store, self.org_id, action_id=proposal_id, investigation_id=inv_id,
            workflow_id=workflow_id, worker_id=self.workflow.worker_id, lease_epoch=lease_epoch,
            step_run_id=store_workflows.current_step_run_id(), send_fn=send,
        )
        dispatch = dispatch_res["dispatch"]
        status = dispatch["http_status"]
        hint = dispatch["outcome_detail"]
        if hint not in ("no_op", "not_applied", "partially_applied", "unknown"):
            hint = None if dispatch["status"] == "succeeded" else "unknown"
        info = {
            "proposal_id": proposal_id, "investigation_id": inv_id, "user_id": user_id,
            "proceed_verify": hint in (None, "no_op"),
            "http_status": status, "response_hash": dispatch["response_hash"],
            "request_not_sent": dispatch["request_not_sent"], "audit_context": exec_ctx,
            "dispatch_step_id": dispatch["step_run_id"],
            "fix": p["fix"], "card_ts": p["ts"], "result_ts": None,
            "agent_fix": {"action": p["plan"]["action"], "params": p["plan"]["params"],
                          "target": p["plan"]["service"], "executed_at": dispatch["dispatched_at"].isoformat(),
                          "approved_by": user_id},
        }
        if hint is not None:
            self._finish_fix(cid, info, hint, history_result=history_result)
        elif history_result:
            store_action_history.record_pending_result(self.store, self.org_id, proposal_id, history_result)
        if not info["proceed_verify"]:
            return {**info, "outcome": hint, "error": (
                "reconcile_required" if hint != "not_applied" else f"HTTP status {status}" if status else "call not sent"
            )}
        if resume_only:
            return info
        if p["ts"]:
            self.update_quiet(cid, p["ts"], M.fix_proposal_message(
                p["fix"], proposal_id,
                f"*{ActionState.EXECUTED.label}.* HTTP {status}." if hint == "no_op"
                else f"*{ActionState.RUNNING.label}.* HTTP {status}; checking the result.",
            ))
        try:
            info["result_ts"] = self.post(cid, M.fix_result_message(p["fix"], status, user_id), proactive=True)
        except Exception as exc:
            self.fail(cid, "I could not post the fix result.", str(exc))
        return info

    def _finish_fix(
        self, cid: str, info: dict, outcome: str, *, history_result: dict | None = None,
    ) -> None:
        proposal_id, fix = info["proposal_id"], info["fix"]
        plan = info["agent_fix"]
        row = store_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if row is None or row["state"] != ActionState.RUNNING:
            return
        status = info["http_status"]
        call_outcome = outcome if audit.failed_action_call(status) else "applied"
        result = {"http_status": status, "response_hash": info["response_hash"], "outcome": call_outcome}
        if call_outcome != outcome:
            result["workflow_outcome"] = outcome
        state = ActionState.EXECUTED if outcome in ("applied", "no_op") else ActionState.FAILED
        updated = self._action_transition(row, state, None, outcome, data={
            **info["audit_context"], **result, "action": plan["action"], "target": plan["target"],
            "param_names": sorted(plan["params"]),
        }, result=history_result, step_run_id=info["dispatch_step_id"], execution_outcome=outcome)
        if updated is None:
            return
        if outcome == "applied" and info["card_ts"]:
            self.update_quiet(cid, info["card_ts"], M.fix_proposal_message(
                fix, proposal_id, f"*{state.label}.* HTTP {info['http_status']}.",
            ))
        if outcome in ("unknown", "partially_applied"):
            card = M.check_target_message(plan["target"], outcome)
            if info["card_ts"]:
                self.update_quiet(cid, info["card_ts"], card)
            self.post(cid, card, proactive=True)
        elif outcome == "not_applied":
            if info["card_ts"]:
                self.update_quiet(cid, info["card_ts"], M.fix_proposal_message(
                    fix, proposal_id, "*The fix was not applied.*",
                ))
            if info["http_status"] is not None:
                self.post(cid, M.fix_result_message(fix, info["http_status"], info["user_id"]), proactive=True)
            self.fail(cid, "The fix was not applied.", "The request was not sent." if info["request_not_sent"]
                      else f"HTTP status {info['http_status']}", outcome=outcome, not_sent=info["request_not_sent"])

    def _persist_scratchpad(
        self,
        cid: str,
        inv_id: str | None,
        *,
        turn: str,
        body: dict,
        ref_to_evidence_id: dict[str, str] | None = None,
    ) -> dict | None:
        raw_sp = body.get("scratchpad")
        if raw_sp is None or turn not in scratchpad.WRITABLE_TURNS:
            return None
        try:
            saved = scratchpad.record_scratchpad(
                self.store,
                self.org_id,
                incident_id=cid,
                channel_id=cid,
                investigation_id=inv_id,
                turn=turn,
                scratchpad=raw_sp,
                ref_to_evidence_id=ref_to_evidence_id,
            )
            if saved is not None:
                self.events.add(
                    cid,
                    "scratchpad_updated",
                    {
                        "turn": turn,
                        "worker_id": saved["worker_id"],
                        "mitigation_status": saved["mitigation_status"],
                        "citation_count": len(saved["evidence"]),
                    },
                    investigation_id=inv_id,
                )
            return saved
        except scratchpad.ScratchpadValidationError as exc:
            retry_key = (cid, turn)
            retry_marked = retry_key not in self.scratchpad_retries
            if retry_marked:
                self.scratchpad_retries.add(retry_key)
            self.events.add(
                cid,
                "scratchpad_invalid",
                {
                    "turn": turn,
                    "retry_marked": retry_marked,
                    "reason_count": len(exc.reasons),
                },
                investigation_id=inv_id,
            )
            return None

    def draft_postmortem(self, cid: str, *, template_skill: str | None = None, description: str = "",
                         source: str = "investigation") -> dict:
        """M10-10: a postmortem draft for the caller to show. Posts nothing."""
        def run(input_obj, inv_id):
            return self.run_agent(
                cid, postmortem.TURN, lambda: input_obj, lambda *_: None, investigation_id=inv_id,
                **({"durable_input": input_obj} if self.workflow.use_dbos else {}),
            )

        name = ""
        try:
            name = self.channel_name(cid) if cid and not str(cid).startswith("web-") else ""
        except Exception:
            name = ""
        return postmortem.generate(
            self.store, self.org_id, cid, run_turn=run, template_skill=template_skill,
            description=description, channel_name=name or cid, source=source,
        )

    def channel_events(self, cid: str) -> list[dict]:
        return store_events.list_events(self.store, self.org_id, incident_id=cid)

    def postmortem_skill_names(self) -> tuple[str, ...]:
        names = ["postmortem"]
        try:
            for skill, _ in self.skills.published_commands():
                if "postmortem" in str(skill).lower():
                    names.append(skill)
        except Exception:
            pass
        return tuple(dict.fromkeys(names))

    def record_agreement(self, cid: str, kind: str, data: dict | None = None) -> None:
        if not cid:
            return
        self.events.add(cid, kind, data or {})

    def after_fix_verified(self, cid: str) -> None:
        """After verify recovered: offer Resolve, and post a draft only when the room agreed."""
        events = self.channel_events(cid)
        if not postmortem.agreed(events):
            try:
                self.post(cid, postmortem.resolve_message(), proactive=True)
            except Exception as e:
                print(f"could not post Resolve: {M.redact(e)}", flush=True)
            return
        self.maybe_post_postmortem(cid)

    def maybe_post_postmortem(self, cid: str) -> dict | None:
        """Proactive trigger: post one draft when `postmortem.agreed` is true."""
        events = self.channel_events(cid)
        reason = postmortem.agreement_reason(events)
        if not reason:
            return None
        existing = postmortem.latest_proposal(self.store, self.org_id, cid)
        if existing and existing.get("state") == "proposed" and (existing.get("metadata") or {}).get("posted"):
            return existing
        out = self.draft_postmortem(cid)
        if not out.get("ok"):
            print(f"postmortem draft failed for {cid}: {out.get('error')}", flush=True)
            return None
        return self.post_postmortem_draft(cid, out["proposal"], reason=f"Posting a postmortem draft because {reason}.")

    def post_postmortem_draft(self, cid: str, proposal: dict, *, reason: str = "", thread_ts: str | None = None) -> dict:
        thread = thread_ts or self.summary_ts.get(cid) or ""
        msg = postmortem.draft_message(proposal, reason=reason)
        ts = None
        try:
            if cid and not str(cid).startswith("web-"):
                ts = self.reply(cid, thread, msg) if thread else self.post(cid, msg, proactive=True)
                if thread:
                    self.post(cid, postmortem.pointer_message(), proactive=True)
        except Exception as e:
            print(f"could not post postmortem draft: {M.redact(e)}", flush=True)
        patch = {"posted": True, "reason": reason, "thread_ts": thread or ts, "incident_id": cid}
        updated = store_knowledge_proposals.update_proposal_metadata(
            self.store, self.org_id, proposal["id"], slack_ts=ts, metadata_patch=patch,
        ) or proposal
        self.events.add(cid, "postmortem_draft_posted", {
            "proposal_id": updated["id"], "reason": reason, "message_ts": ts, "thread_ts": thread,
        })
        return updated

    def request_postmortem(self, *, description: str = "", channel_url: str = "", cid: str = "",
                           source: str = "chat", post: bool = True) -> dict:
        parsed = postmortem.validate_web_request(description, channel_url or None)
        if cid and not parsed.get("ok"):
            parsed = {"ok": True, "description": (description or "")[: postmortem.STEERING_MAX],
                      "channel_url": "", "channel_id": cid}
        if not parsed.get("ok"):
            return parsed
        incident_id = parsed.get("channel_id") or cid or f"web-{uuid.uuid4().hex[:12]}"
        out = self.draft_postmortem(incident_id, description=parsed.get("description") or description, source=source)
        if not out.get("ok"):
            return out
        proposal = out["proposal"]
        if post and parsed.get("channel_id"):
            proposal = self.post_postmortem_draft(
                parsed["channel_id"], proposal,
                reason="Posting a postmortem draft because it was requested.",
            )
        return {"ok": True, "proposal": proposal, "markdown": out["markdown"], "draft": out["draft"]}

    def edit_postmortem(self, proposal_id: str, instruction: str, cid: str = "", post: bool = True) -> dict:
        def run(input_obj, inv_id):
            channel = cid or "postmortem"
            return self.run_agent(
                channel, postmortem.EDIT_TURN, lambda: input_obj, lambda *_: None, investigation_id=inv_id,
                **({"durable_input": input_obj} if self.workflow.use_dbos else {}),
            )

        out = postmortem.edit_draft(
            self.store, self.org_id, proposal_id, instruction=instruction, run_turn=run, incident_id=cid,
        )
        if out.get("ok") and post and cid:
            proposal = out["proposal"]
            thread = (proposal.get("metadata") or {}).get("thread_ts") or self.summary_ts.get(cid) or ""
            try:
                ts = self.reply(cid, thread, postmortem.draft_message(
                    proposal, reason=f"Updated the {out['section']} section. This is still a draft.",
                )) if thread else self.post(cid, postmortem.draft_message(proposal), proactive=True)
                store_knowledge_proposals.update_proposal_metadata(
                    self.store, self.org_id, proposal["id"], slack_ts=ts,
                )
            except Exception as e:
                print(f"could not post edited postmortem: {M.redact(e)}", flush=True)
        return out

    def on_resolve_click(self, body: dict) -> None:
        cid = (body.get("channel") or {}).get("id") or ""
        user = (body.get("user") or {}).get("id") or ""
        if not cid:
            return
        self.record_agreement(cid, "resolve_clicked", {"user_id": user, "source": "resolve_button"})
        self.maybe_post_postmortem(cid)

    def on_postmortem_edit_click(self, body: dict) -> None:
        cid = (body.get("channel") or {}).get("id") or ""
        thread = ((body.get("container") or {}).get("thread_ts")
                  or (body.get("message") or {}).get("thread_ts")
                  or self.summary_ts.get(cid) or "")
        if cid:
            with self.lock:
                self.pending_postmortem_edits.add(cid)
        try:
            self.reply(cid, thread, M.status_message(
                "Reply in this thread with the section to change, for example: explain the Timeline.",
            )) if thread else self.post(cid, M.status_message(
                "Reply in this thread with the section to change.",
            ))
        except Exception as e:
            print(f"could not prompt for a postmortem edit: {M.redact(e)}", flush=True)

    def handle_postmortem_mention(self, cid: str, ts: str, thread_ts: str, user: str, question: str) -> bool:
        """True when this mention was a postmortem request (handled here)."""
        skills = self.postmortem_skill_names()
        if not postmortem.is_request(question, skills):
            return False
        events = self.channel_events(cid)
        if not postmortem.agreed(events):
            try:
                self.reply(cid, thread_ts, M.status_message(postmortem.NOT_RESOLVED))
            except Exception as e:
                print(f"could not reply not resolved: {M.redact(e)}", flush=True)
                return True
            with self.lock:
                self.asked.add((cid, ts))
            self.events.add(cid, "postmortem_refused", {"ts": ts, "reason": "not_resolved", "user": user})
            return True
        steering = postmortem.steering_text(question, skills)
        try:
            reply_ts = self.reply(cid, thread_ts, M.status_message("Drafting a postmortem..."))
        except Exception as e:
            print(f"could not ack postmortem request: {M.redact(e)}", flush=True)
            return True
        with self.lock:
            self.asked.add((cid, ts))
        self.events.add(cid, "postmortem_requested", {"ts": ts, "user": user, "steering": steering})
        self.start(self.finish_postmortem_request, cid, thread_ts, reply_ts, steering)
        return True

    def finish_postmortem_request(self, cid: str, thread_ts: str, reply_ts: str, steering: str) -> None:
        out = self.draft_postmortem(cid, description=steering, source="chat")
        if not out.get("ok"):
            self.update_quiet(cid, reply_ts, M.status_message(f"I could not draft a postmortem: {out.get('error')}"))
            return
        proposal = self.post_postmortem_draft(
            cid, out["proposal"],
            reason="Posting a postmortem draft because it was requested.",
            thread_ts=thread_ts,
        )
        self.update_quiet(cid, reply_ts, M.status_message(
            f"Postmortem draft version {(proposal.get('metadata') or {}).get('version') or 1} is ready. "
            "Nothing is saved until Approve.",
        ))

    def handle_postmortem_followup(self, cid: str, thread_ts: str, text: str) -> bool:
        proposal = postmortem.latest_proposal(self.store, self.org_id, cid)
        if not proposal or proposal.get("state") != "proposed":
            return False
        draft_thread = (proposal.get("metadata") or {}).get("thread_ts") or proposal.get("slack_ts") or ""
        if not draft_thread or thread_ts not in (draft_thread, proposal.get("slack_ts")):
            return False
        with self.lock:
            pending = cid in self.pending_postmortem_edits
            if pending:
                self.pending_postmortem_edits.discard(cid)
        if not pending and not postmortem.mentioned_section(text, proposal.get("body") or ""):
            return False
        self.start(self.edit_postmortem, proposal["id"], text, cid, True)
        return True

    def _verify_fix(self, cid: str, inv_id: str | None, info: dict, session_id: str, verify_name: str) -> dict:
        """Resume the agent session to check the fix, and post what it found."""
        fix_res_ts = info["result_ts"]
        summary_ts = self.summary_ts.get(cid)
        status_ts = summary_ts or fix_res_ts or ""
        if inv_id:
            self._transition_session(inv_id, "follow_up_running")

        res = self.agent_turn(cid, "verify", status_ts, {
            "incident_id": cid, "session_id": session_id, "fix": info["agent_fix"],
            "instruction_layers": self.instruction_layers(cid, inv_id),
        }, name=verify_name, investigation_id=inv_id)
        if inv_id:
            result = (res or {}).get("result") or {}
            self._finish_fix(cid, info, "applied" if result.get("recovered") is True else "unknown")
        self.events.add(cid, "agent_resumed", {
            "session_id": session_id, "container": verify_name, "host": socket.gethostname(),
        }, investigation_id=inv_id)
        if res is None:
            if inv_id:
                self._transition_session(inv_id, "failed")
            # The turn ended with an error (already logged). Still log the end once.
            self.events.add(cid, "agent_finished", {"session_id": session_id, "ok": False}, investigation_id=inv_id)
            if inv_id:
                milestones.record_report_revision(
                    self.store, self.org_id, inv_id,
                    {"finished": True, "investigation_end": True, "ok": False},
                    reason="revised", skip_if_unchanged=False,
                )
            return {"ok": False}
        if inv_id:
            self._transition_session(inv_id, "idle")
        body = dict(res.get("result") or {})
        metric_recovered = body.get("recovered") is True
        body["alert_stopped"] = metric_recovered and self._wait_for_alert_stopped(cid, inv_id)
        body["recovered"] = body["alert_stopped"]
        if metric_recovered and not body["alert_stopped"]:
            body["summary"] = "The metric recovered, but the alert has not been confirmed stopped."
        if body["recovered"]:
            self.close_investigations(cid)
        self._persist_scratchpad(cid, inv_id, turn="verify", body=body)
        try:
            rec_ts = self.post(cid, M.recovery_message(body), proactive=True)
            self.events.add(cid, "recovery_posted", {"message_ts": rec_ts, "result": body}, investigation_id=inv_id)
            if summary_ts:
                self.update_summary(
                    cid,
                    summary_ts,
                    "Recovered." if body.get("recovered") else "Not recovered yet.",
                    quiet=True,
                )
            if fix_res_ts and fix_res_ts != summary_ts:
                self.update_quiet(cid, fix_res_ts, M.fix_result_message(info["fix"], info["http_status"], info["user_id"]))
        except Exception as e:
            self.fail(cid, "I could not post the recovery message.", str(e))
        # Spec 4.3.1: agent_finished once, after the verify turn ended
        # (after recovery_posted, to keep the happy-path order).
        self.events.add(cid, "agent_finished", {"session_id": res.get("session_id", session_id), "ok": True},
                        investigation_id=inv_id)
        if inv_id:
            end_body = dict(body)
            end_body["finished"] = True
            end_body["investigation_end"] = True
            milestones.record_report_revision(
                self.store, self.org_id, inv_id, end_body, reason="revised", skip_if_unchanged=False,
            )
        # Feature B: after "Recovered", the runbook turn drafts a runbook for a person to approve.
        return {"ok": True, "recovered": bool(body.get("recovered"))}

    def _wait_for_alert_stopped(self, cid: str, inv_id: str | None) -> bool:
        investigation = store_investigations.get_investigation(self.store, self.org_id, inv_id) if inv_id else None
        alert_id = (investigation or {}).get("alert_record_id")
        end = time.monotonic() + ALERT_STOP_WAIT_SECONDS
        while True:
            if alert_id and store_alerts.was_resolved(self.store, self.org_id, alert_id):
                return True
            if not alert_id:
                try:
                    with urllib.request.urlopen("http://standin:8090/incidents", timeout=3) as response:
                        incidents = json.load(response)
                    if isinstance(incidents, list) and any(
                        isinstance(row, dict) and row.get("channel_id") == cid and row.get("alert_stopped") is True
                        for row in incidents
                    ):
                        return True
                except (OSError, ValueError):
                    return False
            if time.monotonic() >= end:
                return False
            self.sleep(2)

    # ---------- questions in the channel (feature A) ----------

    def default_slack_channel_pattern(self) -> str:
        return default_channel_pattern(PREFIX)

    def slack_channel_patterns(self, *, default_pattern: str | None = None) -> list[str]:
        default = self.default_slack_channel_pattern() if default_pattern is None else default_pattern
        try:
            return store_alerts.list_channel_patterns(self.store, self.org_id, default_pattern=default)
        except Exception as e:
            print(f"alert-filter channel pattern lookup failed: {M.redact(e)}", flush=True)
            return [default]

    def matching_channel_pattern(self, name: str, *, default_pattern: str | None = None) -> str | None:
        for pattern in self.slack_channel_patterns(default_pattern=default_pattern):
            if pattern and channel_pattern_matches(pattern, name):
                return pattern
        return None

    def channel_name_matches(self, name: str) -> bool:
        return self.matching_channel_pattern(name) is not None

    def channel_auto_joined(self, cid: str) -> bool:
        """True when the M05-02 auto-join webhook recorded `channel_seen` for this channel."""
        if not cid:
            return False
        try:
            rows = store_events.list_events(self.store, self.org_id, incident_id=cid, event_type="channel_seen")
        except Exception as e:
            print(f"auto-join channel_seen lookup failed: {M.redact(e)}", flush=True)
            return False
        return any((ev.get("data") or {}).get("source") == "auto_join_webhook" for ev in rows)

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
        # REQ-WF-046: mention replies bypass Flow.post's proactive_posting gate on purpose;
        # every @mention in an incident channel is answered regardless of quiet settings.
        text, blocks = M.redact_all(msg)
        return self.client.chat_postMessage(channel=channel, thread_ts=thread_ts, text=text, blocks=blocks)["ts"]

    def post_for_investigation(
        self,
        cid: str,
        inv_id: str,
        msg: tuple[str, list],
        *,
        proactive: bool = True,
    ) -> str | None:
        """Post investigation output in its Slack thread when this is an on-demand investigation."""
        inv = store_investigations.get_investigation(self.store, self.org_id, inv_id) if inv_id else None
        thread_ts = (inv or {}).get("thread_ts") or ""
        if thread_ts:
            return self.reply(cid, thread_ts, msg)
        return self.post(cid, msg, proactive=proactive)

    def _post_workflow_message(self, cid, inv_id, message, step, purpose):
        workflow_id = step.get("workflow_id")
        if not workflow_id:
            return self.post_for_investigation(cid, inv_id, message, proactive=True)

        def send():
            stamp = self.post_for_investigation(cid, inv_id, message, proactive=True)
            return {"outcome": "succeeded", "detail": stamp or "skipped"}

        result = dispatch_external_write(
            self.store, self.org_id, action_id=f"slack:{inv_id}:{workflow_id}:{purpose}",
            investigation_id=inv_id, workflow_id=workflow_id, worker_id=step["worker_id"],
            step_run_id=step["id"], lease_epoch=step.get("lease_epoch"), send_fn=send,
        )
        if result["outcome"] not in ("succeeded", "already_succeeded"):
            raise RuntimeError("Slack delivery needs reconciliation before retrying.")
        stamp = (result["dispatch"] or {}).get("outcome_detail")
        return stamp if stamp and stamp != "skipped" else None

    def alert_text_for_record(self, alert: dict) -> str:
        labels = alert.get("labels") or {}
        annotations = alert.get("annotations") or {}
        name = str(labels.get("alertname") or alert.get("source_id") or alert.get("fingerprint") or "alert")
        label_txt = ", ".join(f"{k}={v}" for k, v in sorted(labels.items()) if k != "alertname")
        summary = str(annotations.get("summary") or annotations.get("description") or "n/a")
        return (
            f":rotating_light: *Alert firing: {name}*\n"
            f"Labels: {label_txt or 'none'}\n"
            f"Fingerprint: {alert.get('fingerprint') or ''}\n"
            f"Value: {summary}\n"
            f"Started at: {alert.get('alert_time') or 'n/a'}"
        )

    def _reply_and_mark_rca(self, cid: str, ts: str, thread_ts: str, text: str, *, reason: str, source: str) -> None:
        try:
            self.reply(cid, thread_ts, M.ask_problem_message(text))
        except Exception as e:
            print(f"could not reply to /rca: {M.redact(e)}", flush=True)
            return
        with self.lock:
            self.asked.add((cid, ts))
        self.events.add(cid, "rca_rejected", {"ts": ts, "thread_ts": thread_ts, "reason": reason, "source": source})

    def _handle_rca_mention(
        self,
        event: dict,
        source: str,
        cid: str,
        ts: str,
        thread_ts: str,
        user: str,
        reference: str,
        requester_id: str,
        actor: ActorResult | None,
    ) -> None:
        """Start the investigate workflow for a manual-only alert, exactly once per alert."""
        if not reference:
            self._reply_and_mark_rca(
                cid, ts, thread_ts,
                "Use `/rca <alert id or fingerprint>` after the mention.",
                reason="missing_reference", source=source,
            )
            return

        alert = store_alerts.find_alert(self.store, self.org_id, reference)
        if alert is None:
            self._reply_and_mark_rca(
                cid, ts, thread_ts,
                "That alert has no filter match, so I cannot investigate it on demand.",
                reason="no_filter_match", source=source,
            )
            return
        if not alert.get("investigable"):
            self._reply_and_mark_rca(
                cid, ts, thread_ts,
                "That alert has no filter match, so I cannot investigate it on demand.",
                reason="not_investigable", source=source,
            )
            return

        trigger_source = "slack_dm" if event.get("channel_type") == "im" else "slack_mention"
        trigger_class = metering.classify_trigger(trigger_source, actor)
        starter_id = metering.resolve_starter_id(
            trigger_class, actor, fallback_starter_id=requester_id or user or None
        )
        alert_id = str(alert["id"])
        with self.lock:
            if alert_id in self.rca_starting:
                already_starting = True
            else:
                already_starting = False
                self.rca_starting.add(alert_id)
        if already_starting:
            self._reply_and_mark_rca(
                cid, ts, thread_ts,
                "An investigation for this alert is already starting.",
                reason="already_starting", source=source,
            )
            return

        try:
            alert_name = str((alert.get("labels") or {}).get("alertname") or alert.get("source_id") or reference)
            inv = store_investigations.get_or_create_by_alert(
                self.store,
                self.org_id,
                alert_id,
                owner_id=requester_id or user or None,
                slack_channel_id=cid,
                thread_ts=thread_ts,
                trigger_class=trigger_class,
                trigger_source=trigger_source,
                starter_id=starter_id,
                origin="slack",
                name=alert_name,
                started_at=alert.get("alert_time"),
            )
            inv_id = inv["id"]
            if store_sessions.get_latest_session(self.store, self.org_id, inv_id) is not None:
                self._reply_and_mark_rca(
                    cid, ts, thread_ts,
                    "This alert already has an investigation.",
                    reason="already_investigated", source=source,
                )
                return

            if inv.get("slack_channel_id") != cid or inv.get("thread_ts") != thread_ts:
                updated = store_investigations.update_investigation(
                    self.store,
                    self.org_id,
                    inv_id,
                    slack_channel_id=cid,
                    thread_ts=thread_ts,
                    trigger_class=trigger_class,
                    trigger_source=trigger_source,
                    starter_id=starter_id,
                )
                inv = updated or inv
            with self.lock:
                self.investigations[(cid, thread_ts)] = inv_id

            try:
                sess = store_sessions.create_session(
                    self.store,
                    self.org_id,
                    inv_id,
                    status="running",
                    owner_user_id=starter_id,
                    started_by="human",
                )
            except store_sessions.SessionCapacityError as exc:
                self.reply(cid, thread_ts, M.ask_problem_message(str(exc)))
                return
            with self.lock:
                self.session_rows[inv_id] = sess["id"]
                if starter_id:
                    self.session_owners[cid] = starter_id

            try:
                reply_ts = self.reply(cid, thread_ts, M.ask_looking_message())
            except Exception as e:
                self.events.add(
                    cid,
                    "rca_failed",
                    {"ts": ts, "error": f"could not post Looking...: {M.redact(e)}"[:500]},
                )
                return
            with self.lock:
                self.asked.add((cid, ts))

            store_alerts.set_investigation_id(self.store, self.org_id, alert_id, inv_id)
            self.events.add(
                cid,
                "rca_received",
                {
                    "ts": ts,
                    "thread_ts": thread_ts,
                    "reply_ts": reply_ts,
                    "user": user,
                    "source": source,
                    "alert_id": alert_id,
                    "fingerprint": alert.get("fingerprint"),
                    "trigger_class": trigger_class,
                    "trigger_source": trigger_source,
                    "starter_id": starter_id,
                },
                investigation_id=inv_id,
            )
            self.start(
                self.run_rca_investigation,
                cid,
                thread_ts,
                reply_ts,
                dict(alert),
                inv_id,
                sess["id"],
                starter_id,
                trigger_class,
                trigger_source,
            )
        except Exception as e:
            print(f"/rca start failed in {cid}: {M.redact(e)}", flush=True)
            try:
                self.reply(cid, thread_ts, M.ask_problem_message("I could not start that investigation."))
                with self.lock:
                    self.asked.add((cid, ts))
            except Exception as post_err:
                print(f"could not report /rca failure: {M.redact(post_err)}", flush=True)
            self.events.add(cid, "rca_failed", {"ts": ts, "thread_ts": thread_ts, "error": str(e)[:500]})
        finally:
            with self.lock:
                self.rca_starting.discard(alert_id)

    def run_rca_investigation(
        self,
        cid: str,
        thread_ts: str,
        reply_ts: str,
        alert: dict,
        inv_id: str,
        session_row_id: str,
        starter_id: str | None,
        trigger_class: str,
        trigger_source: str,
    ) -> None:
        """Worker half of `/rca`: reuse the durable investigate workflow in the mention's thread."""
        try:
            volume_name = f"cinipal-agent-state-rca-{inv_id}"
            store_investigations.assign_sandbox(self.store, self.org_id, inv_id, volume_name)
            store_ledger.append_ledger_entry(
                self.store,
                self.org_id,
                inv_id,
                "sandbox",
                {"volume_name": volume_name},
            )
            try:
                metering.record_investigation_unit(
                    self.store,
                    self.org_id,
                    inv_id,
                    trigger_class=trigger_class,
                    trigger_source=trigger_source,
                    starter_id=starter_id,
                    cap_notifier=self.cap_notifier,
                )
            except metering.DuplicateInvestigationUnitError:
                pass
            alert_text = self.alert_text_for_record(alert)
            store_ledger.append_ledger_entry(
                self.store,
                self.org_id,
                inv_id,
                "message",
                {"role": "alert", "text": alert_text},
            )
            self.workflow.submit_investigate(
                investigation_id=inv_id,
                cid=cid,
                channel_name=self.channel_name(cid),
                alert_text=alert_text,
                status_ts=reply_ts,
                session_row_id=session_row_id,
            ).get_result()
            self.events.add(
                cid,
                "rca_finished",
                {"thread_ts": thread_ts, "alert_id": alert.get("id")},
                investigation_id=inv_id,
            )
        except Exception as e:
            self.events.add(cid, "rca_failed", {"thread_ts": thread_ts, "error": str(e)[:500]}, investigation_id=inv_id)
            self.update_quiet(cid, reply_ts, M.ask_problem_message("The investigation failed to run."))

    def _investigation_for_reply(self, cid: str, thread_ts: str) -> dict | None:
        inv = store_investigations.get_by_slack_thread(self.store, self.org_id, cid, thread_ts)
        if inv is not None:
            return inv
        for row in reversed(store_events.list_events(
            self.store, self.org_id, incident_id=cid, event_type="root_cause_posted",
        )):
            if row["data"].get("message_ts") == thread_ts and row["investigation_id"]:
                return store_investigations.get_investigation(self.store, self.org_id, row["investigation_id"])
        return None

    def on_investigation_reply(self, event: dict) -> None:
        cid, ts, user = (event.get(key) for key in ("channel", "ts", "user"))
        thread_ts = event.get("thread_ts")
        text = event.get("text") or ""
        if (not all((cid, ts, user, thread_ts, text)) or thread_ts == ts
                or user == self.bot_user_id or event.get("subtype") or event.get("bot_id")
                or re.search(rf"<@{re.escape(self.bot_user_id)}(?:\|[^>]*)?>", text)):
            return
        if self.handle_postmortem_followup(cid, thread_ts, text):
            return
        inv = self._investigation_for_reply(cid, thread_ts)
        if inv is None:
            return
        # Follow-ups still run after a stop; clear the flag so the ask turn is not treated as cancelled work.
        if inv.get("stop_requested") or inv.get("status") in ("stopped", "failed"):
            store_investigations.set_stop_requested(
                self.store, self.org_id, inv["id"], requested=False, actor_id=user
            )
        # Same path as on_mention: run the ask turn and post the answer in this thread.
        self.on_mention(event, "slack_thread")

    def on_mention(self, event: dict, source: str, *, correction_investigation: str | None = None) -> None:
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
            self._handle_mention(event, source, cid, ts, user, correction_investigation=correction_investigation)
        finally:
            with self.lock:
                self.asking.discard(key)

    def _handle_mention(self, event: dict, source: str, cid: str, ts: str, user: str,
                        *, correction_investigation: str | None = None) -> None:
        thread_ts = event.get("thread_ts") or ts
        try:
            name = self.channel_name(cid)
        except Exception as e:
            print(f"mention {cid}/{ts} not handled: conversations.info failed: {M.redact(e)}", flush=True)
            return
        requester_id = user
        requester_label = f"<@{user}>" if user else "another user"
        actor: ActorResult | None = None
        if self.actor_client is not None or correction_investigation:
            if not user:
                return
            slack_user, actor, why = self.resolve_slack_actor(user, team_id=event.get("team") or "")
            if slack_user is None:
                print(f"mention {cid}/{ts} ignored: {why}", flush=True)
                return
            if actor is not None:
                if actor.is_bot:
                    print(f"mention {cid}/{ts} ignored: bot actor refused", flush=True)
                    return
                if not actor.has_role():
                    reason = actor.reason or ("role_denied" if actor.mapped else "not_linked")
                    self.ephemeral(cid, user, self._refusal_message(actor, action="ask questions"))
                    with self.lock:
                        self.asked.add((cid, ts))
                    self.events.add(
                        cid,
                        "ask_rejected",
                        {"ts": ts, "thread_ts": thread_ts, "reason": reason, "source": source},
                        investigation_id=self.investigations.get((cid, "")),
                    )
                    return
                if actor.user_id:
                    requester_id = actor.user_id
                    requester_label = actor.email or requester_label
        if not user:
            return
        identity_confirmed = bool(actor is not None and actor.mapped and actor.user_id)
        requester = slack_requester(
            user,
            person_id=actor.user_id if identity_confirmed and actor is not None else None,
            identity_confirmed=identity_confirmed,
        )
        question = self.question_text(event.get("text", ""))
        rca_reference = parse_rca_command(question) if correction_investigation is None else None
        if rca_reference is not None:
            self._handle_rca_mention(
                event, source, cid, ts, thread_ts, user, rca_reference, requester_id, actor
            )
            return
        if not correction_investigation and not self.channel_name_matches(name) and not self.channel_auto_joined(cid):
            try:
                self.reply(cid, thread_ts, M.ask_outside_message())
            except Exception as e:
                print(f"could not reply outside an incident channel: {M.redact(e)}", flush=True)
                return
            with self.lock:
                self.asked.add((cid, ts))
            self.events.add(cid, "ask_outside", {"ts": ts, "user": user, "source": source, "channel_name": name})
            return
        if self._setup_gate_open(cid, thread_ts=thread_ts, user=user, ts=ts):
            with self.lock:
                self.asked.add((cid, ts))
            return
        if correction_investigation is None and self.handle_postmortem_mention(cid, ts, thread_ts, user, question):
            return

        thread_inv = (
            self._investigation_for_reply(cid, thread_ts)
            if event.get("thread_ts") and not correction_investigation else None
        )
        thread_investigation = correction_investigation or (thread_inv or {}).get("id")
        channel_inv_id = thread_investigation or self.investigations.get((cid, ""))
        sess_row = None
        if channel_inv_id:
            sess_row = store_sessions.get_latest_session(self.store, self.org_id, channel_inv_id)
        with self.lock:
            owner_id = (sess_row or {}).get("owner_user_id")
            if thread_investigation is None:
                owner_id = owner_id or self.session_owners.get(cid)
            owner_label = self.session_owner_labels.get(cid)
        if owner_id and requester_id and owner_id != requester_id:
            if correction_investigation:
                return
            display_owner = owner_label or (f"<@{owner_id}>" if owner_id.startswith("U") else owner_id)
            try:
                self.reply(
                    cid,
                    thread_ts,
                    M.ask_problem_message(
                        f"This session belongs to {display_owner}. "
                        "Another account cannot continue it — start a new session to ask a follow-up."
                    ),
                )
            except Exception as e:
                print(f"could not reply with session ownership notice: {M.redact(e)}", flush=True)
                return
            with self.lock:
                self.asked.add((cid, ts))
            self.events.add(
                cid,
                "ask_rejected",
                {"ts": ts, "thread_ts": thread_ts, "reason": "not_session_owner", "source": source},
                investigation_id=channel_inv_id,
            )
            return
        trigger_source = "slack_dm" if event.get("channel_type") == "im" else "slack_mention"
        if correction_investigation:
            session_id = (sess_row or {}).get("agent_session_id")
            if not session_id or not question or self._ask_retention_swept(cid):
                return
            with self.lock:
                self.asked.add((cid, ts))
            self.events.add(cid, "ask_received", {
                "ts": ts, "thread_ts": thread_ts, "user": user, "source": source, "question": question,
            }, investigation_id=correction_investigation)
            self.start(self.answer_correction, cid, thread_ts, question, user, correction_investigation,
                       session_id, requester_id, trigger_source, requester)
            return
        if owner_id is None and requester_id and sess_row is not None:
            updated_sess = store_sessions.set_owner_user_id(self.store, self.org_id, sess_row["id"], requester_id)
            claimed_owner = (updated_sess or {}).get("owner_user_id") or requester_id
            with self.lock:
                self.session_owners[cid] = claimed_owner
                if claimed_owner == requester_id:
                    self.session_owner_labels[cid] = requester_label
        elif owner_id is None and requester_id:
            with self.lock:
                self.session_owners[cid] = requester_id
                self.session_owner_labels[cid] = requester_label

        trigger_class = metering.classify_trigger(trigger_source, actor)
        starter_id = metering.resolve_starter_id(
            trigger_class, actor, fallback_starter_id=requester_id or user or None
        )

        # Follow-up detection (M12-04): if an investigation already exists in this channel
        # or on this thread, link to it as parent, write no new usage unit, and land
        # all follow-up turn tokens on the parent investigation. Follow-ups skip the
        # pre-start limit check (M12-06 / M12-07).
        parent_inv_id = channel_inv_id
        if parent_inv_id is None:
            root_row = store_investigations.get_by_slack_thread(self.store, self.org_id, cid, "")
            if root_row:
                parent_inv_id = root_row["id"]
        if parent_inv_id is None:
            existing_thread = store_investigations.get_by_slack_thread(self.store, self.org_id, cid, thread_ts)
            if existing_thread:
                parent_inv_id = existing_thread.get("parent_investigation_id") or existing_thread["id"]

        if parent_inv_id is None:
            cap_decision = caps.check_manual_work(
                self.store,
                self.org_id,
                "investigation",
                starter_id=starter_id,
            )
            if not cap_decision.allowed and cap_decision.reason == "cap_monthly":
                resets_iso = (
                    cap_decision.resets_at.astimezone(timezone.utc).isoformat(timespec="seconds")
                    if cap_decision.resets_at is not None
                    else None
                )
                with self.lock:
                    self.asked.add((cid, ts))
                self.events.add(cid, "investigation_refused", {
                    "ts": ts,
                    "thread_ts": thread_ts,
                    "user": user,
                    "source": source,
                    "reason": cap_decision.reason,
                    "scope_type": cap_decision.scope_type,
                    "scope_id": cap_decision.scope_id,
                    "window": cap_decision.window,
                    "resets_at": resets_iso,
                    "trigger_class": trigger_class,
                    "trigger_source": trigger_source,
                })
                if user:
                    self.ephemeral(
                        cid,
                        user,
                        M.cap_refused_message(
                            reason=cap_decision.reason or "cap_monthly",
                            resets_at_iso=resets_iso,
                            manual=True,
                        )[0],
                    )
                return
            thread_inv_id = self.ensure_investigation(
                cid,
                thread_ts,
                owner_id=requester_id or user,
                trigger_class=trigger_class,
                trigger_source=trigger_source,
                starter_id=starter_id,
                parent_investigation_id=None,
            )
            decision = limits.check_before_start(
                self.limit_store,
                self.org_id,
                trigger_class,
                actor if actor is not None else starter_id,
                investigation_id=thread_inv_id,
                trigger_source=trigger_source,
                starter_id=starter_id,
                parent_investigation_id=None,
            )
            if decision.refused:
                if user:
                    self.ephemeral(cid, user, limits.format_refusal_text(decision))
                with self.lock:
                    self.asked.add((cid, ts))
                self.events.add(
                    cid,
                    "investigation_refused",
                    {
                        "ts": ts,
                        "thread_ts": thread_ts,
                        "user": user,
                        "source": source,
                        "reason": decision.reason,
                        "scope": decision.scope,
                        "scope_id": decision.scope_id,
                        "window": decision.window,
                        "resets_at": decision.to_dict()["resets_at"],
                        "limit_value": decision.limit_value,
                        "used": decision.used,
                        "state": decision.state,
                        "trigger_class": trigger_class,
                        "trigger_source": trigger_source,
                        "starter_id": starter_id,
                    },
                    investigation_id=thread_inv_id,
                )
                return
            if decision.is_unavailable:
                try:
                    self.events.add(
                        cid,
                        "limit_check_unavailable",
                        {
                            "ts": ts,
                            "thread_ts": thread_ts,
                            "user": user,
                            "source": source,
                            "trigger_class": trigger_class,
                            "trigger_source": trigger_source,
                            "starter_id": starter_id,
                            "error": decision.error,
                        },
                        investigation_id=thread_inv_id,
                    )
                except Exception as e:
                    print(f"could not log limit_check_unavailable: {M.redact(e)}", flush=True)
            budget_res = self._check_budget("ask")
            if budget_res.refused:
                self.events.add(
                    cid,
                    "investigation_refused",
                    {
                        "reason": "budget_exceeded",
                        "budget_class": budget_res.budget_class,
                        "window": budget_res.window,
                        "limit": budget_res.limit,
                        "count": budget_res.count,
                        "resets_at": budget_res.to_dict()["resets_at"],
                        "turn": "ask",
                        "ts": ts,
                        "thread_ts": thread_ts,
                        "user": user,
                        "source": source,
                        "trigger_class": trigger_class,
                        "trigger_source": trigger_source,
                        "starter_id": starter_id,
                    },
                    investigation_id=thread_inv_id,
                )
                try:
                    self.reply(
                        cid,
                        thread_ts,
                        M.budget_refused_message(
                            budget_class=budget_res.budget_class,
                            window=budget_res.window or "hour",
                            limit=budget_res.limit or 0,
                            resets_at_iso=budget_res.to_dict()["resets_at"],
                        ),
                    )
                except Exception as e:
                    print(f"could not post budget refusal reply: {M.redact(e)}", flush=True)
                return
            if not decision.reserved or self.limit_store is not self.store:
                try:
                    metering.record_investigation_unit(
                        self.store,
                        self.org_id,
                        thread_inv_id,
                        trigger_class=trigger_class,
                        trigger_source=trigger_source,
                        starter_id=starter_id,
                        parent_investigation_id=None,
                        cap_notifier=self.cap_notifier,
                    )
                except metering.DuplicateInvestigationUnitError:
                    pass
                except Exception as e:
                    if not decision.is_unavailable:
                        raise
                    print(f"metering unit skipped during fail-open: {M.redact(e)}", flush=True)
            else:
                try:
                    self.cap_notifier.check_and_notify(
                        self.org_id,
                        trigger_class=trigger_class,
                        scopes=store_limits.scopes_for_unit(self.org_id, trigger_class, starter_id=starter_id),
                    )
                except Exception as e:
                    print(f"cap notification check failed: {M.redact(e)}", flush=True)
            metering_inv_id = thread_inv_id
        else:
            thread_inv_id = self.ensure_investigation(
                cid,
                thread_ts,
                owner_id=requester_id or user,
                trigger_class=trigger_class,
                trigger_source=trigger_source,
                starter_id=starter_id,
                parent_investigation_id=parent_inv_id,
            )
            metering_inv_id = parent_inv_id

        # REQ-WF-046: always answer @mentions in the thread via reply(), never gated by proactive_posting.
        try:
            reply_ts = self.reply(cid, thread_ts, M.ask_looking_message())
        except Exception as e:
            self.events.add(cid, "ask_failed", {"ts": ts, "error": f"could not post Looking...: {M.redact(e)}"[:500]})
            return
        with self.lock:
            self.asked.add((cid, ts))

        store_ledger.append_ledger_entry(
            self.store,
            self.org_id,
            thread_inv_id,
            "message",
            {"role": "user", "user": user, "ts": ts, "thread_ts": thread_ts, "text": question},
        )
        # Logged after the reply: restore() reads it as "handled".
        ask_event_data = {
            "ts": ts, "thread_ts": thread_ts, "user": user, "source": source,
            "question": question, "reply_ts": reply_ts,
            "trigger_class": trigger_class, "trigger_source": trigger_source,
            "starter_id": starter_id,
        }
        if parent_inv_id is not None:
            ask_event_data["parent_investigation_id"] = parent_inv_id
        self.events.add(cid, "ask_received", ask_event_data, investigation_id=thread_inv_id)
        self.start(self.answer_question, cid, ts, reply_ts, question, user, time.time(), metering_inv_id,
                   requester_id, trigger_source, thread_ts, bool(thread_investigation), requester)

    def answer_correction(self, cid: str, thread_ts: str, question: str, user: str,
                          investigation_id: str, session_id: str, requester_id: str,
                          trigger_source: str, requester: dict | None = None) -> None:
        spec = {
            "turn": "ask", "question": question, "user": user, "session_id": session_id, "check_retention": True,
            "options": {
                "correction_only": True, "in_investigation_thread": True,
                "requester_id": requester_id, "trigger_source": trigger_source, "requester": requester,
            },
        }
        res = self.run_agent(
            cid, "ask", lambda: self.restore_agent_input(cid, investigation_id, spec), lambda *_: None,
            timeout=ASK_TIMEOUT, investigation_id=investigation_id,
            **({"input_spec": spec} if self.workflow.use_dbos else {}),
        )
        proposal = (res.get("result") or {}).get("proposal") if res.get("ok") else None
        if isinstance(proposal, dict) and proposal.get("correction") is True:
            self._maybe_rerun_corrected_alert(cid, thread_ts, investigation_id, question, user)
            self.knowledge_proposals.propose_from_chat(
                cid, thread_ts, investigation_id, proposal, asked_by=user, correction_allowed=True,
            )

    def _maybe_rerun_corrected_alert(self, cid, thread_ts, investigation_id, question, user):
        notes = store_events.list_events(
            self.store, self.org_id, investigation_id=investigation_id, event_type="alert_correction",
        )
        normalized = " ".join(question.casefold().split())
        if normalized and all((row.get("data") or {}).get("context") != normalized for row in notes):
            self.events.add(cid, "alert_correction", {"context": normalized, "thread_ts": thread_ts, "user_id": user},
                            investigation_id=investigation_id)
            self._rerun_corrected_alert(cid, thread_ts, investigation_id, question)

    def _rerun_corrected_alert(self, cid, thread_ts, inv_id, correction):
        row = store_investigations.get_investigation(self.store, self.org_id, inv_id)
        if not row or row.get("trigger_source") != "alert":
            return
        alert, _ = self._paging_context(inv_id)
        text = self.alert_text_for_record(alert) if alert else ""
        if not text:
            return
        result = self.agent_turn(
            cid, "triage", "", {"alert_text": text, "alert_correction": correction}, investigation_id=inv_id,
        )
        if not result or not result.get("ok"):
            return
        body = result.get("result") or {}
        verdict = body.get("verdict")
        if verdict in triage.VERDICTS:
            self.reply(cid, thread_ts, M.triage_message(body, inv_id))
            self._apply_alert_verdict(cid, inv_id, verdict)

    def _ask_retention_swept(self, cid: str) -> bool:
        if not self.store.is_memory:
            from .store.retention import session_volume_expired

            return session_volume_expired(self.store, self.org_id, cid) or bool(store_events.list_events(
                self.store, self.org_id, incident_id=cid, event_type="raw_telemetry_swept",
            ))
        manager = getattr(self, "retention", None)
        return (manager is not None and manager.is_swept(cid)) or retention.RetentionManager(self.events).is_swept(cid)

    def _ask_input(self, cid: str, session_id: str | None, question: str, user: str,
                   investigation_id: str | None, *, skill: str | None = None, skill_body: str = "",
                   in_investigation_thread: bool = False, correction_only: bool = False,
                   requester_id: str | None = None, trigger_source: str | None = None,
                   requester: dict | None = None) -> dict:
        if requester is None and user and (trigger_source or "").startswith("slack"):
            confirmed = bool(requester_id and requester_id != user)
            requester = slack_requester(
                user,
                person_id=requester_id if confirmed else None,
                identity_confirmed=confirmed,
            )
        input_obj = {"incident_id": cid, "session_id": session_id, "question": question,
                     "asked_by": user, "asked_at": now_iso(), "available_skills": self.skill_discovery_block(),
                     "instruction_layers": self.instruction_layers(
                         cid, investigation_id, requester_id=requester_id, trigger_source=trigger_source,
                     )}
        if requester is not None:
            input_obj["requester"] = validate_requester(requester)
        if skill is not None:
            input_obj.pop("question")
            input_obj.update(skill=skill, skill_input=question, skill_body=skill_body)
        if in_investigation_thread:
            input_obj["in_investigation_thread"] = True
        if correction_only:
            input_obj["correction_only"] = True
        alert_name = self.alert_name_for_investigation(cid, investigation_id)
        if alert_name:
            input_obj["alert_name"] = alert_name
        memories = self.memory_input(question, alert_name) if skill is None else None
        if memories:
            input_obj["memories"] = memories
        return input_obj

    def instruction_layers(
        self, cid: str, investigation_id: str | None = None, *,
        requester_id: str | None = None, trigger_source: str | None = None,
    ) -> list[dict[str, str]]:
        inv = (
            store_investigations.get_investigation(self.store, self.org_id, investigation_id)
            if investigation_id else None
        ) or {}
        owner_id = requester_id or inv.get("owner_id") or inv.get("starter_id")
        source = trigger_source or ("web" if inv.get("origin") == "web" else inv.get("trigger_source"))
        if source == "web":
            surface = "web"
        elif source == "slack_dm":
            surface = "slack_dm"
        else:
            surface = "slack_channel"
        return instructions.resolve(self.store, self.org_id, instructions.Context(
            surface, owner_id=owner_id if owner_id and org_user_id(owner_id) else None, channel_id=cid,
        ))

    def answer_question(
        self,
        cid: str,
        ts: str,
        reply_ts: str,
        question: str,
        user: str,
        t0: float,
        investigation_id: str | None = None,
        requester_id: str | None = None,
        trigger_source: str | None = None,
        thread_ts: str | None = None,
        in_investigation_thread: bool = False,
        requester: dict | None = None,
        *,
        skill: str | None = None,
        skill_body: str = "",
        standalone_skill: bool = False,
    ) -> None:
        """Runs in its own thread. The `ask` turn waits in the channel queue, then the
        "Looking..." message is updated with the answer."""
        instruction_change = (
            re.fullmatch(r"from now on\b[\s,:]*(.*)", question, re.IGNORECASE | re.DOTALL)
            if skill is None else None
        )
        if not question and skill is None:
            res = {"ok": False, "error": "empty question"}
            problem = "Ask me something after the mention, for example: why not just restart?"
        elif self._ask_retention_swept(cid):
            self.update_quiet(cid, reply_ts, M.ask_problem_message(retention.RETENTION_DELETED_MESSAGE))
            self.events.add(cid, "ask_retention_deleted", {"ts": ts, "reply_ts": reply_ts})
            return
        elif instruction_change:
            try:
                self.knowledge_proposals.propose_from_chat(
                    cid, thread_ts or ts, investigation_id, {"body": instruction_change[1]},
                    asked_by=user, personal_owner_id=requester_id or "",
                )
            except ValueError as e:
                self.update_quiet(cid, reply_ts, M.ask_problem_message(str(e)))
            else:
                self.update_quiet(cid, reply_ts, M.status_message(
                    "I drafted a personal instruction change. Nothing is saved until you approve."
                ))
            return
        else:
            decision_reply = None if skill is not None else answer_decision_count_question(
                question,
                store=self.decision_store,
                org_id=self.org_id,
            )
            if decision_reply is not None:
                self.update(cid, reply_ts, decision_reply["answer"])
                self.events.add(
                    cid,
                    "ask_answered",
                    {
                        "ts": ts,
                        "reply_ts": reply_ts,
                        "elapsed_s": round(time.time() - t0, 2),
                        "result": {"answer": decision_reply["answer"], "evidence": []},
                    },
                    investigation_id=investigation_id,
                )
                return
            spec = {
                "turn": "ask", "question": question, "user": user,
                "options": {
                    "skill": skill, "skill_body": skill_body, "in_investigation_thread": in_investigation_thread,
                    "correction_only": in_investigation_thread, "requester_id": requester_id,
                    "trigger_source": trigger_source, "requester": requester,
                },
            }
            res = self.run_agent(
                cid, "ask", lambda: self.restore_agent_input(cid, investigation_id, spec), lambda *_: None,
                timeout=ASK_TIMEOUT, investigation_id=investigation_id,
                **({"channel_partition": True} if standalone_skill else {}),
                **({"input_spec": spec} if self.workflow.use_dbos else {}),
            )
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
        with self.lock:
            ask_session_row = self.session_rows.get(investigation_id or "")
        try:
            self.update(
                cid,
                reply_ts,
                M.ask_answer_message(
                    body, investigation_id=investigation_id, session_id=ask_session_row if skill is None else None,
                    skill_names=res.get("invoked_skills", (skill,) if skill else ()),
                ),
            )
        except Exception as e:
            self.events.add(cid, "ask_failed", {"ts": ts, "reply_ts": reply_ts,
                                                "error": f"could not post the answer: {M.redact(e)}"[:500]})
            return
        self.events.add(cid, "ask_answered", {
            "ts": ts, "reply_ts": reply_ts, "session_id": res.get("session_id"),
            "seconds": round(time.time() - t0, 1), "result": body,
        })
        if skill is None and body.get("proposal"):
            try:
                if (in_investigation_thread and investigation_id and not question.rstrip().endswith("?")
                        and body["proposal"].get("correction") is True):
                    self._maybe_rerun_corrected_alert(cid, thread_ts or ts, investigation_id, question, user)
                self.knowledge_proposals.propose_from_chat(
                    cid, thread_ts or ts, investigation_id, body["proposal"], asked_by=user,
                    correction_allowed=in_investigation_thread,
                )
            except ValueError as e:
                self.reply(cid, thread_ts or ts, M.ask_problem_message(str(e)))

    # ---------- preflight (spec 6, preflight step 3 and 4) ----------

    def run_preflight(self, cid: str, name: str, already_joined: bool = False) -> None:
        try:
            if not already_joined:
                self.join(cid)
            ts = self.post(cid, M.preflight_message(), proactive=False)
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
            {"type": "section", "block_id": "cinipal_preflight",
             "text": {"type": "mrkdwn", "text": f"Preflight click received from <@{user_id}>."}}]))
