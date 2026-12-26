"""Session owner and admin access checks (M15-02: REQ-ENG-139, REQ-ENG-023).

Rules:
- API, MCP, and personal-chat follow-ups require the session owner.
- An alert-started session has no human owner; only admins can follow up on it.
- An admin cannot follow up on another person's session unless they own it.
- Incident-channel mentions (`surface="incident_mention"`) are not gated here (REQ-WF-046).
- Trigger register, list, and delete require the `admin` role.
- Interim admin list is read from `CINIPAL_ADMIN_SLACK_IDS` until M04 roles are wired everywhere.
- Without the control API, only that list holds the org approval right (M02-09, D22).
- Every denial records an event with actor, action, and timestamp, scrubbed of tokens.
"""

from __future__ import annotations

import os
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from . import audit_redact
from . import messages as M
from .actor import ActorResult

ADMIN_ENV_VAR = "CINIPAL_ADMIN_SLACK_IDS"
VALID_ROLES: frozenset[str] = frozenset({"admin", "member"})
TRIGGER_ACTIONS: frozenset[str] = frozenset({
    "trigger.register",
    "trigger.list",
    "trigger.delete",
})
INCIDENT_MENTION_SURFACE = "incident_mention"


class AccessDeniedError(PermissionError):
    """Raised when an actor is not permitted to perform a gated action (HTTP 403)."""

    status_code: int = 403

    def __init__(
        self,
        message: str,
        *,
        action: str,
        actor_id: str | None = None,
        reason: str = "forbidden",
    ) -> None:
        super().__init__(message)
        self.action = action
        self.actor_id = actor_id
        self.reason = reason


@dataclass(frozen=True)
class _NormalizedActor:
    ids: tuple[str, ...]
    primary_id: str | None
    role: str | None
    is_bot: bool
    active: bool
    mapped: bool
    principal_kind: str

    @property
    def is_valid_human(self) -> bool:
        return (
            self.mapped
            and not self.is_bot
            and self.active
            and self.principal_kind == "person"
            and bool(self.ids)
        )


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _scrub(value: Any) -> str:
    text = str(value) if value is not None else ""
    return audit_redact.redact_secrets(M.redact(text))


def admin_slack_ids_from_env(env: Mapping[str, str] | None = None) -> frozenset[str]:
    """Return the interim admin Slack IDs from CINIPAL_ADMIN_SLACK_IDS."""
    source = env if env is not None else os.environ
    raw = source.get(ADMIN_ENV_VAR, "")
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def approval_actor(slack_user_id: str, *, env: Mapping[str, str] | None = None) -> ActorResult:
    """The clicker's approval right when no control API is configured to resolve identities."""
    if slack_user_id == "USLACKBOT":
        return ActorResult(mapped=False, is_bot=True, reason="bot")
    if slack_user_id not in admin_slack_ids_from_env(env):
        return ActorResult(mapped=False, is_bot=False, reason="no_approval_right")
    return ActorResult(mapped=True, is_bot=False, user_id=slack_user_id, role="admin", can_approve=True)


