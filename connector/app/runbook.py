"""Feature B: a runbook at the end of the incident, approved by a person.

After the "Recovered" message, a `runbook` agent turn (it resumes the incident's session)
writes a draft. The connector posts it as a top-level channel message with three buttons:
Approve, Edit, Discard. Only a click by a person writes to the knowledge base (kb.py):
- Approve: save the draft as it is.
- Edit: a Slack modal with the draft; its submit saves the edited text.
- Discard: save nothing.
A draft is decided once. Clicks by bots, later clicks and unknown draft ids save nothing.
A draft is a row in the knowledge store and a `runbook` task (tasks.py), so it survives a restart.
"""

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone

from slack_sdk.errors import SlackApiError

from . import kb, legacy_import
from .messages import progress_from_line, redact
from .store import DEFAULT_ORG_ID, MemoryStore, ProposalStaleError, knowledge, knowledge_proposals

RUNBOOK_TIMEOUT = 240     # seconds; the agent script stops claude after 200 s
MAX_DRAFT = 2900          # Slack section text limit is 3000 characters (after escaping)
STATUS_MIN_GAP = 2.0
EDIT_CALLBACK = "runbook_edit_modal"
EDIT_BLOCK, EDIT_ACTION = "runbook_text", "runbook_text_input"
STALE_TEXT = "This runbook changed after the draft was written. Ask for a new draft."


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def escape(text: str) -> str:
    """Slack wants &, < and > escaped in message text."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fit_draft(text) -> tuple[str, bool]:
    """The draft as it will be shown and saved: line ends cleaned, at most MAX_DRAFT
    characters after escaping (whole lines are cut from the end). Returns (text, cut)."""
    text = redact(str(text or "")).replace("\r\n", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")
    if len(escape(text)) <= MAX_DRAFT:
        return text, False
    lines = text.split("\n")
    while lines and len(escape("\n".join(lines))) > MAX_DRAFT:
        lines.pop()
    return "\n".join(lines).rstrip(), True


def clean_name(name: str) -> str:
    """A person's name for the approval header (one line, no characters that break it)."""
    name = re.sub(r"[\r\n|<>()]+", " ", str(name or "")).replace("--", "-")
    return re.sub(r"\s+", " ", name).strip()[:80]


# ---------- Slack messages (pure) ----------

def _section(block_id: str, text: str) -> dict:
    return {"type": "section", "block_id": block_id, "text": {"type": "mrkdwn", "text": text[:MAX_DRAFT]}}


def status_message(line: str) -> tuple[str, list]:
    text = f":memo: {line}"
    return text, [_section("runbook_status", text)]


def draft_message(d: dict, decision: str | None = None) -> tuple[str, list]:
    """The draft: an intro, block `runbook_draft` with the draft text only, then the three
    buttons (all with the draft id as value), or the decision line instead of the buttons."""
    path = f"`{kb.runbook_rel(d['runbook_id'])}`"
    if d.get("kind") == "update":
        lines = [f":memo: *Runbook draft*: an update of {path}"]
    else:
        lines = [f":memo: *Runbook draft*: a new runbook, {path}"]
    if d.get("what_changed"):
        lines.append(escape(d["what_changed"]))
    if d.get("cut"):
        lines.append("_The draft was too long, so I cut its last lines._")
    if decision is None:
        lines.append("Approve saves it to the knowledge base. Edit lets you change it first. "
                     "Discard drops it. Nothing is saved without a click.")
    blocks = [
        _section("runbook_draft_intro", "\n".join(lines)),
        {"type": "section", "block_id": "runbook_draft",
         "text": {"type": "mrkdwn", "text": escape(d["text"]), "verbatim": True}},
    ]
    if decision is None:
        value = d["id"]
        blocks.append({
            "type": "actions",
            "block_id": "runbook_draft_actions",
            "elements": [
                {"type": "button", "action_id": "runbook_approve", "style": "primary",
                 "text": {"type": "plain_text", "text": "Approve"}, "value": value},
                {"type": "button", "action_id": "runbook_edit",
                 "text": {"type": "plain_text", "text": "Edit"}, "value": value},
                {"type": "button", "action_id": "runbook_discard", "style": "danger",
                 "text": {"type": "plain_text", "text": "Discard"}, "value": value},
            ],
        })
    else:
        blocks.append(_section("runbook_draft_decision", decision))
    return f"Runbook draft for {kb.runbook_rel(d['runbook_id'])}: Approve, Edit or Discard.", blocks


