"""Generic knowledge proposal review, diff rendering, and publish flow (M10-03).

Covers chat-started `doc_edit` / `guidance_edit` proposals (REQ-KNW-038),
investigation-detected `memory` proposals (REQ-KNW-088), and unified diff review
in Slack with truncation and full-text view on request (REQ-KNW-040).
"""

import json
import os
import re
import uuid
from pathlib import PurePosixPath

from slack_sdk.errors import SlackApiError

from . import access, kb
from .actor import org_user_id
from .messages import MAX_SECTION, redact, status_message
from .skills import SkillInvalid, SkillTooLarge, authoring_warnings, parse_document, with_description
from .store import (
    CHAT_PROPOSAL_KINDS,
    InvalidProposalTransitionError,
    ProposalStaleError,
    investigations,
    instructions,
    knowledge,
    knowledge_proposals,
)

MAX_DIFF_SECTION = MAX_SECTION  # 2900 chars; Slack section text limit is 3000 after escaping.
FULL_TEXT_MODAL_CALLBACK = "knowledge_proposal_full_text_modal"
GENERALISE_MODAL_CALLBACK = "knowledge_proposal_generalise_modal"
TRIGGER_INPUT = "broader_trigger"
CORRECTION_WARNING = "This is one correction. Review before it applies to other alerts."
STALE_PROPOSAL_TEXT = (
    "This document changed after the proposal was created. Nothing was saved; request a new proposal."
)

_KIND_LABELS = {
    "runbook_draft": "Runbook draft",
    "doc_edit": "Doc edit proposal",
    "guidance_edit": "Guidance edit proposal",
    "memory": "Memory proposal",
    "postmortem": "Postmortem draft",
}


def escape(text: str) -> str:
    """Slack wants &, < and > escaped in mrkdwn text."""
    return str(text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _slug(text: str, fallback: str = "memory") -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:40].strip("-")
    return s or fallback


def format_diff_for_slack(diff: str, max_chars: int = MAX_DIFF_SECTION) -> tuple[str, bool]:
    """Format a unified diff as a Slack mrkdwn code block within `max_chars` (after escaping).

    Returns `(mrkdwn_text, truncated)`.
    """
    clean = redact(str(diff or "")).replace("\r\n", "\n").strip("\n")
    if not clean:
        return "_(no textual changes)_", False

    prefix = "```diff\n"
    suffix = "\n```"
    note = "\n_Diff truncated to fit Slack. Click \"Show full text\" for the full proposal._"

    full = prefix + escape(clean) + suffix
    if len(full) <= max_chars:
        return full, False

    budget = max(0, max_chars - len(prefix) - len(suffix) - len(note))
    lines = clean.split("\n")
    kept: list[str] = []
    used = 0
    for line in lines:
        esc_line = escape(line)
        extra = len(esc_line) + (1 if kept else 0)
        if used + extra > budget:
            if not kept and budget > 3:
                kept.append(esc_line[: budget - 3] + "...")
            break
        kept.append(esc_line)
        used += extra
    return prefix + "\n".join(kept) + suffix + note, True


def format_body_for_slack(body: str, max_chars: int = MAX_DIFF_SECTION) -> tuple[str, bool]:
    """Format a plain proposal body (e.g. a memory) within `max_chars` (after escaping)."""
    clean = redact(str(body or "")).replace("\r\n", "\n").strip("\n")
    esc = escape(clean)
    if len(esc) <= max_chars:
        return esc, False
    note = "\n_Truncated to fit Slack. Download the Markdown file for the full proposal._"
    budget = max(0, max_chars - len(note))
    lines = clean.split("\n")
    kept: list[str] = []
    used = 0
    for line in lines:
        esc_line = escape(line)
        extra = len(esc_line) + (1 if kept else 0)
        if used + extra > budget:
            if not kept and budget > 3:
                kept.append(esc_line[: budget - 3] + "...")
            break
        kept.append(esc_line)
        used += extra
    return "\n".join(kept) + note, True


