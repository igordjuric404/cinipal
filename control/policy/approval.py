"""Approval authority for proposed actions (M04-07).

The rule is deliberately transport-neutral: Slack, the web app, and API clients all
approve through the same person identity and the same action catalog.  The module
accepts plain mappings as well as the control-plane ``Principal`` and the connector's
``ActorResult`` so unit tests can use fake principals without any network or database.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

DENIAL_NOT_LINKED = "not_linked"
DENIAL_BOT = "bot"
DENIAL_NO_RUN_RIGHT = "no_run_right"
DENIAL_MISSING_ACTION_RIGHTS = "missing_action_rights"
DENIAL_REASONS: frozenset[str] = frozenset({
    DENIAL_NOT_LINKED,
    DENIAL_BOT,
    DENIAL_NO_RUN_RIGHT,
    DENIAL_MISSING_ACTION_RIGHTS,
})

RUN_INVESTIGATIONS = "investigations.run"
WRITE_ACTION_PERMISSION = "actions.policy"
READ_ACTION_PERMISSION = RUN_INVESTIGATIONS
DEFAULT_WRITE_REQUIRED_PERMISSIONS: tuple[str, ...] = (WRITE_ACTION_PERMISSION,)
DEFAULT_READ_REQUIRED_PERMISSIONS: tuple[str, ...] = (READ_ACTION_PERMISSION,)

# Fallback used in the connector image, where the whole control package is not present.
# The control plane itself uses control.authz.permissions_for_role, the canonical matrix.
_FALLBACK_ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "member": frozenset({"investigations.run", "investigations.read_own", "sessions.read", "actions.approve"}),
    "admin": frozenset({
        "investigations.run", "investigations.read_own", "investigations.read_all", "sessions.read",
        "actions.approve", "actions.policy",
    }),
}

_MISSING = object()


@dataclass(frozen=True)
class ApprovalDecision:
    """The result of an approval-authority check."""

    allowed: bool
    reason: str | None = None
    user_id: str | None = None
    required_permissions: tuple[str, ...] = ()
    missing_permissions: tuple[str, ...] = ()


def _value(obj: Any, *names: str, default: Any = None) -> Any:
    """Read the first present key or attribute, including one nested ``user`` level."""
    if obj is None:
        return default
    for name in names:
        if isinstance(obj, Mapping) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    nested = obj.get("user") if isinstance(obj, Mapping) else getattr(obj, "user", None)
    if nested is not None and nested is not obj:
        for name in names:
            if isinstance(nested, Mapping) and name in nested:
                return nested[name]
            if hasattr(nested, name):
                return getattr(nested, name)
    return default


def _value_or_missing(obj: Any, *names: str) -> Any:
    return _value(obj, *names, default=_MISSING)


def _clean_permissions(value: Any) -> tuple[str, ...]:
    if value is None or value is _MISSING:
        return ()
    if isinstance(value, str):
        items = (value,)
    else:
        try:
            items = tuple(value)
        except TypeError:
            items = (value,)
    return tuple(dict.fromkeys(str(item).strip() for item in items if str(item).strip()))


def principal_user_id(principal: Any) -> str | None:
    """The mapped Cinipal user id of a principal, never a Slack display or bot id."""
    value = _value(principal, "user_id", "id")
    cleaned = str(value).strip() if value is not None else ""
    return cleaned or None


def principal_is_bot(principal: Any) -> bool:
    """True for Slack bots and every non-person principal kind."""
    if principal is None:
        return False
    if bool(_value(principal, "is_bot", default=False)):
        return True
    user_id = principal_user_id(principal)
    if user_id == "USLACKBOT":
        return True
    kind = str(_value(principal, "principal_kind", "kind", default="person") or "person").strip().lower()
    return kind not in ("", "person", "user")


def principal_is_linked(principal: Any) -> bool:
    """True when the principal resolves to a person row in the organization."""
    if principal is None or principal_user_id(principal) is None:
        return False
    mapped = _value_or_missing(principal, "mapped")
    if mapped is not _MISSING and not bool(mapped):
        return False
    status = str(_value(principal, "status", default="active") or "active").strip().lower()
    return status == "active"


def _role_permissions(role: str | None) -> frozenset[str]:
    role_norm = (role or "").strip().lower()
    if not role_norm:
        return frozenset()
    try:
        from control.authz import permissions_for_role  # type: ignore

        return frozenset(permissions_for_role(role_norm))
    except Exception:
        return _FALLBACK_ROLE_PERMISSIONS.get(role_norm, frozenset())


def principal_permissions(principal: Any) -> frozenset[str]:
    """The permission set of `principal`, preferring an explicitly resolved set.

    Connector `ActorResult.permissions` is empty when the actor came from the legacy
    no-control fallback, so an empty value falls back to the role matrix. A non-empty
    API response is authoritative and is not re-derived locally.
    """
    raw_explicit = _value_or_missing(principal, "permissions")
    explicit = _clean_permissions(raw_explicit)
    if explicit:
        return frozenset(explicit)
    if raw_explicit is not _MISSING and isinstance(principal, Mapping):
        # In a plain principal mapping an explicit empty list is authoritative. Connector
        # ActorResult also defaults the field to empty for the legacy no-control fallback,
        # so only mappings use this stricter reading.
        return frozenset()
    role = _value(principal, "role")
    return _role_permissions(str(role) if role is not None else None)


def required_permissions_for_kind(kind: Any) -> tuple[str, ...]:
    """The M03-01 default: writes need Admin, reads need Member."""
    raw = kind.value if hasattr(kind, "value") else kind
    normalized = str(raw or "write").strip().lower()
    return DEFAULT_READ_REQUIRED_PERMISSIONS if normalized == "read" else DEFAULT_WRITE_REQUIRED_PERMISSIONS


def _entry_required_permissions(entry: Any) -> tuple[str, ...] | None:
    if entry is None:
        return None
    if isinstance(entry, (list, tuple, set, frozenset)) and not isinstance(entry, str):
        return _clean_permissions(entry)
    explicit = _value_or_missing(entry, "required_permissions")
    if explicit is not _MISSING and explicit is not None:
        return _clean_permissions(explicit)
    metadata = _value(entry, "metadata", default=None)
    if metadata is not None:
        metadata_required = _value_or_missing(metadata, "required_permissions")
        if metadata_required is not _MISSING and metadata_required is not None:
            return _clean_permissions(metadata_required)
    kind = _value_or_missing(entry, "kind", "access", "type")
    if kind is not _MISSING and kind is not None:
        return required_permissions_for_kind(kind)
    return None


def _proposal_action(proposal: Any) -> str:
    if isinstance(proposal, str):
        return proposal.strip()
    action = _value(proposal, "action", "tool_id", "name", default="")
    if not action:
        args = _value(proposal, "args", default=None)
        action = _value(args, "action", "tool_id", "name", default="") if args is not None else ""
    return str(action or "").strip()


def _catalog_entries(catalog: Any) -> list[Any]:
    if catalog is None:
        return []
    if isinstance(catalog, Mapping):
        if "items" in catalog and isinstance(catalog["items"], (list, tuple)):
            return list(catalog["items"])
        return list(catalog.values())
    if isinstance(catalog, (list, tuple, set, frozenset)) and not isinstance(catalog, str):
        return list(catalog)
    return []


def _registry_entry(catalog: Any, proposal: Any) -> Any | None:
    if catalog is None or isinstance(catalog, (Mapping, list, tuple, set, frozenset, str)):
        return None
    action = _proposal_action(proposal)
    tool_id = str(_value(proposal, "tool_id", "id", default="") or "").strip()
    org_id = str(_value(proposal, "org_id", default="") or "").strip() or None
    connection_id = str(_value(proposal, "connection_id", default="") or "").strip() or None

    get = getattr(catalog, "get", None)
    if callable(get):
        for key in (tool_id, action):
            if not key:
                continue
            try:
                row = get(key, org_id=org_id)
            except TypeError:
                row = get(key)
            if row is not None:
                return row

    list_tools = getattr(catalog, "list_tools", None)
    if not callable(list_tools):
        return None
    try:
        rows = list_tools(org_id) if org_id else list_tools()
    except TypeError:
        rows = list_tools()
    wanted = {key for key in (tool_id, action) if key}
    for row in rows:
        row_id = str(_value(row, "id", default="") or "")
        row_name = str(_value(row, "name", default="") or "")
        row_connection = str(_value(row, "connection_id", default="") or "")
        if wanted & {row_id, row_name} and (connection_id is None or row_connection == connection_id):
            return row
    return None


def _mapping_entry(catalog: Mapping, proposal: Any) -> Any | None:
    action = _proposal_action(proposal)
    tool_id = str(_value(proposal, "tool_id", "id", default="") or "").strip()
    for key in (tool_id, action):
        if key and key in catalog:
            return catalog[key]
    entries = _catalog_entries(catalog)
    wanted = {key for key in (tool_id, action) if key}
    for entry in entries:
        entry_id = str(_value(entry, "id", "tool_id", default="") or "")
        entry_name = str(_value(entry, "name", "action", default="") or "")
        if wanted & {entry_id, entry_name}:
            return entry
    # A single-entry mapping is convenient in unit tests: {"required_permissions": [...]}.
    if not entries and _value_or_missing(catalog, "required_permissions") is not _MISSING:
        return catalog
    return None


def required_permissions_for_action(proposal: Any, catalog: Any = None) -> tuple[str, ...]:
    """Look up the rights `proposal`'s action declares in the action catalog.

    Explicit catalog metadata wins. Without metadata the M03-01 classification supplies
    the default: read actions require `investigations.run`; write (and unknown, fail-closed)
    actions require `actions.policy`.
    """
    entry = None
    if isinstance(catalog, Mapping):
        entry = _mapping_entry(catalog, proposal)
    elif catalog is not None and not isinstance(catalog, (list, tuple, set, frozenset, str)):
        entry = _registry_entry(catalog, proposal)
    elif catalog is not None:
        wanted = _proposal_action(proposal)
        for item in _catalog_entries(catalog):
            if wanted and wanted in {
                str(_value(item, "id", "tool_id", default="") or ""),
                str(_value(item, "name", "action", default="") or ""),
            }:
                entry = item
                break
    required = _entry_required_permissions(entry)
    if required is not None:
        return required

    proposal_required = _value_or_missing(proposal, "required_permissions")
    if proposal_required is not _MISSING and proposal_required is not None:
        return _clean_permissions(proposal_required)
    kind = _value_or_missing(proposal, "kind", "access", "type")
    if kind is not _MISSING and kind is not None:
        return required_permissions_for_kind(kind)
    return DEFAULT_WRITE_REQUIRED_PERMISSIONS


def missing_required_permissions(principal: Any, proposal: Any, catalog: Any = None) -> tuple[str, ...]:
    """Action-specific permissions absent from the principal's set."""
    held = principal_permissions(principal)
    return tuple(perm for perm in required_permissions_for_action(proposal, catalog) if perm not in held)