def edit_view(d: dict) -> dict:
    """The Edit modal: one multi-line text field that holds the draft."""
    return {
        "type": "modal",
        "callback_id": EDIT_CALLBACK,
        "private_metadata": d["id"],
        "title": {"type": "plain_text", "text": "Edit the runbook"},
        "submit": {"type": "plain_text", "text": "Save"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {"type": "context", "elements": [{
                "type": "mrkdwn",
                "text": f"Save puts this text in the knowledge base as `{kb.runbook_rel(d['runbook_id'])}`. "
                        "Your name and the time go on top."}]},
            {"type": "input", "block_id": EDIT_BLOCK,
             "label": {"type": "plain_text", "text": "Runbook"},
             "element": {"type": "plain_text_input", "action_id": EDIT_ACTION, "multiline": True,
                         "initial_value": d["text"], "max_length": 3000}},
        ],
    }


def note_body(d: dict, approver_name: str, at: str, edited: bool) -> str:
    """The incident note that goes with a saved runbook (plain code, from the incident's results)."""
    inc = d.get("incident") or {}
    day = datetime.now(timezone.utc).strftime("%d %b %Y").lstrip("0")
    lines = [f"# Incident note: {d['channel_name']}, {day}", ""]
    lines.append(f"Runbook: `{kb.runbook_rel(d['runbook_id'])}` "
                 f"({'updated' if d.get('kind') == 'update' else 'new'} after this incident"
                 f"{', edited by a person' if edited else ''}). Approved by {approver_name} at {at}.")
    lines += ["", "## What happened", "", inc.get("summary") or "(no root cause summary)"]
    if inc.get("component"):
        lines.append(f"Component: `{inc['component']}`. Trigger: `{inc.get('trigger') or '?'}`.")
    lines += ["", "## Fix", ""]
    fix = f"`{inc.get('fix_action') or '?'}` on `{inc.get('fix_target') or '?'}`"
    if inc.get("fix_approved_name") or inc.get("fix_approved_by"):
        fix += f", approved by {inc.get('fix_approved_name') or inc.get('fix_approved_by')}"
    lines.append(fix + ".")
    if inc.get("recovery"):
        lines.append(inc["recovery"])
    return "\n".join(lines) + "\n"


# ---------- the draft store (survives a restart) ----------

