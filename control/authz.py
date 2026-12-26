"""Organization role matrix, role gates, and policy strictness helpers (M04-02, M12-02).

ROLE_PERMISSIONS is the single source of truth mapping each permission name to the
minimum role required. Admin inherits every Member permission through ROLE_RANK.
"""

from collections.abc import Callable, Collection
from typing import Any

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute, iter_route_contexts

from api.errors import ApiError, ErrorCode

from .security import SESSION_COOKIE
from .store import User

PRINCIPAL_KIND_PERSON = "person"
VALID_PRINCIPAL_KINDS: frozenset[str] = frozenset({PRINCIPAL_KIND_PERSON})

ROLE_RANK: dict[str, int] = {
    "member": 1,
    "admin": 2,
}

# Policy/task tool permission strictness order (REQ-WF-081): higher number is stricter.
POLICY_STRICTNESS: dict[str, int] = {
    "always_allow": 1,
    "needs_approval": 2,
    "blocked": 3,
}

ROLE_PERMISSIONS: dict[str, str] = {
    "investigations.run": "member",
    "investigations.read_own": "member",
    "investigations.read_all": "admin",
    "sessions.read": "member",
    "knowledge.read": "member",
    "knowledge.write": "member",
    "events.read": "admin",
    "actions.approve": "member",
    "actions.policy": "admin",
    "connections.manage": "admin",
    "keys.manage_own": "member",
    "service_accounts.manage": "admin",
    "triggers.manage": "admin",
    "analytics.read": "admin",
    "limits.manage": "admin",
    "users.manage": "admin",
}

# Minimum permission required for API path prefixes (REQ-GOV-211, REQ-WF-117).
ROUTE_PREFIX_PERMISSIONS: tuple[tuple[str, str], ...] = (
    ("/api/v1/sessions", "sessions.read"),
    ("/api/v1/knowledge", "knowledge.read"),
    ("/knowledge", "knowledge.read"),
    ("/api/v1/events", "events.read"),
    ("/api/v1/audit", "events.read"),
    ("/events", "events.read"),
    ("/api/v1/approvals", "actions.approve"),
    ("/api/v1/tools", "investigations.read_own"),
    ("/api/v1/investigations", "investigations.run"),
    ("/api/v1/actions", "actions.policy"),
    ("/api/v1/activity", "actions.policy"),
    ("/api/v1/activity.csv", "actions.policy"),
    ("/admin/activity", "actions.policy"),
    ("/admin/activity.csv", "actions.policy"),
    ("/api/v1/connections", "connections.manage"),
    ("/api/v1/alert-connections", "connections.manage"),
    ("/api/v1/alert-filters", "connections.manage"),
    ("/api/v1/keys", "keys.manage_own"),
    ("/service-accounts", "service_accounts.manage"),
    ("/api/v1/triggers", "triggers.manage"),
    ("/api/v1/analytics", "analytics.read"),
    ("/admin/analytics", "analytics.read"),
    ("/admin/usage", "analytics.read"),
    ("/admin/limits", "limits.manage"),
    ("/settings/usage", "limits.manage"),
    ("/api/v1/settings/usage", "limits.manage"),
    ("/api/v1/users", "users.manage"),
    ("/connections", "connections.manage"),
)


def has_permission(role: str | None, permission: str) -> bool:
    """Return True when `role` meets or exceeds the minimum role for `permission`."""
    min_role = ROLE_PERMISSIONS[permission]
    return ROLE_RANK.get(role or "", 0) >= ROLE_RANK[min_role]


def permissions_for_role(role: str | None) -> list[str]:
    """Return all permission names granted to `role`, in canonical order."""
    return [perm for perm in ROLE_PERMISSIONS if has_permission(role, perm)]


def _normalize_roles(roles: str | Collection[str]) -> frozenset[str]:
    raw = (roles,) if isinstance(roles, str) else tuple(roles)
    if not raw:
        raise ValueError("roles must not be empty")
    normalized: set[str] = set()
    for role in raw:
        name = (role or "").strip().lower()
        if name not in ROLE_RANK:
            raise ValueError(f"unknown role: {role!r}")
        normalized.add(name)
    return frozenset(normalized)


