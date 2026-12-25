"""Connector-side client for resolving Slack actors via the control API (M04-06).

Caches nothing beyond a single request so role changes, account disables, and
new Slack links take effect immediately.
"""

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .messages import redact


@dataclass(frozen=True)
class ActorResult:
    mapped: bool
    is_bot: bool
    user_id: str | None = None
    org_id: str | None = None
    email: str | None = None
    role: str | None = None
    permissions: tuple[str, ...] = ()
    can_approve: bool = False
    reason: str = ""


class ControlActorClient:
    """HTTP client calling control/api/slack_actor.py with the connector service key."""

    def __init__(self, control_url: str, service_key: str, *, timeout: float = 5.0, opener=None) -> None:
        self.control_url = control_url.rstrip("/")
        self.service_key = service_key
        self.timeout = timeout
        self._opener = opener

    def _post_json(self, path: str, payload: dict) -> tuple[int, dict]:
        url = f"{self.control_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if self.service_key:
            headers["Authorization"] = f"Bearer {self.service_key}"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        open_fn = self._opener if self._opener is not None else urllib.request.urlopen
        try:
            with open_fn(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            try:
                raw = exc.read().decode("utf-8")
                body = json.loads(raw) if raw else {}
            except Exception:
                body = {}
            return exc.code, body

    def resolve(
        self,
        slack_user_id: str,
        *,
        slack_team_id: str = "",
        is_bot: bool = False,
        email: str | None = None,
    ) -> ActorResult:
        if is_bot or slack_user_id == "USLACKBOT":
            return ActorResult(mapped=False, is_bot=True, reason="bot")
        payload = {
            "slack_user_id": slack_user_id,
            "slack_team_id": slack_team_id,
            "is_bot": is_bot,
            "email": email,
        }
        try:
            status, body = self._post_json("/api/v1/internal/slack/resolve", payload)
        except Exception as exc:
            print(f"control actor lookup failed: {redact(exc)}", flush=True)
            return ActorResult(mapped=False, is_bot=False, reason="identity_unavailable")
        if status != 200:
            return ActorResult(mapped=False, is_bot=False, reason=f"control_http_{status}")
        principal = body.get("principal") or {}
        return ActorResult(
            mapped=bool(body.get("mapped")),
            is_bot=bool(body.get("is_bot")),
            user_id=principal.get("user_id"),
            org_id=principal.get("org_id"),
            email=principal.get("email"),
            role=body.get("role"),
            permissions=tuple(body.get("permissions") or ()),
            can_approve=bool(body.get("can_approve")),
            reason=str(body.get("reason") or ""),
        )

    def redeem_link_code(
        self,
        code: str,
        slack_user_id: str,
        *,
        slack_team_id: str = "",
        is_bot: bool = False,
        email: str | None = None,
    ) -> tuple[bool, str]:
        if is_bot or slack_user_id == "USLACKBOT":
            return False, "Bots cannot link a Slack account."
        payload = {
            "code": code,
            "slack_user_id": slack_user_id,
            "slack_team_id": slack_team_id,
            "is_bot": is_bot,
            "email": email,
        }
        try:
            status, body = self._post_json("/api/v1/internal/slack/link", payload)
        except Exception as exc:
            print(f"control slack link failed: {redact(exc)}", flush=True)
            return False, "Could not reach Cinipal to complete linking. Try again later."
        if status == 200 and body.get("linked"):
            email_out = (body.get("principal") or {}).get("email") or "your Cinipal account"
            return True, f"Linked your Slack account to {email_out}."
        msg = ((body.get("error") or {}).get("message")) or "Could not link your Slack account."
        return False, str(msg)


def actor_client_from_env() -> ControlActorClient | None:
    url = os.environ.get("CINIPAL_CONTROL_URL", "").strip()
    if not url:
        return None
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    return ControlActorClient(url, key)
