"""Slack actor identity resolution and explicit link-code routes (M04-06).

Connector-facing routes live under /api/v1/internal/slack/* and require the
connector's service key (Authorization: Bearer <CINIPAL_CONNECTOR_SERVICE_KEY>).
Browser-facing route POST /api/v1/slack/link-code lets a signed-in user generate
a one-time code to enter in Slack via `/cinipal link <code>`.
"""

import hmac
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from app.audit import AuditEvent
from app.store.audit import insert_audit_events

from ..authz import ROLE_RANK, permissions_for_role, require
from ..security import hash_token
from ..store import SlackIdentity, SlackLinkCode, User

router = APIRouter()
LINK_CODE_TTL = timedelta(minutes=10)
INTERNAL_SLACK_PREFIX = "/api/v1/internal/slack/"


class ResolveSlackActorRequest(BaseModel):
    slack_user_id: str
    slack_team_id: str = ""
    is_bot: bool = False
    email: str | None = None


class RedeemSlackLinkRequest(BaseModel):
    code: str
    slack_user_id: str
    slack_team_id: str = ""
    is_bot: bool = False
    email: str | None = None


def _extract_service_key(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-cinipal-service-key", "").strip()


def require_connector_service_key(request: Request) -> None:
    expected = request.app.state.settings.connector_service_key
    presented = _extract_service_key(request)
    if not expected or not presented or not hmac.compare_digest(presented.encode(), expected.encode()):
        raise ApiError(ErrorCode.unauthenticated, "Valid connector service key is required.")


def _unmapped_response(*, is_bot: bool, reason: str) -> dict:
    return {
        "mapped": False,
        "is_bot": is_bot,
        "principal": None,
        "role": None,
        "permissions": [],
        "can_approve": False,
        "reason": reason,
    }


def _confirmed_at(identity: SlackIdentity):
    if identity.slack_confirmed_at is not None:
        return identity.slack_confirmed_at
    # Rows written before the confirmation column existed: explicit and admin links were
    # already confirmation flows; email-domain matches were not.
    if identity.linked_by in ("explicit_link", "admin"):
        return identity.linked_at
    return None


def _mapped_response(user: User, identity: SlackIdentity) -> dict:
    confirmed_at = _confirmed_at(identity)
    return {
        "mapped": True,
        "is_bot": False,
        "principal": {
            "user_id": user.id,
            "org_id": user.org_id,
            "email": user.email,
            "linked_by": identity.linked_by,
        },
        "role": user.role,
        "permissions": permissions_for_role(user.role),
        "can_approve": user.role in ROLE_RANK,
        "slack_confirmed": confirmed_at is not None,
        "slack_confirmed_at": confirmed_at.isoformat() if confirmed_at else None,
        "reason": "",
    }


def _email_domain(email: str) -> str:
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].strip().lower()


@router.post("/api/v1/internal/slack/resolve", dependencies=[Depends(require_connector_service_key)])
def resolve_slack_actor(request: Request, body: ResolveSlackActorRequest):
    """Resolve a Slack user id to an org principal, role, and bot flag."""
    with request.app.state.store.slack_transaction(request.app.state.org_id):
        return _resolve_slack_actor(request, body)


def _resolve_slack_actor(request: Request, body: ResolveSlackActorRequest):
    slack_user_id = body.slack_user_id.strip()
    slack_team_id = body.slack_team_id.strip()
    if not slack_user_id:
        raise ApiError(ErrorCode.invalid_argument, "slack_user_id is required.")
    if body.is_bot or slack_user_id == "USLACKBOT":
        return _unmapped_response(is_bot=True, reason="bot")

    app = request.app.state
    store = app.store
    org_id = app.org_id
    now = app.sessions.clock()

    identity = store.get_slack_identity(org_id, slack_team_id, slack_user_id)
    if identity is not None:
        user = store.get_user(org_id, identity.user_id)
        if user is None or user.status != "active":
            return _unmapped_response(is_bot=False, reason="account_disabled")
        return _mapped_response(user, identity)

    # First-use email match only when the org explicitly allows the email domain.
    email_norm = (body.email or "").strip().lower()
    if email_norm:
        org = store.get_org(org_id)
        allowed_domains = {d.strip().lower().lstrip("@") for d in (org.slack_allowed_email_domains if org else ())}
        if allowed_domains and _email_domain(email_norm) in allowed_domains:
            user = store.get_user_by_email(org_id, email_norm)
            if user is not None and user.status == "active" and not user.slack_email_link_disabled:
                identity = store.upsert_slack_identity(
                    SlackIdentity(
                        org_id=org_id,
                        slack_team_id=slack_team_id,
                        slack_user_id=slack_user_id,
                        user_id=user.id,
                        linked_by="email_match",
                        linked_at=now,
                        verified_email=email_norm,
                    )
                )
                return _mapped_response(user, identity)

    return _unmapped_response(is_bot=False, reason="not_linked")