def proposal_message(proposal: dict, decision: str | None = None) -> tuple[str, list]:
    """Build a Slack review message for a knowledge proposal (diff or memory)."""
    kind = proposal.get("kind") or "doc_edit"
    is_memory = kind == "memory"
    label = _KIND_LABELS.get(kind, "Knowledge proposal")
    path = proposal.get("target_path") or ""
    title = redact(str(proposal.get("title") or "")).strip()
    metadata = proposal.get("metadata") or {}

    intro_lines = [f":memo: *{label}*: `{path}`"]
    if title:
        intro_lines.append(escape(title))
    if metadata.get("correction"):
        intro_lines.append(CORRECTION_WARNING)
    intro_lines.extend(escape(warning) for warning in metadata.get("warnings", ()))
    if decision is None and proposal.get("state", "proposed") == "proposed":
        intro_lines.append(
            "Approve publishes this change to the knowledge base. Reject drops it. "
            "Nothing takes effect without a person's approval."
        )

    blocks: list[dict] = [
        {
            "type": "section",
            "block_id": "knowledge_proposal_intro",
            "text": {"type": "mrkdwn", "text": "\n".join(intro_lines)[:MAX_DIFF_SECTION]},
        }
    ]

    diff_text = proposal.get("diff")
    if diff_text and not is_memory:
        rendered, _ = format_diff_for_slack(diff_text, max_chars=MAX_DIFF_SECTION)
        blocks.append(
            {
                "type": "section",
                "block_id": "knowledge_proposal_diff",
                "text": {"type": "mrkdwn", "text": rendered, "verbatim": True},
            }
        )
    else:
        rendered, _ = format_body_for_slack(proposal.get("body") or "", max_chars=MAX_DIFF_SECTION)
        blocks.append(
            {
                "type": "section",
                "block_id": "knowledge_proposal_body",
                "text": {"type": "mrkdwn", "text": rendered, "verbatim": True},
            }
        )

    if decision is None and proposal.get("state", "proposed") == "proposed":
        pid = proposal["id"]
        blocks.append(
            {
                "type": "actions",
                "block_id": "knowledge_proposal_actions",
                "elements": [
                    {
                        "type": "button",
                        "action_id": "memory_approve" if is_memory else "knowledge_proposal_approve",
                        "style": "primary",
                        "text": {"type": "plain_text", "text": "Approve"},
                        "value": pid,
                    },
                    {
                        "type": "button",
                        "action_id": "memory_download" if is_memory else "knowledge_proposal_full_text",
                        "text": {"type": "plain_text", "text": "Download" if is_memory else "Show full text"},
                        "value": pid,
                    },
                    {
                        "type": "button",
                        "action_id": "memory_reject" if is_memory else "knowledge_proposal_reject",
                        "style": "danger",
                        "text": {"type": "plain_text", "text": "Reject"},
                        "value": pid,
                    },
                ],
            }
        )
    if decision:
        blocks.append(
            {
                "type": "section",
                "block_id": "knowledge_proposal_decision",
                "text": {"type": "mrkdwn", "text": decision[:MAX_DIFF_SECTION]},
            }
        )
    if _can_generalise(proposal):
        blocks.append({
            "type": "actions",
            "elements": [{
                "type": "button", "action_id": "knowledge_proposal_generalise",
                "text": {"type": "plain_text", "text": "Generalise"}, "value": proposal["id"],
            }],
        })

    status = decision or ("Approve or Reject." if proposal.get("state", "proposed") == "proposed"
                          else f"Proposal is {proposal['state']}.")
    fallback = f"{label} for {path}: {status}"
    if metadata.get("correction"):
        fallback = f"{fallback} {CORRECTION_WARNING}"
    return fallback, blocks


def _can_generalise(proposal: dict) -> bool:
    return (
        proposal.get("state") == "published" and bool(proposal.get("decided_by"))
        and bool((proposal.get("metadata") or {}).get("correction"))
    )


def _generalise_view(proposal: dict) -> dict:
    return {
        "type": "modal", "callback_id": GENERALISE_MODAL_CALLBACK, "private_metadata": proposal["id"],
        "title": {"type": "plain_text", "text": "Generalise correction"},
        "submit": {"type": "plain_text", "text": "Propose"},
        "blocks": [{
            "type": "input", "block_id": TRIGGER_INPUT,
            "label": {"type": "plain_text", "text": "Broader trigger"},
            "hint": {"type": "plain_text", "text": 'Start with "When ..." and name the alerts this should cover.'},
            "element": {"type": "plain_text_input", "action_id": TRIGGER_INPUT, "max_length": 1024},
        }],
    }


def memory_download(proposal: dict) -> tuple[str, str]:
    if proposal["kind"] != "memory":
        raise ValueError("not a memory proposal")
    return PurePosixPath(proposal["target_path"]).name, proposal["body"]