class DraftStore:
    """Runbook drafts as knowledge-document-backed rows.

    Each draft is one JSON document below `knowledge-proposals/runbooks/`. The document
    body holds the draft payload, so a connector restart restores open drafts and their
    Slack message references without using `runbook-drafts.json` as state.
    """

    PREFIX = "knowledge-proposals/runbooks/"

    def __init__(self, store=None, org_id: str = DEFAULT_ORG_ID, legacy_path: str | None = None):
        # DraftStore(path) is kept as a compatibility shape for older tests; new callers pass
        # the shared store explicitly. The JSON file is only a one-time legacy import either way.
        if isinstance(store, (str, os.PathLike)):
            legacy_path = str(store) if legacy_path is None else legacy_path
            store = MemoryStore()
        self.store = store if store is not None else MemoryStore()
        self.org_id = org_id
        self.legacy_path = legacy_path
        self.lock = threading.RLock()
        self.imported: list[dict] = []  # drafts that came from the JSON file in this start
        if legacy_path:
            try:
                legacy_import.cutover_legacy_drafts(self.store, org_id, legacy_path,
                                                    persist_and_verify_fn=self._persist_legacy)
            except Exception as e:  # incident response must still start; the next start tries again
                print(f"runbook drafts: legacy import failed: {redact(e)}", flush=True)

    @property
    def legacy_imported(self) -> int:
        return len(self.imported)

    def _path(self, draft_id: str) -> str:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", str(draft_id or "")).strip(".-") or "unknown"
        return f"{self.PREFIX}{safe}.json"

    def _decode(self, document_id: str, version: int) -> dict | None:
        row = knowledge.get_document_version(
            self.store, self.org_id, document_id=document_id, version=version
        )
        if not row:
            return None
        try:
            data = json.loads(row["body"])
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def _write_row(self, d: dict) -> None:
        state = str(d.get("state") or "open")
        knowledge.put_document_version(
            self.store,
            self.org_id,
            path=self._path(d["id"]),
            body=json.dumps(d, sort_keys=True, default=str),
            kind="runbook",
            title=f"Runbook draft {d.get('runbook_id') or ''}".strip(),
            content_type="application/json",
            source="runbook-draft",
            status="publishing" if state in ("open", "saving") else "active",
            created_by=d.get("created_by"),
        )
        self._sync_proposal(d)

    def _sync_proposal(self, d: dict) -> dict | None:
        """Ensure a matching row exists in `knowledge_proposals` for this runbook draft."""
        draft_id = str(d.get("id") or "")
        if not draft_id:
            return None
        existing = knowledge_proposals.get_proposal(self.store, self.org_id, draft_id)
        if existing is None:
            rid = kb.clean_id(d.get("runbook_id")) or "runbook"
            base = d.get("base_sha")
            base_sha = None if base in (None, "", kb.NEW) else base
            return knowledge_proposals.create_proposal(
                self.store,
                self.org_id,
                kind="runbook_draft",
                source="investigation",
                target_path=kb.runbook_rel(rid),
                title=d.get("what_changed") or f"Runbook draft {rid}",
                body=d.get("text") or "",
                diff=d.get("diff"),
                base_sha256=base_sha,
                investigation_id=d.get("investigation_id"),
                slack_channel_id=d.get("channel"),
                slack_ts=d.get("message_ts"),
                metadata={
                    "runbook_id": rid,
                    "draft_kind": d.get("kind") or "new",
                    "expect_new": base in (None, "", kb.NEW) and d.get("kind") == "new",
                },
                legacy_draft_id=draft_id,
            )
        return knowledge_proposals.update_proposal_metadata(
            self.store,
            self.org_id,
            draft_id,
            slack_channel_id=d.get("channel"),
            slack_ts=d.get("message_ts"),
        )

    def _persist_legacy(self, _store, _org_id: str, prepared) -> tuple[int, int]:
        """Store the redacted open drafts of the old JSON file. Returns (new, readable now)."""
        with self.lock:
            for d in prepared.items:
                if self.get(d["id"]) is None:
                    self._write_row(d)
                    self.imported.append(d)
            return len(self.imported), sum(self.get(d["id"]) is not None for d in prepared.items)

    @property
    def drafts(self) -> dict[str, dict]:
        with self.lock:
            out = {}
            for doc in knowledge.list_documents(self.store, self.org_id, prefix=self.PREFIX):
                d = self._decode(doc["id"], doc["version"])
                if d and d.get("id"):
                    out[d["id"]] = d
            return out

    def get(self, draft_id: str) -> dict | None:
        with self.lock:
            doc = knowledge.get_document(self.store, self.org_id, self._path(draft_id))
            if not doc:
                return None
            d = self._decode(doc["id"], doc["version"])
            return dict(d) if d else None

    def put(self, d: dict) -> None:
        with self.lock:
            self._write_row(dict(d))

    def update(self, draft_id: str, **fields) -> dict | None:
        with self.lock:
            d = self.get(draft_id)
            if d is None:
                return None
            d.update(fields)
            self._write_row(d)
            return dict(d)

    def claim(self, draft_id: str, to_state: str) -> dict | None:
        """Move an open draft to `to_state`. None when it is unknown or not open (a second click)."""
        with self.lock:
            d = self.get(draft_id)
            if not d or d.get("state") != "open":
                return None
            d["state"] = to_state
            self._write_row(d)
            return dict(d)


# ---------- the flow ----------

