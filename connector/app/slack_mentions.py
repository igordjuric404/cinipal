"""Slack @mention routing, thread context, joined-only reads, private-channel rule, and asker identity (M11-06)."""

from __future__ import annotations

import os
import re
import uuid
from typing import Any, Callable

DEFAULT_THREAD_CONTEXT_MESSAGES = 20
PRIVATE_CHANNEL_INVITE_MESSAGE = "Please invite @cinipal to this private channel — Cinipal never auto-joins private channels."
UNLINKED_ASKER_MESSAGE = "Please link your Cinipal account in settings before starting an investigation from Slack."
_CHANNEL_REF_RE = re.compile(r"<#(C[A-Z0-9]+)(?:\|[^>]*)?>")


def _context_limit() -> int:
    raw = os.environ.get("SLACK_THREAD_CONTEXT_MESSAGES", "").strip()
    if not raw:
        return DEFAULT_THREAD_CONTEXT_MESSAGES
    try:
        return max(1, int(raw))
    except ValueError:
        return DEFAULT_THREAD_CONTEXT_MESSAGES


def investigation_url(investigation_id: str, public_url: str | None = None) -> str:
    base = (public_url or os.environ.get("CINIPAL_PUBLIC_URL") or "https://cinipal.local").rstrip("/")
    return f"{base}/investigations/{investigation_id}"


def reply_box_blocks(channel_id: str, thread_ts: str) -> list[dict[str, Any]]:
    """Build Slack Block Kit reply box (plain-text input + Send action) for thread follow-ups (REQ-SLK-033)."""
    return [
        {
            "type": "input",
            "block_id": f"cinipal_reply_input_{thread_ts}",
            "label": {"type": "plain_text", "text": "Follow up in this thread"},
            "element": {
                "type": "plain_text_input",
                "action_id": "cinipal_thread_reply_text",
                "placeholder": {"type": "plain_text", "text": "Ask a follow-up question..."},
            },
        },
        {
            "type": "actions",
            "elements": [
                {
                    "type": "button",
                    "action_id": "cinipal_thread_reply_send",
                    "text": {"type": "plain_text", "text": "Send"},
                    "value": f"{channel_id}:{thread_ts}",
                }
            ],
        },
    ]


def extract_referenced_channels(text: str) -> list[str]:
    return _CHANNEL_REF_RE.findall(text or "")


