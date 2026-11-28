"""Slack helpers: the domain guard and a slow, polite reader.

Hard rule 2: call `auth.test` before any other Slack call and stop when the
workspace is not the test workspace.
"""
import time
from urllib.parse import urlparse

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

MIN_GAP_SECONDS = 3.0


class GuardError(Exception):
    pass


def guard(token: str, team_domain: str | None) -> dict:
    """Run auth.test and the domain guard. Return the auth.test data and the scopes."""
    if not team_domain:
        raise GuardError("SLACK_TEAM_DOMAIN is empty")
    client = WebClient(token=token, timeout=15)
    try:
        resp = client.auth_test()
    except SlackApiError as e:
        raise GuardError(f"auth.test failed: {e.response.get('error')}") from None
    url = (resp.get("url") or "").lower()
    team = (resp.get("team") or "").lower()
    if "tenderly" in url or "tenderly" in team:
        raise GuardError("the workspace is a Tenderly workspace; stop")
    host = urlparse(url).hostname or ""
    if host.split(".")[0] != team_domain.lower():
        raise GuardError(f"workspace URL {url!r} does not match SLACK_TEAM_DOMAIN")
    headers = {k.lower(): v for k, v in (resp.headers or {}).items()}
    scopes = {s.strip() for s in headers.get("x-oauth-scopes", "").split(",") if s.strip()}
    return {
        "url": resp.get("url"),
        "team": resp.get("team"),
        "team_id": resp.get("team_id"),
        "user_id": resp.get("user_id"),
        "bot_id": resp.get("bot_id"),
        "scopes": sorted(scopes),
    }


class SlackReader:
    """Every call waits until 3 seconds passed since the last call.

    On `ratelimited` it sleeps for Retry-After and tries again (max 3 times).
    `ratelimited_count` counts how often Slack said `ratelimited`.
    """

    def __init__(self, token: str):
        self.client = WebClient(token=token, timeout=20)
        self._last = 0.0
        self.ratelimited_count = 0

    def call(self, method: str, **kwargs):
        for _ in range(4):
            wait = self._last + MIN_GAP_SECONDS - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                return self.client.api_call(method, http_verb="GET", params=kwargs)
            except SlackApiError as e:
                if e.response.get("error") == "ratelimited" or e.response.status_code == 429:
                    self.ratelimited_count += 1
                    retry = int((e.response.headers or {}).get("Retry-After", "5"))
                    time.sleep(max(retry, MIN_GAP_SECONDS))
                    continue
                raise
        raise RuntimeError(f"{method}: still ratelimited after 3 tries")

    def history(self, channel: str, limit: int = 100) -> list[dict]:
        """Messages of the channel, oldest first."""
        resp = self.call("conversations.history", channel=channel, limit=limit)
        return list(reversed(resp.get("messages", [])))

    def info(self, channel: str) -> dict:
        return self.call("conversations.info", channel=channel).get("channel", {})

    def members(self, channel: str) -> list[str]:
        return self.call("conversations.members", channel=channel, limit=200).get("members", [])

    def users(self) -> list[dict]:
        return self.call("users.list", limit=200).get("members", [])

    def user_info(self, user: str) -> dict:
        return self.call("users.info", user=user).get("user", {})


def find_by_block_id(messages: list[dict], block_id: str) -> list[dict]:
    return [m for m in messages if any(b.get("block_id") == block_id for b in m.get("blocks") or [])]


def buttons(message: dict) -> list[dict]:
    """All button elements in a message (actions blocks and section accessories)."""
    found = []
    for block in message.get("blocks") or []:
        for el in block.get("elements") or []:
            if el.get("type") == "button":
                found.append({**el, "_block_id": block.get("block_id")})
        acc = block.get("accessory") or {}
        if acc.get("type") == "button":
            found.append({**acc, "_block_id": block.get("block_id")})
    return found


def message_text(message: dict) -> str:
    """The plain text of a message: `text` plus every text field in the blocks."""
    parts = [message.get("text") or ""]

    def walk(node):
        if isinstance(node, dict):
            if isinstance(node.get("text"), str):
                parts.append(node["text"])
            for v in node.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(message.get("blocks") or [])
    return "\n".join(parts)


def owner_user_id(reader: SlackReader) -> str | None:
    for user in reader.users():
        if user.get("is_owner") and not user.get("is_bot") and not user.get("deleted"):
            return user.get("id")
    return None