def full_text_view(proposal: dict) -> dict:
    """Slack modal displaying the full proposed text in chunked mrkdwn sections."""
    body = redact(str(proposal.get("body") or "")).replace("\r\n", "\n")
    chunks: list[str] = []
    current: list[str] = []
    used = 0
    for line in body.split("\n"):
        esc_line = escape(line)
        if len(esc_line) > MAX_DIFF_SECTION:
            if current:
                chunks.append("\n".join(current))
                current, used = [], 0
            for idx in range(0, len(esc_line), MAX_DIFF_SECTION):
                chunks.append(esc_line[idx : idx + MAX_DIFF_SECTION])
            continue
        extra = len(esc_line) + (1 if current else 0)
        if used + extra > MAX_DIFF_SECTION and current:
            chunks.append("\n".join(current))
            current = [esc_line]
            used = len(esc_line)
        else:
            current.append(esc_line)
            used += extra
    if current or not chunks:
        chunks.append("\n".join(current) or "(empty)")

    blocks: list[dict] = [
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Target: `{proposal.get('target_path') or ''}` | State: `{proposal.get('state') or ''}`",
                }
            ],
        }
    ]
    if (proposal.get("metadata") or {}).get("correction"):
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": CORRECTION_WARNING}})
    for i, chunk in enumerate(chunks[:20]):
        blocks.append(
            {
                "type": "section",
                "block_id": f"knowledge_proposal_full_{i}",
                "text": {"type": "mrkdwn", "text": chunk, "verbatim": True},
            }
        )

    return {
        "type": "modal",
        "callback_id": FULL_TEXT_MODAL_CALLBACK,
        "private_metadata": proposal["id"],
        "title": {"type": "plain_text", "text": "Proposed full text"},
        "close": {"type": "plain_text", "text": "Close"},
        "blocks": blocks,
    }