class SlackMentionRouter:
    """Routes Slack @mentions with joined-only read checks, private-channel refusal, and asker identity."""

    def __init__(self, *, public_url: str | None = None, thread_context_limit: int | None = None) -> None:
        self.public_url = (public_url or os.environ.get("CINIPAL_PUBLIC_URL") or "https://cinipal.local").rstrip("/")
        self.thread_context_limit = thread_context_limit or _context_limit()
        self.channels: dict[tuple[str, str], dict[str, Any]] = {}
        self.linked_accounts: dict[tuple[str, str], str] = {}
        self.mentions: list[dict[str, Any]] = []

    def mark_channel(self, org_id: str, channel_id: str, *, joined: bool, is_private: bool = False) -> None:
        self.channels[(org_id, channel_id)] = {
            "org_id": org_id,
            "channel_id": channel_id,
            "joined": bool(joined),
            "is_private": bool(is_private),
        }

    def is_joined(self, org_id: str, channel_id: str) -> bool:
        row = self.channels.get((org_id, channel_id))
        return bool(row and row["joined"])

    def link_account(self, org_id: str, slack_user_id: str, linked_user_id: str) -> None:
        self.linked_accounts[(org_id, slack_user_id)] = linked_user_id

    def join_channel(
        self,
        org_id: str,
        channel_id: str,
        *,
        is_private: bool,
        slack_client: Any,
        thread_ts: str | None = None,
    ) -> dict[str, Any]:
        """Never call conversations.join on private channels; post manual-invite instruction instead (REQ-SLK-021)."""
        if is_private:
            self.mark_channel(org_id, channel_id, joined=False, is_private=True)
            slack_client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text=PRIVATE_CHANNEL_INVITE_MESSAGE,
            )
            return {"joined": False, "state": "needs_manual_invite", "message": PRIVATE_CHANNEL_INVITE_MESSAGE}
        slack_client.conversations_join(channel=channel_id)
        self.mark_channel(org_id, channel_id, joined=True, is_private=False)
        return {"joined": True, "state": "joined"}

    def read_thread_context(
        self,
        org_id: str,
        channel_id: str,
        thread_ts: str,
        *,
        slack_client: Any,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Read thread replies only when channel is marked joined (REQ-SLK-004, REQ-SLK-011)."""
        if not self.is_joined(org_id, channel_id):
            return []
        resp = slack_client.conversations_replies(channel=channel_id, ts=thread_ts)
        msgs = list(resp.get("messages") or [])
        cap = limit if limit is not None else self.thread_context_limit
        return msgs[-cap:]

    def read_channel_history(
        self,
        org_id: str,
        channel_id: str,
        *,
        slack_client: Any,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Read channel history only when channel is marked joined (REQ-SLK-011)."""
        if not self.is_joined(org_id, channel_id):
            return []
        resp = slack_client.conversations_history(channel=channel_id, limit=limit)
        return list(resp.get("messages") or [])[:limit]

    def handle_mention(
        self,
        org_id: str,
        *,
        channel_id: str,
        thread_ts: str,
        message_ts: str,
        asker_slack_user_id: str,
        text: str,
        slack_client: Any,
        investigation_starter: Callable[..., dict[str, Any]] | None = None,
        ask_runner: Callable[..., dict[str, Any]] | None = None,
        credential_broker: Callable[[str, str], dict[str, Any]] | None = None,
        existing_investigation_id: str | None = None,
    ) -> dict[str, Any]:
        """Handle an app_mention in a joined channel, always replying in-thread with links & reply box."""
        linked_user_id = self.linked_accounts.get((org_id, asker_slack_user_id))
        wants_investigation = "investigate" in (text or "").lower()

        if wants_investigation:
            if not linked_user_id:
                slack_client.chat_postMessage(
                    channel=channel_id,
                    thread_ts=thread_ts,
                    text=UNLINKED_ASKER_MESSAGE,
                )
                record = {
                    "id": str(uuid.uuid4()),
                    "org_id": org_id,
                    "channel_id": channel_id,
                    "thread_ts": thread_ts,
                    "message_ts": message_ts,
                    "asker_slack_user_id": asker_slack_user_id,
                    "linked_user_id": None,
                    "investigation_id": None,
                    "status": "refused_unlinked",
                }
                self.mentions.append(record)
                return record

            broker_ctx = credential_broker(org_id, linked_user_id) if credential_broker else {"user_id": linked_user_id}
            progress = slack_client.chat_postMessage(
                channel=channel_id,
                thread_ts=thread_ts,
                text="Starting investigation...",
            )
            progress_ts = progress["ts"]
            started = (
                investigation_starter(org_id=org_id, source=text, actor_user_id=linked_user_id, credentials=broker_ctx)
                if investigation_starter
                else {"canvasId": str(uuid.uuid4()), "summary": "Investigation started."}
            )
            inv_id = started["canvasId"]
            link = investigation_url(inv_id, self.public_url)
            body_text = f"{started.get('summary', 'Investigation complete.')}\nView full investigation: {link}"
            blocks = [
                {"type": "section", "text": {"type": "mrkdwn", "text": body_text}},
                *reply_box_blocks(channel_id, thread_ts),
            ]
            slack_client.chat_update(
                channel=channel_id,
                ts=progress_ts,
                text=body_text,
                blocks=blocks,
            )
            record = {
                "id": str(uuid.uuid4()),
                "org_id": org_id,
                "channel_id": channel_id,
                "thread_ts": thread_ts,
                "message_ts": message_ts,
                "asker_slack_user_id": asker_slack_user_id,
                "linked_user_id": linked_user_id,
                "investigation_id": inv_id,
                "url": link,
                "status": "replied",
            }
            self.mentions.append(record)
            return record

        # Q&A / follow-up mention in any joined channel.
        context_msgs = self.read_thread_context(org_id, channel_id, thread_ts, slack_client=slack_client)
        referenced_context: dict[str, list[dict[str, Any]]] = {}
        for ref_ch in extract_referenced_channels(text):
            if self.is_joined(org_id, ref_ch):
                referenced_context[ref_ch] = self.read_channel_history(org_id, ref_ch, slack_client=slack_client)

        progress = slack_client.chat_postMessage(
            channel=channel_id,
            thread_ts=thread_ts,
            text="Looking into it...",
        )
        progress_ts = progress["ts"]
        answer_out = (
            ask_runner(
                question=text,
                thread_context=context_msgs,
                referenced_channels=referenced_context,
                linked_user_id=linked_user_id,
            )
            if ask_runner
            else {"answer": "Answered."}
        )
        inv_id = answer_out.get("investigation_id") or existing_investigation_id
        link = investigation_url(inv_id, self.public_url) if inv_id else None
        reply_text = str(answer_out.get("answer") or "Answered.")
        if link:
            reply_text = f"{reply_text}\nInvestigation: {link}"
        blocks = [
            {"type": "section", "text": {"type": "mrkdwn", "text": reply_text}},
            *reply_box_blocks(channel_id, thread_ts),
        ]
        slack_client.chat_update(
            channel=channel_id,
            ts=progress_ts,
            text=reply_text,
            blocks=blocks,
        )
        record = {
            "id": str(uuid.uuid4()),
            "org_id": org_id,
            "channel_id": channel_id,
            "thread_ts": thread_ts,
            "message_ts": message_ts,
            "asker_slack_user_id": asker_slack_user_id,
            "linked_user_id": linked_user_id,
            "investigation_id": inv_id,
            "url": link,
            "status": "replied",
        }
        self.mentions.append(record)
        return record
