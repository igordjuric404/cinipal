"""Internal control-plane bridge for web postmortem requests (M10-11)."""

from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from . import postmortem


class PostmortemCreate(BaseModel):
    description: str | None = None
    channel_url: str | None = None
    org_id: str | None = None


class PostmortemEdit(BaseModel):
    instruction: str = ""
    org_id: str | None = None


def _require_key(authorization: str) -> None:
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if not key or not hmac.compare_digest(authorization.encode(), f"Bearer {key}".encode()):
        raise HTTPException(401, "Valid connector service key is required.")


def router(flow) -> APIRouter:
    api = APIRouter()

    @api.post("/internal/postmortems")
    def create(body: PostmortemCreate, authorization: str = Header(default="")):
        _require_key(authorization)
        if body.org_id and str(body.org_id) != flow.org_id:
            raise HTTPException(404, "Organization not found.")
        parsed = postmortem.validate_web_request(body.description, body.channel_url)
        if not parsed["ok"]:
            raise HTTPException(400, parsed["error"])
        out = flow.request_postmortem(
            description=parsed["description"],
            channel_url=parsed["channel_url"],
            cid=parsed["channel_id"],
            source="chat",
            post=bool(parsed["channel_id"]),
        )
        if not out.get("ok"):
            raise HTTPException(400, out.get("error") or "could not draft a postmortem")
        proposal = out["proposal"]
        return {
            "id": proposal["id"],
            "state": proposal["state"],
            "kind": proposal["kind"],
            "body": proposal["body"],
            "version": (proposal.get("metadata") or {}).get("version") or 1,
            "versions": (proposal.get("metadata") or {}).get("versions") or [],
        }

    @api.get("/internal/postmortems/{proposal_id}")
    def get_one(proposal_id: str, authorization: str = Header(default="")):
        _require_key(authorization)
        from .store import knowledge_proposals

        proposal = knowledge_proposals.get_proposal(flow.store, flow.org_id, proposal_id)
        if proposal is None or proposal.get("kind") != "postmortem":
            raise HTTPException(404, "Postmortem draft not found.")
        return {
            "id": proposal["id"],
            "state": proposal["state"],
            "kind": proposal["kind"],
            "body": proposal["body"],
            "version": (proposal.get("metadata") or {}).get("version") or 1,
            "versions": (proposal.get("metadata") or {}).get("versions") or [],
        }

    @api.post("/internal/postmortems/{proposal_id}/edit")
    def edit(proposal_id: str, body: PostmortemEdit, authorization: str = Header(default="")):
        _require_key(authorization)
        if body.org_id and str(body.org_id) != flow.org_id:
            raise HTTPException(404, "Organization not found.")
        from .store import knowledge_proposals

        proposal = knowledge_proposals.get_proposal(flow.store, flow.org_id, proposal_id)
        if proposal is None or proposal.get("kind") != "postmortem":
            raise HTTPException(404, "Postmortem draft not found.")
        cid = proposal.get("slack_channel_id") or ""
        out = flow.edit_postmortem(proposal_id, body.instruction, cid=cid, post=bool(cid))
        if not out.get("ok"):
            raise HTTPException(400, out.get("error") or "could not edit the postmortem")
        updated = out["proposal"]
        return {
            "id": updated["id"],
            "state": updated["state"],
            "kind": updated["kind"],
            "body": updated["body"],
            "section": out.get("section"),
            "version": out.get("version"),
            "versions": (updated.get("metadata") or {}).get("versions") or [],
        }

    return api