def _extract_actor(actor: Any) -> _NormalizedActor:
    if actor is None:
        return _NormalizedActor(
            ids=(), primary_id=None, role=None, is_bot=False, active=False, mapped=False, principal_kind="person"
        )
    if isinstance(actor, str):
        uid = _clean_str(actor)
        is_bot = uid == "USLACKBOT"
        return _NormalizedActor(
            ids=(uid,) if uid else (),
            primary_id=uid,
            role=None,
            is_bot=is_bot,
            active=bool(uid),
            mapped=bool(uid),
            principal_kind="person",
        )
    if isinstance(actor, Mapping):
        raw_ids = (
            _clean_str(actor.get("user_id")),
            _clean_str(actor.get("id")),
            _clean_str(actor.get("slack_user_id")),
        )
        ids = tuple(dict.fromkeys(i for i in raw_ids if i))
        primary_id = ids[0] if ids else None
        is_bot = bool(actor.get("is_bot", False)) or ("USLACKBOT" in ids)
        mapped = bool(actor.get("mapped", True))
        status = (_clean_str(actor.get("status")) or "active").lower()
        kind = (_clean_str(actor.get("principal_kind") or actor.get("kind")) or "person").lower()
        role = (_clean_str(actor.get("role")) or "").lower() or None
        return _NormalizedActor(
            ids=ids,
            primary_id=primary_id,
            role=role,
            is_bot=is_bot,
            active=(status == "active"),
            mapped=mapped,
            principal_kind=kind,
        )

    user = getattr(actor, "user", None)
    raw_ids = (
        _clean_str(getattr(actor, "user_id", None)),
        _clean_str(getattr(actor, "id", None)),
        _clean_str(getattr(actor, "slack_user_id", None)),
        _clean_str(getattr(user, "id", None)) if user is not None else None,
        _clean_str(getattr(user, "user_id", None)) if user is not None else None,
    )
    ids = tuple(dict.fromkeys(i for i in raw_ids if i))
    primary_id = ids[0] if ids else None
    is_bot = bool(getattr(actor, "is_bot", False)) or ("USLACKBOT" in ids)
    mapped = bool(getattr(actor, "mapped", True))
    status_raw = getattr(actor, "status", None) or (getattr(user, "status", None) if user is not None else None)
    status = (_clean_str(status_raw) or "active").lower()
    kind_raw = getattr(actor, "principal_kind", None) or getattr(actor, "kind", None)
    kind = (_clean_str(kind_raw) or "person").lower()
    role_raw = getattr(actor, "role", None) or (getattr(user, "role", None) if user is not None else None)
    role = (_clean_str(role_raw) or "").lower() or None
    return _NormalizedActor(
        ids=ids,
        primary_id=primary_id,
        role=role,
        is_bot=is_bot,
        active=(status == "active"),
        mapped=mapped,
        principal_kind=kind,
    )


def _extract_session(session: Any) -> tuple[str | None, str | None, str, str]:
    """Return (session_id, owner_user_id, started_by, channel_id)."""
    if session is None:
        return None, None, "alert", ""
    if isinstance(session, Mapping):
        sid = _clean_str(session.get("session_id") or session.get("id"))
        owner = _clean_str(session.get("owner_user_id"))
        started_by = (_clean_str(session.get("started_by")) or "").lower()
        channel_id = _clean_str(session.get("channel_id") or session.get("incident_id")) or ""
    else:
        sid = _clean_str(getattr(session, "session_id", None) or getattr(session, "id", None))
        owner = _clean_str(getattr(session, "owner_user_id", None))
        started_by = (_clean_str(getattr(session, "started_by", None)) or "").lower()
        channel_id = _clean_str(getattr(session, "channel_id", None) or getattr(session, "incident_id", None)) or ""
    if not started_by:
        started_by = "alert" if owner is None else "human"
    return sid, owner, started_by, channel_id


def is_admin(actor: Any, *, admin_ids: Collection[str] | None = None) -> bool:
    """True when `actor` holds the M04 admin role or appears in CINIPAL_ADMIN_SLACK_IDS."""
    norm = _extract_actor(actor)
    if not norm.is_valid_human:
        return False
    if norm.role == "admin":
        return True
    allowed_ids = (
        frozenset(i.strip() for i in admin_ids if i and i.strip())
        if admin_ids is not None
        else admin_slack_ids_from_env()
    )
    return any(uid in allowed_ids for uid in norm.ids)


def can_follow_up(
    session: Any,
    actor: Any,
    *,
    surface: str = "api",
    admin_ids: Collection[str] | None = None,
) -> bool:
    """Check whether `actor` may send a follow-up on `session` (REQ-ENG-139).

    Incident-channel mentions (`surface="incident_mention"`) are not gated here (REQ-WF-046).
    """
    if surface == INCIDENT_MENTION_SURFACE:
        return True
    norm = _extract_actor(actor)
    if not norm.is_valid_human:
        return False
    _sid, owner_user_id, started_by, _channel_id = _extract_session(session)
    if started_by == "alert" or owner_user_id is None:
        return is_admin(actor, admin_ids=admin_ids)
    return owner_user_id in norm.ids


