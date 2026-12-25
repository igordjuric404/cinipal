"""Organization role matrix and FastAPI permission guard (M04-02).

ROLE_PERMISSIONS is the single source of truth mapping each permission name to the
minimum role required. Admin inherits every Member permission through ROLE_RANK.
"""

from collections.abc import Callable

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute

from api.errors import ApiError, ErrorCode

from .security import SESSION_COOKIE
from .store import User

ROLE_RANK: dict[str, int] = {
    "member": 1,
    "admin": 2,
}

ROLE_PERMISSIONS: dict[str, str] = {
    "investigations.run": "member",
    "investigations.read_own": "member",
    "investigations.read_all": "admin",
    "sessions.read": "member",
    "knowledge.read": "member",
    "knowledge.write": "member",
    "events.read": "admin",
    "actions.policy": "admin",
    "connections.manage": "admin",
    "keys.manage_own": "member",
}

# Minimum permission required for API path prefixes (REQ-GOV-211).
ROUTE_PREFIX_PERMISSIONS: tuple[tuple[str, str], ...] = (
    ("/api/v1/sessions", "sessions.read"),
    ("/api/v1/knowledge", "knowledge.read"),
    ("/api/v1/events", "events.read"),
    ("/events", "events.read"),
    ("/api/v1/actions", "actions.policy"),
    ("/api/v1/keys", "keys.manage_own"),
)


def has_permission(role: str | None, permission: str) -> bool:
    """Return True when `role` meets or exceeds the minimum role for `permission`."""
    min_role = ROLE_PERMISSIONS[permission]
    return ROLE_RANK.get(role or "", 0) >= ROLE_RANK[min_role]


def permissions_for_role(role: str | None) -> list[str]:
    """Return all permission names granted to `role`, in canonical order."""
    return [perm for perm in ROLE_PERMISSIONS if has_permission(role, perm)]


def _resolve_user(request: Request) -> User | None:
    principal = getattr(request.state, "principal", None)
    if principal is not None:
        user = getattr(principal, "user", principal)
        if isinstance(user, User):
            return user
    found = request.app.state.sessions.current(request.cookies.get(SESSION_COOKIE))
    return found[1] if found else None


def require(permission: str) -> Callable[[Request], User]:
    """FastAPI dependency enforcing `permission`. Returns 401 if unauthenticated, 403 if role is too low."""
    if permission not in ROLE_PERMISSIONS:
        raise ValueError(f"unknown permission: {permission!r}")

    def _check(request: Request) -> User:
        user = _resolve_user(request)
        if user is None:
            raise ApiError(ErrorCode.unauthenticated, "Sign in to continue.")
        if not has_permission(user.role, permission):
            raise ApiError(ErrorCode.permission_denied, "You do not have permission to perform this action.")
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


def check_route_permissions(app: FastAPI) -> list[str]:
    """Verify every route's declared permissions exist in ROLE_PERMISSIONS and guarded prefixes declare one."""
    errors: list[str] = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        perms = _collect_permissions(route.dependant)
        for perm in perms:
            if perm not in ROLE_PERMISSIONS:
                errors.append(f"route {route.path!r} uses unknown permission {perm!r}")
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