class KnowledgeProposals:
    """Orchestrates chat-started doc/guidance proposals, memory proposals, and review clicks."""

    def __init__(self, flow):
        self.flow = flow
        self.store = flow.store
        self.org_id = flow.org_id

    def propose_from_chat(
        self,
        cid: str,
        thread_ts: str,
        investigation_id: str | None,
        proposal_payload: dict,
        *,
        asked_by: str = "",
        correction_allowed: bool = False,
        generalises: str | None = None,
        expected_sha: str | None = None,
        personal_owner_id: str | None = None,
    ) -> dict | None:
        """Create a `proposed` row from an `ask` turn output without writing any file."""
        if not isinstance(proposal_payload, dict):
            return None
        kind = str(proposal_payload.get("kind") or "").strip()
        correction = proposal_payload.get("correction") is True
        if personal_owner_id is not None:
            if not org_user_id(personal_owner_id):
                raise ValueError("Link your Slack account to Cinipal before changing personal instructions.")
            kind = "guidance_edit"
        if kind not in CHAT_PROPOSAL_KINDS or (correction and not correction_allowed):
            return None
        raw_path = str(proposal_payload.get("path") or "").strip()
        body = redact(str(proposal_payload.get("body") or "")).replace("\r\n", "\n")
        title = redact(str(proposal_payload.get("title") or "")).strip()[:200]
        if personal_owner_id is not None:
            if not body.strip():
                raise ValueError("Say what Cinipal should do from now on.")
            raw_path = f"personal/{personal_owner_id}.md"
            title = "Replace your personal instructions"
        if not raw_path or not body.strip():
            return None
        try:
            rel_path = knowledge.clean_path(raw_path)
        except ValueError:
            return None
        doc_kind = knowledge.infer_kind(rel_path)
        if doc_kind == "memory" or (correction and (kind != "doc_edit" or doc_kind != "skill")):
            return None
        metadata = {"asked_by": asked_by, "thread_ts": thread_ts}
        if correction:
            metadata.update(correction=True, warning=CORRECTION_WARNING)
        if generalises:
            metadata["generalises"] = generalises
        if doc_kind == "skill":
            if kind != "doc_edit":
                return None
            try:
                skill = parse_document(rel_path, body)
            except (SkillInvalid, SkillTooLarge):
                return None
            metadata["warnings"] = authoring_warnings(skill.body)

        layer = "personal" if personal_owner_id else "org_guidance" if rel_path == "CINIPAL.md" else None
        if layer:
            if kind != "guidance_edit":
                return None
            instructions.validate(layer, body)
            old_body = instructions.get(self.store, self.org_id, layer, personal_owner_id)
            base_sha = knowledge.sha256_text(old_body) if old_body is not None else None
            metadata.update(instruction_layer=layer, owner_id=personal_owner_id)
        else:
            existing = knowledge.get_published_document(self.store, self.org_id, rel_path)
            base_sha = existing["sha256"] if existing else None
            if generalises and (base_sha is None or base_sha != expected_sha):
                return None
            old_body = knowledge.get_published_document_body(self.store, self.org_id, rel_path) if existing else None
            metadata["expect_new"] = existing is None
        diff = knowledge_proposals.compute_unified_diff(None if personal_owner_id else old_body, body, path=rel_path)

        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind=kind,
            source="chat",
            target_path=rel_path,
            title=title or f"Update {rel_path}",
            body=body,
            diff=diff,
            base_sha256=base_sha,
            investigation_id=investigation_id,
            slack_channel_id=cid,
            metadata=metadata,
        )
        msg = proposal_message(prop)
        ts = None
        try:
            ts = self.flow.reply(cid, thread_ts, msg) if thread_ts else self.flow.post(cid, msg)
        except Exception as e:
            print(f"knowledge proposal post failed: {redact(e)}", flush=True)
        if ts:
            prop = knowledge_proposals.update_proposal_metadata(
                self.store, self.org_id, prop["id"], slack_ts=ts
            ) or prop
        self.flow.events.add(
            cid,
            "knowledge_proposal_created",
            {
                "proposal_id": prop["id"],
                "kind": prop["kind"],
                "source": prop["source"],
                "target_path": prop["target_path"],
                "base_sha256": prop["base_sha256"],
                "has_diff": bool(prop.get("diff")),
                "message_ts": ts,
            },
            investigation_id=investigation_id,
        )
        return prop

    def propose_memories_from_investigation(
        self,
        cid: str,
        investigation_id: str | None,
        candidates: list[dict],
        *,
        root_cause_ts: str | None = None,
        alert_rule: str | None = None,
    ) -> list[dict]:
        """Create `memory` proposals in `proposed` state from investigate `memory_candidates`."""
        created: list[dict] = []
        if not isinstance(candidates, list):
            return created
        if not investigation_id:
            return created
        inv = investigations.get_investigation(self.store, self.org_id, investigation_id)
        if not inv:
            return created
        channel = (inv or {}).get("slack_channel_id") or cid
        if (inv or {}).get("origin") == "web" or (inv or {}).get("trigger_source") == "web":
            channel = None
        thread_ts = ((inv or {}).get("thread_ts") or root_cause_ts) if channel else None
        public_url = os.environ.get("CINIPAL_PUBLIC_URL", "").strip().rstrip("/")
        session_url = f"{public_url}/investigations/{investigation_id}" if investigation_id and public_url else None
        if not session_url and channel and thread_ts:
            session_url = f"https://app.slack.com/archives/{channel}/p{thread_ts.replace('.', '')}"
        if not session_url:
            session_url = f"/investigations/{investigation_id}"
        for cand in candidates[:5]:
            if not isinstance(cand, dict):
                continue
            title = redact(str(cand.get("title") or "")).strip()[:200]
            body = redact(str(cand.get("body") or "")).replace("\r\n", "\n").strip()
            if not title or not body:
                continue
            rel_path = f"memories/{_slug(title)}-{uuid.uuid4().hex[:8]}.md"
            markdown = (
                "---\n"
                f"source_investigation_id: {json.dumps(investigation_id)}\n"
                f"session_url: {json.dumps(session_url)}\n"
                f"---\n\n# {title}\n\n{body}\n"
            )
            ev_refs = [str(ref) for ref in (cand.get("evidence_refs") or []) if str(ref).strip()]
            prop = knowledge_proposals.create_proposal(
                self.store,
                self.org_id,
                kind="memory",
                source="investigation",
                target_path=rel_path,
                title=title,
                body=markdown,
                base_sha256=None,
                investigation_id=investigation_id,
                slack_channel_id=channel,
                metadata={
                    "evidence_refs": ev_refs,
                    "expect_new": True,
                    "thread_ts": thread_ts,
                    "session_url": session_url,
                    "alert_rule": alert_rule,
                },
            )
            ts = None
            if channel:
                msg = proposal_message(prop)
                try:
                    ts = self.flow.reply(channel, thread_ts, msg) if thread_ts else self.flow.post(channel, msg)
                except Exception as e:
                    print(f"memory proposal post failed: {redact(e)}", flush=True)
            if ts:
                prop = knowledge_proposals.update_proposal_metadata(
                    self.store, self.org_id, prop["id"], slack_ts=ts
                ) or prop
            self.flow.events.add(
                cid or investigation_id,
                "knowledge_proposal_created",
                {
                    "proposal_id": prop["id"],
                    "kind": "memory",
                    "source": "investigation",
                    "target_path": prop["target_path"],
                    "title": title,
                    "body": prop["body"],
                    "state": prop["state"],
                    "message_ts": ts,
                },
                investigation_id=investigation_id,
            )
            created.append(prop)
        return created

    def _may_decide(
        self, body: dict, user_id: str, *, owner_id: str | None = None, require_admin: bool = False,
    ) -> tuple[bool, str, bool]:
        """Only an Org member or higher (and never a bot) may approve or reject a proposal."""
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            return False, why, False
        if actor is not None:
            if actor.is_bot:
                return False, "the user is a bot", False
            if not actor.has_role() or not actor.can_approve:
                return False, self.flow._refusal_message(actor, action="approve knowledge proposals"), True
        if owner_id and (actor is None or actor.user_id != owner_id):
            return False, "Only the linked account owner can decide this instruction change.", True
        if require_admin and not (actor or access.approval_actor(user_id)).has_role({"admin"}):
            return False, "Only an organization admin can approve changes to CINIPAL.md.", True
        return True, "", False

    def on_click(self, body: dict, what: str) -> None:
        action = (body.get("actions") or [{}])[0]
        proposal_id = str(action.get("value") or "")
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_cinipal_click_source", "slack")
        prop = knowledge_proposals.get_proposal(self.store, self.org_id, proposal_id)
        cid = (prop or {}).get("slack_channel_id") or (body.get("channel") or {}).get("id") or ""
        if prop is None:
            self.flow.events.add(
                cid,
                "knowledge_proposal_click_ignored",
                {"what": what, "proposal_id": proposal_id, "reason": "unknown proposal id", "source": source},
            )
            return

        channel = (body.get("channel") or {}).get("id")
        layer = prop["metadata"].get("instruction_layer")
        if (prop["kind"] == "memory" or layer) and (channel != prop["slack_channel_id"] or not channel):
            return
        if layer == "personal" and user_id != prop["metadata"].get("asked_by"):
            self.flow.ephemeral(cid, user_id, "Only the requester can decide this personal instruction change.")
            return

        if what == "generalise":
            allowed, _, _ = self._may_decide(body, user_id)
            if channel == prop["slack_channel_id"] and _can_generalise(prop) and allowed:
                try:
                    self.flow.client.views_open(trigger_id=body.get("trigger_id") or "", view=_generalise_view(prop))
                except SlackApiError:
                    self.flow.ephemeral(cid, user_id, "I could not open the generalisation form. Please try again.")
            return

        if what == "download":
            if prop["kind"] != "memory":
                return
            filename, content = memory_download(prop)
            thread_ts = prop["metadata"].get("thread_ts") or prop["slack_ts"]
            try:
                self.flow.client.files_upload_v2(
                    channel=channel, thread_ts=thread_ts, filename=filename, content=content,
                )
            except Exception as e:
                print(f"memory download failed: {redact(e)}", flush=True)
                self.flow.ephemeral(channel, user_id, "I could not attach the memory file. Please try again.")
            return

        if what == "full_text":
            view = full_text_view(prop)
            ok, err = True, ""
            try:
                self.flow.client.views_open(trigger_id=body.get("trigger_id") or "", view=view)
            except SlackApiError as e:
                ok, err = False, str((e.response or {}).get("error") or e)
            except Exception as e:
                ok, err = False, redact(e)[:300]
            self.flow.events.add(
                cid,
                "knowledge_proposal_full_text_opened",
                {"proposal_id": prop["id"], "user_id": user_id, "source": source, "ok": ok, "error": err},
                investigation_id=prop.get("investigation_id"),
            )
            return

        if prop["state"] != "proposed" and not (
            prop["kind"] == "memory" and prop["state"] == "approved" and what == "approve"
        ):
            self.flow.events.add(
                cid,
                "knowledge_proposal_click_ignored",
                {
                    "what": what,
                    "proposal_id": prop["id"],
                    "reason": f"proposal is {prop['state']}",
                    "source": source,
                },
                investigation_id=prop.get("investigation_id"),
            )
            return

        allowed, why, send_ephemeral = self._may_decide(
            body, user_id,
            owner_id=prop["metadata"].get("owner_id") if layer == "personal" else None,
            require_admin=layer == "org_guidance" and what == "approve",
        )
        if not allowed:
            if send_ephemeral and cid and user_id:
                self.flow.ephemeral(cid, user_id, why)
            self.flow.events.add(
                cid,
                "knowledge_proposal_click_ignored",
                {"what": what, "proposal_id": prop["id"], "reason": why, "source": source},
                investigation_id=prop.get("investigation_id"),
            )
            return

        ts = (body.get("container") or {}).get("message_ts") or prop.get("slack_ts")
        if prop["kind"] == "memory":
            try:
                self._decide_memory(prop, what, user_id, source, ts=prop["slack_ts"] or ts)
            except InvalidProposalTransitionError:
                return
            except Exception as e:
                print(f"memory decision failed: {redact(e)}", flush=True)
                self.flow.ephemeral(cid, user_id, "I could not save the memory decision. Please try again.")
            return
        if what == "reject":
            rejected = knowledge_proposals.reject_proposal(
                self.store, self.org_id, prop["id"], decided_by=user_id
            )
            line = f"Rejected by <@{user_id}>. Nothing was published."
            if ts and cid:
                self.flow.update_quiet(cid, ts, proposal_message(rejected, decision=line))
            self.flow.events.add(
                cid,
                "knowledge_proposal_rejected",
                {"proposal_id": rejected["id"], "user_id": user_id, "source": source},
                investigation_id=rejected.get("investigation_id"),
            )
            return

        if what == "approve":
            approved = knowledge_proposals.approve_proposal(
                self.store, self.org_id, prop["id"], decided_by=user_id
            )
            try:
                published = knowledge_proposals.publish_proposal(
                    self.store,
                    self.org_id,
                    approved["id"],
                    kb_dir=kb.root(),
                )
            except ProposalStaleError:
                stale = knowledge_proposals.get_proposal(self.store, self.org_id, approved["id"]) or approved
                if ts and cid:
                    self.flow.update_quiet(cid, ts, proposal_message(stale, decision=STALE_PROPOSAL_TEXT))
                self.flow.events.add(
                    cid,
                    "knowledge_proposal_stale",
                    {
                        "proposal_id": approved["id"],
                        "user_id": user_id,
                        "source": source,
                        "target_path": approved["target_path"],
                        "base_sha256": approved.get("base_sha256"),
                    },
                    investigation_id=approved.get("investigation_id"),
                )
                return
            if layer:
                label = "Personal instructions" if layer == "personal" else "CINIPAL.md"
                line = f"{label} saved. The updated instructions will apply to your next session."
            else:
                line = f"Published to `{published['target_path']}` (approved by <@{user_id}>)."
            if ts and cid:
                self.flow.update_quiet(cid, ts, proposal_message(published, decision=line))
            self.flow.events.add(
                cid,
                "knowledge_proposal_published",
                {
                    "proposal_id": published["id"],
                    "kind": published["kind"],
                    "target_path": published["target_path"],
                    "document_id": published.get("document_id"),
                    "user_id": user_id,
                    "source": source,
                    "published_at": published.get("published_at"),
                },
                investigation_id=published.get("investigation_id"),
            )
            if layer and cid and prop["metadata"].get("thread_ts"):
                try:
                    self.flow.reply(cid, prop["metadata"]["thread_ts"], status_message(line))
                except Exception as e:
                    print(f"instruction confirmation post failed: {redact(e)}", flush=True)

    def on_generalise(self, ack, body: dict, view: dict) -> None:
        ack()
        user = (body.get("user") or {}).get("id", "")
        inputs = (view.get("state") or {}).get("values") or {}
        description = redact(((inputs.get(TRIGGER_INPUT) or {}).get(TRIGGER_INPUT) or {}).get("value") or "").strip()
        self.flow.start(self._generalise, body, view.get("private_metadata") or "", user, description)

    def _generalise(self, body: dict, proposal_id: str, user: str, description: str) -> None:
        prop = knowledge_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if not prop or not _can_generalise(prop):
            return
        cid = prop["slack_channel_id"]
        allowed, why, send_ephemeral = self._may_decide(body, user)
        if not allowed:
            if send_ephemeral:
                self.flow.ephemeral(cid, user, why)
            return
        path = prop["target_path"]
        try:
            skill = parse_document(path, prop["body"])
            if not description.startswith("When ") or description == skill.description:
                raise SkillInvalid('Enter a different trigger description starting with "When ...".')
            new_body = with_description(skill, description)
        except (SkillInvalid, SkillTooLarge) as exc:
            self.flow.ephemeral(cid, user, str(exc))
            return
        created = self.propose_from_chat(
            cid, prop["metadata"]["thread_ts"], prop["investigation_id"],
            {"kind": "doc_edit", "path": path, "title": "Broaden the correction's trigger", "body": new_body},
            asked_by=user, generalises=prop["id"], expected_sha=knowledge.sha256_text(prop["body"]),
        )
        if created is None:
            self.flow.ephemeral(cid, user, STALE_PROPOSAL_TEXT)

    def _decide_memory(self, prop, what, who, source, *, ts=None, on_publishing=None) -> dict:
        if what == "approve":
            if prop["state"] == "published":
                return prop
            if prop["state"] != "approved":
                prop = knowledge_proposals.approve_proposal(self.store, self.org_id, prop["id"], decided_by=who)
            try:
                prop = knowledge_proposals.publish_proposal(
                    self.store, self.org_id, prop["id"], kb_dir=kb.root(), on_publishing=on_publishing,
                )
            except ProposalStaleError:
                prop = knowledge_proposals.get_proposal(self.store, self.org_id, prop["id"])
        elif what == "reject":
            prop = knowledge_proposals.reject_proposal(self.store, self.org_id, prop["id"], decided_by=who)
        else:
            raise ValueError("unknown memory decision")

        state = prop["state"]
        actor = f"<@{prop['decided_by']}>" if source != "web" else "an organization reviewer"
        line = {
            "published": f"Approved by {actor}. Published to `{prop['target_path']}`.",
            "rejected": f"Rejected by {actor}. Nothing was published.",
            "stale": STALE_PROPOSAL_TEXT,
        }[state]
        session_url = prop["metadata"].get("session_url")
        if state == "published" and session_url and session_url.startswith(("https://", "http://")):
            line += f" <{escape(session_url)}|Source investigation>"
        cid = prop["slack_channel_id"]
        ts = ts or prop["slack_ts"]
        if cid and ts:
            self.flow.update_quiet(cid, ts, proposal_message(prop, decision=line))
        self.flow.events.add(
            cid or prop["investigation_id"],
            f"knowledge_proposal_{state}",
            {
                "proposal_id": prop["id"],
                "kind": "memory",
                "state": state,
                "source": source,
                "user_id": prop["decided_by"],
                "document_id": prop["document_id"],
                "published_at": prop["published_at"],
                "target_path": prop["target_path"],
            },
            investigation_id=prop["investigation_id"],
        )
        return prop

    @staticmethod
    def _require_web_reviewer(actor_id: str, actor_role: str) -> str:
        role = str(actor_role or "").strip().lower()
        who = str(actor_id or "").strip()
        if not who or role not in ("admin", "member"):
            raise PermissionError("an organization member or admin is required to decide proposals")
        return who

    def reject_memory_web(self, proposal_id: str, *, actor_id: str, actor_role: str) -> dict:
        who = self._require_web_reviewer(actor_id, actor_role)
        prop = knowledge_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if not prop or prop["kind"] != "memory":
            raise ValueError("not a memory proposal")
        return self._decide_memory(prop, "reject", who, "web")

    def approve_and_publish_web(
        self,
        proposal_id: str,
        *,
        actor_id: str,
        actor_role: str,
        on_publishing=None,
    ) -> dict:
        """Web-action review entry point: requires Org member or Admin role."""
        who = self._require_web_reviewer(actor_id, actor_role)
        prop = knowledge_proposals.get_proposal(self.store, self.org_id, proposal_id)
        if prop and prop["kind"] == "memory":
            return self._decide_memory(prop, "approve", who, "web", on_publishing=on_publishing)
        approved = knowledge_proposals.approve_proposal(
            self.store, self.org_id, proposal_id, decided_by=who
        )
        return knowledge_proposals.publish_proposal(
            self.store,
            self.org_id,
            approved["id"],
            kb_dir=kb.root(),
            on_publishing=on_publishing,
        )
