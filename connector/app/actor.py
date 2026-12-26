"""Connector-side client for resolving Slack actors via the control API (M04-06).

Caches nothing beyond a single request so role changes, account disables, and
new Slack links take effect immediately.
"""

import json
import os
import urllib.error
import urllib.request
import uuid
from collections.abc import Collection
from dataclasses import dataclass, replace

from control.policy.approval import evaluate_approval

from .messages import redact

ALLOWED_SLACK_ROLES: frozenset[str] = frozenset({"admin", "member"})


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
    principal_kind: str = "person"
    slack_confirmed: bool = False
    slack_confirmed_at: str | None = None

    @property
    def slack_identity_confirmed(self) -> bool:
        """True when the Slack identity has completed a confirmation flow."""
        return bool(self.slack_confirmed or self.slack_confirmed_at)

    def has_role(self, roles: Collection[str] = ALLOWED_SLACK_ROLES) -> bool:
        """True when this actor is a mapped human person holding one of `roles`."""
        if not self.mapped or self.is_bot or self.principal_kind != "person":
            return False
        return (self.role or "").strip().lower() in {r.strip().lower() for r in roles}


def org_user_id(user_id: str) -> bool:
    try:
        return str(uuid.UUID(user_id)) == user_id
    except ValueError:
        return False


def org_approval_actor(store, org_id: str, user_id: str) -> ActorResult:
    row = None
    if org_user_id(user_id) and not store.is_memory:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT role, status FROM users WHERE org_id = %s AND id = %s",
                (org_id, user_id),
            ).fetchone()
    active = row is not None and row["status"] == "active"
    role = row["role"] if active else None
    return ActorResult(
        mapped=active, is_bot=False, user_id=user_id, org_id=org_id, role=role,
        can_approve=role in ALLOWED_SLACK_ROLES,
        reason="" if active else "account_disabled",
    )


def _actor_from_control_body(body: dict) -> ActorResult:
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
        principal_kind=str(principal.get("kind") or "person"),
        slack_confirmed=bool(body.get("slack_confirmed")),
        slack_confirmed_at=(str(body["slack_confirmed_at"]) if body.get("slack_confirmed_at") else None),
    )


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
        return _actor_from_control_body(body)

    def authorize_approval(
        self,
        slack_user_id: str,
        *,
        proposal: dict,
        slack_team_id: str = "",
        is_bot: bool = False,
        email: str | None = None,
    ) -> ActorResult:
        """Ask the control plane to resolve the clicker and authorize this exact proposal."""
        if is_bot or slack_user_id == "USLACKBOT":
            return ActorResult(mapped=False, is_bot=True, reason="bot")
        payload = {
            "slack_user_id": slack_user_id,
            "slack_team_id": slack_team_id,
            "is_bot": is_bot,
            "email": email,
            "proposal": proposal,
        }
        try:
            status, body = self._post_json("/api/v1/internal/approvals/authorize", payload)
        except Exception as exc:
            print(f"control approval authorization failed: {redact(exc)}", flush=True)
            return ActorResult(mapped=False, is_bot=False, reason="identity_unavailable")
        if status == 404:
            # Older control plane during a rolling deploy: resolve identity and let the
            # connector's shared approval module evaluate the same rules locally.
            return self.resolve(slack_user_id, slack_team_id=slack_team_id, is_bot=is_bot, email=email)
        if status != 200:
            return ActorResult(mapped=False, is_bot=False, reason=f"control_http_{status}")
        actor = _actor_from_control_body(body)
        return replace(
            actor,
            can_approve=bool(body.get("allowed")),
            reason=str(body.get("reason") or actor.reason),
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


class SeededActorClient:
    """E2E-only wrapper seeding listed Slack user IDs as Member without editing locked e2e/ files (D22)."""

    def __init__(self, seeded_member_ids: Collection[str], inner: ControlActorClient | None = None) -> None:
        self.seeded_member_ids = frozenset(uid.strip() for uid in seeded_member_ids if uid.strip())
        self.inner = inner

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
        if slack_user_id in self.seeded_member_ids:
            return ActorResult(
                mapped=True,
                is_bot=False,
                user_id=f"e2e:{slack_user_id}",
                email=email,
                role="member",
                # The locked happy-path clicker is synthetic and has no users row. Give the
                # test-only principal the write-action right so it can exercise the real
                # approval path; ordinary Member users still do not receive actions.policy.
                permissions=("investigations.run", "actions.policy"),
                can_approve=True,
                principal_kind="person",
                slack_confirmed=True,
            )
        if self.inner is not None:
            return self.inner.resolve(
                slack_user_id, slack_team_id=slack_team_id, is_bot=is_bot, email=email
            )
        return ActorResult(mapped=False, is_bot=False, reason="not_linked")

    def authorize_approval(
        self,
        slack_user_id: str,
        *,
        proposal: dict,
        slack_team_id: str = "",
        is_bot: bool = False,
        email: str | None = None,
    ) -> ActorResult:
        actor = self.resolve(slack_user_id, slack_team_id=slack_team_id, is_bot=is_bot, email=email)
        if actor.is_bot or not actor.mapped:
            return actor
        decision = evaluate_approval(actor, proposal)
        return replace(actor, can_approve=decision.allowed, reason=decision.reason or actor.reason)

    def redeem_link_code(
        self,
        code: str,
        slack_user_id: str,
        *,
        slack_team_id: str = "",
        is_bot: bool = False,
        email: str | None = None,
    ) -> tuple[bool, str]:
        if self.inner is not None:
            return self.inner.redeem_link_code(
                code, slack_user_id, slack_team_id=slack_team_id, is_bot=is_bot, email=email
            )
        return False, "Account linking is not configured on this connector."


def actor_client_from_env() -> ControlActorClient | SeededActorClient | None:
    url = os.environ.get("CINIPAL_CONTROL_URL", "").strip()
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if os.environ.get("CINIPAL_RUNTIME_DATABASE_URL", "").strip():
        if not key:
            raise RuntimeError("Production Slack identity resolution requires CINIPAL_CONNECTOR_SERVICE_KEY.")
        return ControlActorClient(url or "http://web:3100", key)
    client: ControlActorClient | None = ControlActorClient(url, key) if url else None
    if os.environ.get("E2E_TEST_HOOKS", "0") == "1":
        raw_seed = os.environ.get("CINIPAL_E2E_SEED_SLACK_USERS", "").strip()
        seeded = [uid.strip() for uid in raw_seed.split(",") if uid.strip()]
        if seeded:
            return SeededActorClient(seeded, inner=client)
    return client