@router.post("/api/v1/internal/slack/link", dependencies=[Depends(require_connector_service_key)])
def redeem_slack_link(request: Request, body: RedeemSlackLinkRequest):
    """Redeem a one-time link code from `/cinipal link <code>` to bind a Slack user to an org user."""
    with request.app.state.store.slack_transaction(request.app.state.org_id):
        return _redeem_slack_link(request, body)


def _redeem_slack_link(request: Request, body: RedeemSlackLinkRequest):
    slack_user_id = body.slack_user_id.strip()
    slack_team_id = body.slack_team_id.strip()
    code = body.code.strip()
    if not slack_user_id or not code:
        raise ApiError(ErrorCode.invalid_argument, "code and slack_user_id are required.")
    if body.is_bot or slack_user_id == "USLACKBOT":
        raise ApiError(ErrorCode.permission_denied, "Bots cannot link a Slack account.")

    app = request.app.state
    store = app.store
    org_id = app.org_id
    now = app.sessions.clock()

    consumed = store.consume_slack_link_code(org_id, hash_token(code), now)
    if consumed is None:
        raise ApiError(ErrorCode.invalid_argument, "This link code is invalid or expired.")

    user = store.get_user(org_id, consumed.user_id)
    if user is None or user.status != "active":
        raise ApiError(ErrorCode.permission_denied, "This account is disabled.")

    email_norm = (body.email or "").strip().lower() or None
    existing = store.get_slack_identity(org_id, slack_team_id, slack_user_id)
    if existing is not None:
        if existing.user_id != user.id:
            raise ApiError(ErrorCode.conflict, "This Slack account is already linked to another user.")
        if existing.linked_by != "email_match":
            raise ApiError(ErrorCode.conflict, "This Slack account is already linked.")
    identity = store.upsert_slack_identity(
        SlackIdentity(
            org_id=org_id,
            slack_team_id=slack_team_id,
            slack_user_id=slack_user_id,
            user_id=user.id,
            linked_by="explicit_link",
            linked_at=existing.linked_at if existing is not None else now,
            verified_email=(existing.verified_email if existing is not None else email_norm),
            slack_confirmed_at=now,
        )
    )
    return {
        "linked": True,
        "principal": {
            "user_id": user.id,
            "org_id": user.org_id,
            "email": user.email,
            "linked_by": identity.linked_by,
        },
        "role": user.role,
    }


@router.post("/api/v1/slack/link-code")
def create_slack_link_code(request: Request, user: User = Depends(require("investigations.read_own"))):
    """Issue a one-time link code for the signed-in user to enter in Slack with `/cinipal link <code>`."""
    app = request.app.state
    now = app.sessions.clock()
    code = secrets.token_urlsafe(12)
    expires_at = now + LINK_CODE_TTL
    with app.store.slack_transaction(user.org_id):
        app.store.create_slack_link_code(
            SlackLinkCode(
                code_hash=hash_token(code),
                org_id=user.org_id,
                user_id=user.id,
                created_at=now,
                expires_at=expires_at,
            ),
            now,
        )
    return {
        "code": code,
        "expires_at": expires_at.isoformat(),
        "command": f"/cinipal link {code}",
    }


@router.get("/api/v1/slack/identity")
def list_slack_identity(request: Request, user: User = Depends(require("investigations.read_own"))):
    return {"items": [
        {"slack_user_id": row.slack_user_id, "slack_team_id": row.slack_team_id,
         "linked_at": row.linked_at, "confirmed_at": _confirmed_at(row)}
        for row in request.app.state.store.list_slack_identities_for_user(user.org_id, user.id)
    ]}


@router.delete("/api/v1/slack/identity")
def unlink_slack_identity(request: Request, user: User = Depends(require("investigations.read_own"))):
    store = request.app.state.store
    with store.slack_transaction(user.org_id):
        removed = store.unlink_slack(user.org_id, user.id)
        event = AuditEvent(org_id=user.org_id, category="system", activity_type="slack_identity_unlinked",
                           actor_type="user", actor_id=user.id, actor_surface="web", origin="web",
                           payload={"removed_links": removed})
        insert_audit_events(store.db, [event.to_row()])
    return {"removed": removed}
