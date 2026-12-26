"""POST /api/v1/postmortems request validation and an in-memory draft store (M10-11)."""

from __future__ import annotations

import re
import uuid
from typing import Any, Callable

from .errors import ApiError, ErrorCode

STEERING_MAX = 2000
CHANNEL_URL_RE = re.compile(
    r"(?:https?://)?(?:[a-z0-9-]+\.)?slack\.com/archives/([A-Z0-9]+)|<#([A-Z0-9]+)(?:\|[^>]*)?>|\b([CGD][A-Z0-9]{8,})\b",
    re.I,
)


def channel_id_from_url(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = CHANNEL_URL_RE.search(text)
    if not match:
        return ""
    return next((part for part in match.groups() if part), "").upper()


def validate_web_request(description: str | None, channel_url: str | None) -> dict[str, str]:
    desc = str(description or "").strip()[:STEERING_MAX]
    url = str(channel_url or "").strip()
    if not desc and not url:
        raise ApiError(ErrorCode.invalid_argument, "description or channel_url is required")
    channel_id = channel_id_from_url(url) if url else ""
    if url and not channel_id:
        raise ApiError(ErrorCode.invalid_argument, "channel_url is not a Slack channel link")
    return {"description": desc, "channel_url": url, "channel_id": channel_id}


class InMemoryPostmortemRepository:
    """Test double: stores drafts created by POST /api/v1/postmortems."""

    def __init__(self, runner: Callable[[dict[str, str]], dict[str, Any]] | None = None) -> None:
        self.runner = runner
        self.rows: dict[str, dict[str, Any]] = {}

    def create(self, org_id: str, description: str, channel_url: str) -> dict[str, Any]:
        parsed = validate_web_request(description, channel_url)
        if self.runner is not None:
            created = self.runner(parsed)
        else:
            pid = str(uuid.uuid4())
            body = f"# Postmortem\n\n## Summary\n{parsed['description'] or parsed['channel_id']}\n"
            created = {
                "id": pid,
                "state": "proposed",
                "kind": "postmortem",
                "body": body,
                "version": 1,
                "versions": [{"version": 1, "body": body}],
            }
        created = {**created, "org_id": org_id, "state": created.get("state") or "proposed"}
        if created.get("state") != "proposed":
            created["state"] = "proposed"
        self.rows[created["id"]] = created
        return created

    def get(self, org_id: str, proposal_id: str) -> dict[str, Any]:
        row = self.rows.get(proposal_id)
        if row is None or row.get("org_id") != org_id:
            raise ApiError(ErrorCode.not_found, "Postmortem draft not found.")
        return row

    def edit(self, org_id: str, proposal_id: str, instruction: str) -> dict[str, Any]:
        row = self.get(org_id, proposal_id)
        text = str(instruction or "").strip()[:STEERING_MAX]
        if not text:
            raise ApiError(ErrorCode.invalid_argument, "instruction is required")
        versions = list(row.get("versions") or [{"version": 1, "body": row.get("body") or ""}])
        version = int(row.get("version") or 1) + 1
        body = f"{row.get('body') or ''}\n\n_Edit:_ {text}\n"
        versions.append({"version": version, "body": body})
        row.update(body=body, version=version, versions=versions, state="proposed")
        return row
