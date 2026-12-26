"""Standalone chats with 'me' vs 'organization' ownership, share tokens, and escalation (M11-07)."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from .errors import ApiError, ErrorCode
from .investigations import InMemoryInvestigationRepository

VALID_OWNER_TYPES: tuple[str, ...] = ("me", "organization")
VALID_ORIGINS: tuple[str, ...] = ("slack", "web", "api", "mcp")


class InMemoryChatRepository:
    def __init__(self) -> None:
        self._chats: dict[str, dict[str, Any]] = {}
        self._share_index: dict[str, str] = {}

    def create_chat(
        self,
        org_id: str,
        *,
        owner_type: str,
        owner_user_id: str | None,
        title: str = "",
        origin: str = "web",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        ot = (owner_type or "").strip().lower()
        if ot not in VALID_OWNER_TYPES:
            raise ApiError(ErrorCode.invalid_argument, f"owner_type must be 'me' or 'organization' (got {owner_type!r}).")
        orig = (origin or "web").strip().lower()
        if orig not in VALID_ORIGINS:
            raise ApiError(ErrorCode.invalid_argument, f"Invalid origin {origin!r}.")
        if ot == "me" and not (owner_user_id or "").strip():
            raise ApiError(ErrorCode.invalid_argument, "'owner_user_id' is required for me-owned chats.")

        cid = str(uuid.uuid4())
        token = f"share_{secrets.token_urlsafe(16)}" if ot == "organization" else None
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        rec = {
            "id": cid,
            "org_id": org_id,
            "owner_type": ot,
            "owner_user_id": owner_user_id if ot == "me" else None,
            "share_token": token,
            "title": (title or "").strip(),
            "origin": orig,
            "investigation_id": None,
            "created_at": ts,
        }
        self._chats[cid] = rec
        if token is not None:
            self._share_index[token] = cid
        return dict(rec)

    def get_chat(self, org_id: str, chat_id: str, *, actor_user_id: str) -> dict[str, Any]:
        rec = self._chats.get(chat_id)
        if rec is None or rec["org_id"] != org_id:
            raise ApiError(ErrorCode.not_found, f"Chat not found: {chat_id}")
        if rec["owner_type"] == "me" and rec["owner_user_id"] != actor_user_id:
            raise ApiError(ErrorCode.not_found, f"Chat not found: {chat_id}")
        return dict(rec)

    def get_by_share_token(self, org_id: str, share_token: str) -> dict[str, Any]:
        cid = self._share_index.get(share_token)
        if cid is None:
            raise ApiError(ErrorCode.not_found, "Shared chat not found.")
        rec = self._chats.get(cid)
        if rec is None or rec["org_id"] != org_id or rec["owner_type"] != "organization":
            raise ApiError(ErrorCode.not_found, "Shared chat not found.")
        return dict(rec)

    def escalate_chat(
        self,
        org_id: str,
        chat_id: str,
        *,
        actor_user_id: str,
        investigation_repo: InMemoryInvestigationRepository,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Escalate a standalone chat to a deep investigation; idempotent on repeat (REQ-WF-138)."""
        self.get_chat(org_id, chat_id, actor_user_id=actor_user_id)
        rec = self._chats[chat_id]
        if rec["investigation_id"]:
            inv = investigation_repo.get_investigation(org_id, rec["investigation_id"])
            return {
                "chat_id": chat_id,
                "investigation_id": rec["investigation_id"],
                "canvasUrl": inv["canvasUrl"],
                "deduped": True,
            }
        started = investigation_repo.start_investigation(
            org_id,
            source=rec["title"] or f"Escalated chat {chat_id}",
            alert_id=None,
            labels={"chat_id": chat_id},
            now=now,
        )
        rec["investigation_id"] = started["canvasId"]
        return {
            "chat_id": chat_id,
            "investigation_id": started["canvasId"],
            "canvasUrl": started["canvasUrl"],
            "deduped": False,
        }