def evaluate_approval(principal: Any, proposal: Any, catalog: Any = None) -> ApprovalDecision:
    """Evaluate the three M04-07 approval rules and return the canonical denial reason."""
    required = required_permissions_for_action(proposal, catalog)
    user_id = principal_user_id(principal)
    if principal is not None and principal_is_bot(principal):
        return ApprovalDecision(False, DENIAL_BOT, user_id, required, required)
    principal_org = str(_value(principal, "org_id", default="") or "").strip()
    proposal_org = str(_value(proposal, "org_id", default="") or "").strip()
    wrong_org = bool(principal_org and proposal_org and principal_org != proposal_org)
    if wrong_org or not principal_is_linked(principal):
        return ApprovalDecision(False, DENIAL_NOT_LINKED, user_id, required, required)
    held = principal_permissions(principal)
    if RUN_INVESTIGATIONS not in held:
        return ApprovalDecision(False, DENIAL_NO_RUN_RIGHT, user_id, required, required)
    missing = tuple(perm for perm in required if perm not in held)
    if missing:
        return ApprovalDecision(False, DENIAL_MISSING_ACTION_RIGHTS, user_id, required, missing)
    return ApprovalDecision(True, None, user_id, required, ())


def approval_denial_reason(principal: Any, proposal: Any, catalog: Any = None) -> str | None:
    """The canonical denial reason, or None when the principal may approve."""
    return evaluate_approval(principal, proposal, catalog).reason


def can_approve(principal: Any, proposal: Any, catalog: Any = None) -> bool:
    """True only when a linked person can run investigations and holds the action's rights."""
    return evaluate_approval(principal, proposal, catalog).allowed