class Runbooks:
    def __init__(self, flow):
        self.flow = flow
        default = os.path.join(os.path.dirname(flow.events.path) or ".", "runbook-drafts.json")
        legacy_path = os.environ.get("RUNBOOK_DRAFTS_PATH", default)
        self.store = DraftStore(flow.store, flow.org_id, legacy_path=legacy_path)
        print(f"runbook drafts: {len(self.store.drafts)} loaded "
              f"({self.store.legacy_imported} imported from the legacy file)", flush=True)
        for d in self.store.imported:
            flow.tasks.start_runbook(d.get("channel") or "", d["id"], state="standby",
                                     session_id=d.get("session_id"))

    # ---------- the runbook turn ----------

    def incident_facts(self, cid: str) -> dict:
        """What the event log (and analysis ledger) knows about the incident."""
        facts = {"seen": {}, "result": {}, "recovery": {}, "approved": {}}
        for ev in self.flow.events.get(cid):
            data = ev.get("data") or {}
            if ev.get("type") == "root_cause_posted":
                facts["seen"] = data.get("seen_before") or {}
                if data.get("result"):
                    facts["result"] = data.get("result") or {}
            elif ev.get("type") == "recovery_posted":
                facts["recovery"] = data.get("result") or {}
            elif ev.get("type") == "fix_approved":
                facts["approved"] = data
        if not facts["result"] and hasattr(self.flow, "store"):
            from .store import ledger as store_ledger
            inv_id = self.flow.investigations.get((cid, "")) if hasattr(self.flow, "investigations") else None
            if inv_id:
                entries = store_ledger.list_ledger_entries(
                    self.flow.store, self.flow.org_id, inv_id, kind="analysis"
                )
                for entry in reversed(entries):
                    payload = entry.get("payload") or {}
                    if payload.get("turn") == "investigate" and isinstance(payload.get("result"), dict):
                        facts["result"] = payload["result"]
                        break
        return facts

    def draft(self, cid: str, fix: dict, approver: str, *, draft_key: str = "",
              workflow_id: str | None = None, investigation_id: str | None = None) -> None:
        """Run the runbook turn and post the draft. Runs in the thread of the click, after the
        verify turn. Never logs an `error` event: a failed draft is `runbook_failed`.

        The same `draft_key` always names the same draft, so a run after a crash finds the
        draft that the first run wrote."""
        draft_id = "rb-" + (uuid.uuid5(uuid.NAMESPACE_OID, draft_key) if draft_key else uuid.uuid4()).hex[:12]
        try:
            self.flow.tasks.start_runbook(cid, draft_id, workflow_id)
            d = self.store.get(draft_id) or self._write_draft(cid, fix, approver, draft_id, investigation_id)
            if d and d["state"] == "open":
                self._post_draft(d)
                self.flow.tasks.move_runbook(draft_id, "standby")
        except Exception as e:
            self.flow.tasks.move_runbook(draft_id, "failed", error=str(e))
            self.flow.events.add(cid, "runbook_failed", {"error": f"the runbook step crashed: {redact(e)}"[:500]})

    def _write_draft(
        self, cid: str, fix: dict, approver: str, draft_id: str, investigation_id: str | None = None,
    ) -> dict | None:
        """Run the turn and save its draft. None (after a message) when there is no draft."""
        flow = self.flow
        name = flow.channel_name(cid) or cid
        facts = self.incident_facts(cid)
        cited = kb.clean_id(facts["seen"].get("runbook_id"))
        # The runbook the investigation cited counts only when its file is in the KB.
        # Else the draft is a new runbook (with a fresh id, below).
        rid = cited if kb.runbook_exists(cited, store=flow.store, org_id=flow.org_id) else None
        exists = rid is not None
        state = {"ts": None, "last": 0.0, "base": kb.NEW}

        def make_input() -> dict | None:
            session_id = flow.sessions.get(cid)
            if not session_id:
                return None
            # The draft's base: the runbook file as it is when the turn starts (the agent reads it then).
            state["base"] = (kb.runbook_sha(rid, store=flow.store, org_id=flow.org_id) if rid else kb.NEW)
            return {
                "incident_id": cid, "session_id": session_id, "channel_name": name,
                "runbook_file": kb.runbook_rel(rid) if exists else "",
                "fix": {"action": fix.get("action"), "target": fix.get("target"), "approved_by": approver},
                "recovered_at": now_iso(),
                "instruction_layers": flow.instruction_layers(cid, investigation_id or flow.investigations.get((cid, ""))),
            }

        def on_line(obj: dict, container: str) -> None:
            text = progress_from_line(obj)
            if text and state["ts"] and time.time() - state["last"] >= STATUS_MIN_GAP:
                state["last"] = time.time()
                flow.update_quiet(cid, state["ts"], status_message(f"Writing the runbook draft. {text}"))

        # The status line comes first: inside a task the turn runs before submit_agent returns.
        flow.events.add(cid, "runbook_turn_queued", {"runbook_id": rid, "runbook_exists": exists, "cited": cited})
        try:
            state["ts"] = flow.post(cid, status_message("Writing a runbook draft from this incident..."))
        except Exception as e:
            print(f"runbook status post failed: {redact(e)}", flush=True)
        recovery_input = {
            "turn": "runbook",
            "input": {
                "incident_id": cid, "channel_name": name, "runbook_file": kb.runbook_rel(rid) if exists else "",
                "fix": {"action": fix.get("action"), "target": fix.get("target"), "approved_by": approver},
            },
        }
        res = flow.submit_agent(
            cid, "runbook", make_input, on_line, timeout=RUNBOOK_TIMEOUT,
            **({"input_spec": recovery_input} if flow.workflow.use_dbos else {}),
        ).result()

        problem = None
        out = res.get("result") or {}
        text, cut = fit_draft(out.get("draft")) if res.get("ok") else ("", False)
        if res.get("skipped"):
            problem = "there is no agent session in this channel"
        elif not res.get("ok"):
            problem = f"the agent turn failed: {str(res.get('error') or 'unknown error')[:300]}"
        elif not text.strip():
            problem = "the agent gave an empty draft"
        if problem:
            flow.tasks.move_runbook(draft_id, "failed", error=problem)
            flow.events.add(cid, "runbook_failed", {"error": redact(problem)[:1000]})
            msg = status_message(f"No runbook draft: {escape(redact(problem))}. Nothing was saved.")
            if state["ts"]:
                flow.update_quiet(cid, state["ts"], msg)
            else:
                try:
                    flow.post(cid, msg)
                except Exception as e:
                    print(f"runbook failure post failed: {redact(e)}", flush=True)
            return None

        if rid:  # an update of the runbook the agent read in this turn
            final_id, kind, base = rid, "update", state["base"]
        else:  # a new runbook: an id with no file yet, so no existing runbook is overwritten
            final_id = kb.free_runbook_id(kb.clean_id(out.get("runbook_id")) or kb.clean_id(f"runbook-{name}"),
                                          store=flow.store, org_id=flow.org_id)
            kind, base = "new", kb.NEW
        result, rec, approved = facts["result"], facts["recovery"], facts["approved"]
        rc = result.get("root_cause") or {}
        diff_text = None
        if kind == "update":
            rel = kb.runbook_rel(final_id)
            old_body = knowledge.get_published_document_body(flow.store, flow.org_id, rel)
            if old_body is None:
                full = os.path.join(kb.root(), rel)
                if os.path.isfile(full):
                    with open(full, encoding="utf-8", errors="replace") as f:
                        old_body = f.read()
            diff_text = knowledge_proposals.compute_unified_diff(old_body, text, path=rel)
        inv_id = flow.investigations.get((cid, "")) if hasattr(flow, "investigations") else None
        d = {
            "id": draft_id,
            "channel": cid, "channel_name": name, "message_ts": state["ts"], "state": "open",
            "investigation_id": inv_id,
            "runbook_id": final_id, "kind": kind, "base_sha": base, "diff": diff_text,
            "what_changed": redact(str(out.get("what_changed") or "")).strip()[:600],
            "text": text, "cut": cut, "created_at": now_iso(), "session_id": res.get("session_id"),
            "cited_runbook_id": cited, "agent_runbook_id": out.get("runbook_id"), "agent_kind": out.get("kind"),
            "incident": {
                "summary": rc.get("summary"), "component": rc.get("component"), "trigger": rc.get("trigger_component"),
                "fix_action": fix.get("action"), "fix_target": fix.get("target"), "fix_approved_by": approver,
                "fix_approved_name": approved.get("user_name"), "recovery": rec.get("summary"),
            },
        }
        self.store.put(d)
        return d

    def _post_draft(self, d: dict) -> None:
        flow, cid = self.flow, d["channel"]
        msg = draft_message(d)
        if d["message_ts"]:
            flow.update(cid, d["message_ts"], msg)
        else:
            ts = flow.post(cid, msg)
            d = self.store.update(d["id"], message_ts=ts) or d
        flow.events.add(cid, "runbook_drafted", {
            "draft_id": d["id"], "runbook_id": d["runbook_id"], "kind": d["kind"], "message_ts": d["message_ts"],
            "base_sha": d["base_sha"], "cited_runbook_id": d["cited_runbook_id"],
            "chars": len(d["text"]), "cut": d["cut"], "agent_runbook_id": d["agent_runbook_id"],
            "agent_kind": d["agent_kind"], "what_changed": d["what_changed"], "session_id": d["session_id"],
        })

    # ---------- clicks ----------

    def human(self, user_id: str, *, team_id: str = "") -> tuple[dict | None, str, bool]:
        """Verify the clicker via users.info and (when configured) the control API.

        Returns (slack_user, reason, send_ephemeral).
        """
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            return None, why, False
        if actor is not None:
            if actor.is_bot:
                return None, "the user is a bot", False
            if not actor.has_role() or not actor.can_approve:
                return None, self.flow._refusal_message(actor, action="approve runbooks"), True
        return user, "", False

    def ignored(self, cid: str, what: str, draft_id: str, user_id: str, why: str, source: str) -> None:
        print(f"runbook {what} on {draft_id} ignored: {why}", flush=True)
        self.flow.events.add(cid, "runbook_click_ignored", {
            "what": what, "draft_id": draft_id, "reason": why, "source": source})

    def on_click(self, body: dict, what: str) -> None:
        """runbook_approve / runbook_edit / runbook_discard. Runs in a thread after ack()."""
        action = (body.get("actions") or [{}])[0]
        draft_id = str(action.get("value") or "")
        user_id = (body.get("user") or {}).get("id", "")
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        source = body.get("_cinipal_click_source", "slack")
        d = self.store.get(draft_id)
        cid = (d or {}).get("channel") or (body.get("channel") or {}).get("id") or ""
        if not d:
            return self.ignored(cid, what, draft_id, user_id, "unknown draft id", source)
        if d.get("state") != "open":
            return self.ignored(cid, what, draft_id, user_id, f"the draft is {d.get('state')}", source)
        user, why, send_ephemeral = self.human(user_id, team_id=team_id)
        if not user:
            if send_ephemeral and cid and user_id:
                self.flow.ephemeral(cid, user_id, why)
            return self.ignored(cid, what, draft_id, user_id, why, source)
        if what == "edit":
            return self.open_edit(d, body, user_id, source)
        claimed = self.store.claim(draft_id, "saving" if what == "approve" else "discarded")
        if not claimed:
            return self.ignored(cid, what, draft_id, user_id, "the draft was decided already", source)
        if what == "approve":
            self.save(claimed, user, user_id, claimed["text"], False, source)
        else:
            self.discard(claimed, user_id, source)

    def open_edit(self, d: dict, body: dict, user_id: str, source: str) -> None:
        view = edit_view(d)
        ok, error = True, ""
        try:
            self.flow.client.views_open(trigger_id=body.get("trigger_id") or "", view=view)
        except SlackApiError as e:
            ok, error = False, str((e.response or {}).get("error") or e)
        except Exception as e:
            ok, error = False, redact(e)[:300]
        # The view goes into the event log too (an injected click has no real trigger_id).
        self.flow.events.add(d["channel"], "runbook_edit_opened", {
            "draft_id": d["id"], "user_id": user_id, "source": source, "ok": ok, "error": error, "view": view})

    def on_submit(self, ack, body: dict, view: dict) -> None:
        """view_submission of the Edit modal. Runs in Bolt's listener: ack() at once."""
        view = view or {}
        draft_id = str(view.get("private_metadata") or "")
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_cinipal_view_source", "slack")
        values = (view.get("state") or {}).get("values") or {}
        text = str(((values.get(EDIT_BLOCK) or {}).get(EDIT_ACTION) or {}).get("value") or "")
        d = self.store.get(draft_id)
        if not d or d.get("state") != "open":
            ack(response_action="errors", errors={EDIT_BLOCK: "This draft is closed or unknown. Nothing was saved."})
            why = "unknown draft id" if not d else f"the draft is {d.get('state')}"
            return self.ignored((d or {}).get("channel", ""), "submit", draft_id, user_id, why, source)
        if not text.strip():
            ack(response_action="errors", errors={EDIT_BLOCK: "The text is empty. Nothing was saved."})
            return self.ignored(d["channel"], "submit", draft_id, user_id, "empty text", source)
        ack()
        self.flow.start(self._submitted, draft_id, user_id, text, source)

    def _submitted(self, draft_id: str, user_id: str, text: str, source: str) -> None:
        d = self.store.get(draft_id) or {}
        cid = d.get("channel", "")
        user, why, send_ephemeral = self.human(user_id)
        if not user:
            if send_ephemeral and cid and user_id:
                self.flow.ephemeral(cid, user_id, why)
            self.ignored(cid, "submit", draft_id, user_id, why, source)
            return self.submit_failed(d, user_id, why)
        claimed = self.store.claim(draft_id, "saving")
        if not claimed:
            self.ignored(cid, "submit", draft_id, user_id, "the draft was decided already", source)
            return self.submit_failed(d, user_id, "someone decided this draft first")
        self.save(claimed, user, user_id, text, True, source)

    # ---------- the decisions ----------

    def save(self, d: dict, user: dict, user_id: str, text: str, edited: bool, source: str) -> None:
        flow, cid = self.flow, d["channel"]
        flow.tasks.move_runbook(d["id"], "running")
        now = datetime.now(timezone.utc)
        at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        name = clean_name((user.get("profile") or {}).get("real_name") or user.get("real_name") or user.get("name")) or user_id
        incident = d.get("channel_name") or cid
        header = (f"<!-- approved_by: {name} ({user_id}) | approved_at: {at} | incident: {incident} "
                  f"| edited: {'yes' if edited else 'no'} -->")
        body = text.replace("\r\n", "\n")
        saved_holder: dict = {}
        prop = self.store._sync_proposal(d)
        if prop and prop["state"] == "proposed":
            new_diff = d.get("diff")
            if edited and d.get("kind") == "update":
                old_body = knowledge.get_published_document_body(flow.store, flow.org_id, kb.runbook_rel(d["runbook_id"]))
                new_diff = knowledge_proposals.compute_unified_diff(old_body, body, path=kb.runbook_rel(d["runbook_id"]))
            prop = knowledge_proposals.approve_proposal(
                flow.store, flow.org_id, prop["id"], decided_by=user_id, body=body, diff=new_diff
            )

        def _write_runbook(_publishing: dict) -> dict:
            try:
                saved_holder["saved"] = kb.save_runbook(
                    d["runbook_id"], header, body, now, base=d.get("base_sha"),
                    store=flow.store, org_id=flow.org_id, created_by=user_id,
                )
            except kb.RunbookChanged as exc:
                raise ProposalStaleError(str(exc)) from exc
            doc = knowledge.get_published_document(flow.store, flow.org_id, kb.runbook_rel(d["runbook_id"]))
            return {"document_id": doc["id"] if doc else None}

        try:
            if prop and prop["state"] == "approved":
                published = knowledge_proposals.publish_proposal(
                    flow.store, flow.org_id, prop["id"], write_fn=_write_runbook
                )
            else:
                _write_runbook({})
                published = None
            saved = saved_holder["saved"]
        except (kb.RunbookChanged, ProposalStaleError):
            return self.stale(d, user_id, edited, source)
        except Exception as e:
            self.store.update(d["id"], state="open")
            flow.tasks.move_runbook(d["id"], "standby")
            flow.events.add(cid, "runbook_save_failed", {"draft_id": d["id"], "error": redact(e)[:500]})
            try:
                flow.post(cid, status_message(f"I could not save the runbook: {escape(redact(e)[:300])}. "
                                              "The draft is still open."))
            except Exception as e2:
                print(f"runbook save-failed post failed: {redact(e2)}", flush=True)
            return
        note, note_error = None, ""
        try:
            note = kb.save_note(d["runbook_id"], incident,
                                {"incident": incident, "date": now.strftime("%Y-%m-%d"),
                                 "approved_by": f"{name} ({user_id})", "edited": "yes" if edited else "no"},
                                note_body(d, name, at, edited), now,
                                store=flow.store, org_id=flow.org_id, created_by=user_id)
        except Exception as e:
            note_error = redact(e)[:300]
        self.store.update(d["id"], state="saved", saved_by=user_id, saved_at=at, edited=edited,
                          path=saved["path"], history=saved["history"], note=note,
                          proposal_id=(published or {}).get("id"),
                          published_at=(published or {}).get("published_at"))
        flow.tasks.move_runbook(d["id"], "done", outcome="saved")
        flow.events.add(cid, "runbook_saved", {
            "draft_id": d["id"], "user_id": user_id, "source": source, "edited": edited, "path": saved["path"],
            "history": saved["history"], "note": note, "note_error": note_error, "approved_at": at})
        line = (f"Saved to the knowledge base by <@{user_id}>{' with edits' if edited else ''}: "
                f"`{saved['path']}`.")
        if saved["history"]:
            line += f" The old version is in `{saved['history']}`."
        if d.get("message_ts"):
            flow.update_quiet(cid, d["message_ts"], draft_message(d, decision=line))
        try:
            flow.post(cid, (line, [_section("runbook_saved", f":books: {line}")]))
        except Exception as e:
            print(f"runbook saved post failed: {redact(e)}", flush=True)

    def stale(self, d: dict, user_id: str, edited: bool, source: str) -> None:
        """The runbook file changed after the draft was written: nothing is saved, the draft
        is closed (no buttons), and the channel is told to ask for a new draft."""
        flow, cid = self.flow, d["channel"]
        prop = knowledge_proposals.get_proposal(flow.store, flow.org_id, d["id"])
        if prop and prop["state"] in ("proposed", "approved", "publishing"):
            knowledge_proposals.mark_stale(flow.store, flow.org_id, prop["id"], decided_by=user_id)
        self.store.update(d["id"], state="stale", decided_by=user_id, decided_at=now_iso())
        flow.tasks.move_runbook(d["id"], "done", outcome="stale")
        flow.events.add(cid, "runbook_stale", {
            "draft_id": d["id"], "user_id": user_id, "source": source, "edited": edited,
            "runbook_id": d["runbook_id"], "base_sha": d.get("base_sha"),
            "now_sha": kb.runbook_sha(d["runbook_id"], store=flow.store, org_id=flow.org_id)})
        if d.get("message_ts"):
            flow.update_quiet(cid, d["message_ts"], draft_message(d, decision=STALE_TEXT))
        try:
            flow.post(cid, (STALE_TEXT, [_section("runbook_stale", f":warning: {STALE_TEXT}")]))
        except Exception as e:
            print(f"runbook stale post failed: {redact(e)}", flush=True)

    def save_interrupted(self, d: dict) -> None:
        """A restart hit while the runbook was being saved: a person has to look, nothing is saved again."""
        path = kb.runbook_rel(d["runbook_id"])
        self.flow.fail(d["channel"], f"A restart interrupted the save of `{path}`. Check whether it was saved.",
                       "reconcile_required")

    def submit_failed(self, d: dict, user_id: str, why: str) -> None:
        """A submitted edit that cannot be saved is said in the channel, never dropped."""
        cid = d.get("channel")
        if not cid:
            return
        still_open = (self.store.get(d.get("id", "")) or {}).get("state") == "open"
        text = (f"I could not save the edited runbook from <@{user_id}>: {escape(redact(why))}. Nothing was saved."
                + (" The draft is still open." if still_open else ""))
        try:
            self.flow.post(cid, (text, [_section("runbook_submit_failed", f":warning: {text}")]))
        except Exception as e:
            print(f"runbook submit-failed post failed: {redact(e)}", flush=True)

    def discard(self, d: dict, user_id: str, source: str) -> None:
        flow, cid = self.flow, d["channel"]
        prop = knowledge_proposals.get_proposal(flow.store, flow.org_id, d["id"])
        if prop and prop["state"] == "proposed":
            knowledge_proposals.reject_proposal(flow.store, flow.org_id, prop["id"], decided_by=user_id)
        self.store.update(d["id"], decided_by=user_id, decided_at=now_iso())
        flow.tasks.move_runbook(d["id"], "done", outcome="discarded")
        flow.events.add(cid, "runbook_discarded", {"draft_id": d["id"], "user_id": user_id, "source": source})
        if d.get("message_ts"):
            flow.update_quiet(cid, d["message_ts"],
                              draft_message(d, decision=f"Discarded by <@{user_id}>. Nothing was saved."))
        text = f"Discarded. Nothing was saved. <@{user_id}> discarded the runbook draft."
        try:
            flow.post(cid, (text, [_section("runbook_discarded", f":wastebasket: {text}")]))
        except Exception as e:
            print(f"runbook discard post failed: {redact(e)}", flush=True)