def record_denial(
    events: Any,
    *,
    event_type: str,
    actor: Any,
    action: str,
    incident_id: str = "",
    investigation_id: str | None = None,
    session_id: str | None = None,
    surface: str | None = None,
    required_role: str | None = None,
    reason: str = "forbidden",
) -> dict | None:
    """Write a token-scrubbed denial event with actor, action, and timestamp."""
    if events is None:
        return None
    norm = _extract_actor(actor)
    safe_actor = _scrub(norm.primary_id or "anonymous")
    safe_action = _scrub(action)
    safe_reason = _scrub(reason)
    data: dict[str, Any] = {
        "actor_id": safe_actor,
        "action": safe_action,
        "reason": safe_reason,
    }
    if surface is not None:
        data["surface"] = _scrub(surface)
    if session_id is not None:
        data["session_id"] = _scrub(session_id)
    if required_role is not None:
        data["required_role"] = _scrub(required_role)
    safe_incident = _scrub(incident_id)
    return events.add(safe_incident, event_type, data, investigation_id=investigation_id)


def require_follow_up(
    session: Any,
    actor: Any,
    *,
    surface: str = "api",
    events: Any = None,
    incident_id: str | None = None,
    investigation_id: str | None = None,
    admin_ids: Collection[str] | None = None,
) -> None:
    """Enforce `can_follow_up`, logging `follow_up_denied` and raising 403 on denial."""
    if can_follow_up(session, actor, surface=surface, admin_ids=admin_ids):
        return
    sid, owner_user_id, started_by, channel_id = _extract_session(session)
    reason = "alert_session_admin_only" if (started_by == "alert" or owner_user_id is None) else "not_session_owner"
    norm = _extract_actor(actor)
    safe_actor = _scrub(norm.primary_id or "anonymous")
    record_denial(
        events,
        event_type="follow_up_denied",
        actor=actor,
        action="follow_up",
        incident_id=incident_id if incident_id is not None else channel_id,
        investigation_id=investigation_id,
        session_id=sid,
        surface=surface,
        reason=reason,
    )
    raise AccessDeniedError(
        "Only the session owner may send follow-ups on this session.",
        action="follow_up",
        actor_id=safe_actor,
        reason=reason,
    )


def _normalize_roles(roles: str | Collection[str]) -> frozenset[str]:
    raw = (roles,) if isinstance(roles, str) else tuple(roles)
    if not raw:
        raise ValueError("roles must not be empty")
    normalized: set[str] = set()
    for role in raw:
        name = (role or "").strip().lower()
        if name not in VALID_ROLES:
            raise ValueError(f"unknown role: {role!r}")
        normalized.add(name)
    return frozenset(normalized)


def require_role(
    actor: Any,
    roles: str | Collection[str],
    *,
    action: str = "role_check",
    events: Any = None,
    incident_id: str = "",
    investigation_id: str | None = None,
    admin_ids: Collection[str] | None = None,
) -> None:
    """Require `actor` to hold one of `roles` (e.g. `"admin"`). Raises 403 on denial."""
    allowed = _normalize_roles(roles)
    norm = _extract_actor(actor)
    permitted = False
    if norm.is_valid_human:
        if "admin" in allowed and is_admin(actor, admin_ids=admin_ids):
            permitted = True
        elif "member" in allowed and (norm.role in ("member", "admin") or is_admin(actor, admin_ids=admin_ids)):
            permitted = True
    if permitted:
        return
    safe_actor = _scrub(norm.primary_id or "anonymous")
    required = ",".join(sorted(allowed))
    record_denial(
        events,
        event_type="access_denied",
        actor=actor,
        action=action,
        incident_id=incident_id,
        investigation_id=investigation_id,
        required_role=required,
        reason="role_denied",
    )
    raise AccessDeniedError(
        f"Action {action!r} requires role {required!r}.",
        action=action,
        actor_id=safe_actor,
        reason="role_denied",
    )


def require_trigger_admin(
    actor: Any,
    action: str,
    *,
    events: Any = None,
    incident_id: str = "",
    investigation_id: str | None = None,
    admin_ids: Collection[str] | None = None,
) -> None:
    """Enforce REQ-ENG-023: trigger register, list, and delete are admin-only."""
    if action not in TRIGGER_ACTIONS:
        raise ValueError(f"unknown trigger action: {action!r}")
    require_role(
        actor,
        "admin",
        action=action,
        events=events,
        incident_id=incident_id,
        investigation_id=investigation_id,
        admin_ids=admin_ids,
    )