def require_role(principal: Any, roles: str | Collection[str]) -> Any:
    """Enforce that `principal` is an active person principal holding one of `roles`.

    Raises 401 when `principal` is None and 403 when principal kind, status, or role is disallowed.
    """
    allowed = _normalize_roles(roles)
    if principal is None:
        raise ApiError(ErrorCode.unauthenticated, "Sign in to continue.")
    kind = getattr(principal, "kind", PRINCIPAL_KIND_PERSON)
    if kind not in VALID_PRINCIPAL_KINDS:
        raise ApiError(ErrorCode.permission_denied, "Only a person principal can perform this action.")
    user = getattr(principal, "user", principal)
    if getattr(user, "status", "active") != "active":
        raise ApiError(ErrorCode.permission_denied, "This account is disabled.")
    role = (getattr(principal, "role", None) or getattr(user, "role", None) or "").strip().lower()
    if role not in allowed:
        raise ApiError(ErrorCode.permission_denied, "You do not have permission to perform this action.")
    return principal


def is_less_strict(old: str, new: str) -> bool:
    """Return True when changing a task or policy level from `old` to `new` loosens restrictions (REQ-WF-081)."""
    old_norm = (old or "").strip().lower()
    new_norm = (new or "").strip().lower()
    if old_norm not in POLICY_STRICTNESS:
        raise ValueError(f"unknown policy level: {old!r}")
    if new_norm not in POLICY_STRICTNESS:
        raise ValueError(f"unknown policy level: {new!r}")
    return POLICY_STRICTNESS[new_norm] < POLICY_STRICTNESS[old_norm]


def require_strictness_change(principal: Any, old: str, new: str) -> Any:
    """Enforce REQ-WF-081: only an organization Admin can make a task or policy level less strict."""
    require_role(principal, ("admin", "member"))
    if is_less_strict(old, new):
        require_role(principal, ("admin",))
    return principal


def _resolve_principal(request: Request) -> Any:
    principal = getattr(request.state, "principal", None)
    if principal is not None:
        return principal
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    return found[1] if found else None


def _resolve_user(request: Request) -> User | None:
    principal = _resolve_principal(request)
    if principal is None:
        return None
    user = getattr(principal, "user", principal)
    return user if isinstance(user, User) else None


def require(permission: str) -> Callable[[Request], User]:
    """FastAPI dependency enforcing `permission`. Returns 401 if unauthenticated, 403 if role is too low."""
    if permission not in ROLE_PERMISSIONS:
        raise ValueError(f"unknown permission: {permission!r}")
    min_rank = ROLE_RANK[ROLE_PERMISSIONS[permission]]
    allowed_roles = tuple(role for role, rank in ROLE_RANK.items() if rank >= min_rank)

    def _check(request: Request) -> User:
        principal = _resolve_principal(request)
        checked = require_role(principal, allowed_roles)
        user = getattr(checked, "user", checked)
        if not isinstance(user, User):
            raise ApiError(ErrorCode.unauthenticated, "Sign in to continue.")
        return user

    _check.required_permission = permission  # type: ignore[attr-defined]
    return _check


def _collect_permissions(dependant) -> list[str]:
    found: list[str] = []
    if dependant is None:
        return found
    perm = getattr(dependant.call, "required_permission", None)
    if perm is not None:
        found.append(perm)
    for sub in getattr(dependant, "dependencies", ()) or ():
        found.extend(_collect_permissions(sub))
    return found


def _matches_prefix(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


_KNOWLEDGE_PREFIXES = ("/api/v1/knowledge", "/knowledge")
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def check_route_permissions(app: FastAPI) -> list[str]:
    """Verify every route's declared permissions exist in ROLE_PERMISSIONS and guarded prefixes declare one."""
    errors: list[str] = []
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute):
            continue
        perms = _collect_permissions(route.dependant)
        for perm in perms:
            if perm not in ROLE_PERMISSIONS:
                errors.append(f"route {route.path!r} uses unknown permission {perm!r}")
        if (
            any(_matches_prefix(route.path, prefix) for prefix in _KNOWLEDGE_PREFIXES)
            and set(route.methods) - _SAFE_METHODS
            and "knowledge.write" not in perms
        ):
            errors.append(f"route {route.path!r} writes knowledge and must declare 'knowledge.write'")
        for prefix, min_perm in ROUTE_PREFIX_PERMISSIONS:
            if not _matches_prefix(route.path, prefix):
                continue
            min_rank = ROLE_RANK[ROLE_PERMISSIONS[min_perm]]
            valid_ranks = [ROLE_RANK[ROLE_PERMISSIONS[p]] for p in perms if p in ROLE_PERMISSIONS]
            if not valid_ranks or max(valid_ranks) < min_rank:
                errors.append(
                    f"route {route.path!r} must declare a permission of at least {ROLE_PERMISSIONS[min_perm]!r} "
                    f"({min_perm})"
                )
    return errors
