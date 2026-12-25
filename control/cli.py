"""First-run admin bootstrap CLI (`cinipal admin create`, M04-02)."""

import argparse
import getpass
import os
import sys

from .passwords import hash_password
from .store import DEFAULT_ORG_ID, AuthStore, User

MIN_PASSWORD_LEN = 8


class BootstrapError(Exception):
    """Raised when admin bootstrap cannot proceed."""


def bootstrap_admin(
    store: AuthStore,
    org_id: str,
    email: str,
    password: str,
    *,
    force: bool = False,
    enable_local_sign_in: bool = False,
) -> User:
    """Create the initial Admin user for `org_id`. Refuses a second run unless `force=True`."""
    clean_email = email.strip()
    if not clean_email or "@" not in clean_email or any(ch.isspace() for ch in clean_email):
        raise BootstrapError("A valid email address is required.")
    if len(password) < MIN_PASSWORD_LEN:
        raise BootstrapError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")
    if store.get_org(org_id) is None:
        raise BootstrapError(f"Organization {org_id!r} does not exist.")
    existing_admins = store.list_users(org_id, role="admin")
    if existing_admins and not force:
        raise BootstrapError("An admin already exists for this organization. Pass --force to create another.")
    try:
        user = store.create_local_user(org_id, clean_email, hash_password(password), role="admin", status="active")
    except Exception as exc:
        raise BootstrapError(f"Could not create admin user: {exc}") from exc
    if enable_local_sign_in:
        store.set_org_sign_in(org_id, local_sign_in_enabled=True)
    return user


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cinipal", description="Cinipal control-plane administration CLI.")
    sub = parser.add_subparsers(dest="group", required=True)
    admin_parser = sub.add_parser("admin", help="Manage organization administrators.")
    admin_sub = admin_parser.add_subparsers(dest="command", required=True)
    create = admin_sub.add_parser("create", help="Create the initial Admin user for an organization.")
    create.add_argument("--email", required=True, help="Admin email address.")
    create.add_argument("--password", default=None, help="Admin password (or set CINIPAL_ADMIN_PASSWORD).")
    create.add_argument("--org-id", default=DEFAULT_ORG_ID, help="Target organization UUID (default: default org).")
    create.add_argument("--force", action="store_true", help="Allow creating another Admin when one already exists.")
    create.add_argument("--enable-local-sign-in", action="store_true",
                        help="Also enable local email/password sign-in on the organization.")
    return parser


def _default_store() -> AuthStore:
    from app.store import PostgresStore, database_url_from_env, migrate

    from .store import PostgresAuthStore

    database_url = database_url_from_env()
    migrate.apply_migrations(database_url)
    return PostgresAuthStore(PostgresStore(database_url))


def main(argv: list[str] | None = None, *, store: AuthStore | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.group == "admin" and args.command == "create":
        password = args.password if args.password is not None else os.environ.get("CINIPAL_ADMIN_PASSWORD")
        if password is None:
            if sys.stdin.isatty():
                password = getpass.getpass("Admin password: ")
            else:
                print("error: provide --password or CINIPAL_ADMIN_PASSWORD", file=sys.stderr)
                return 2
        auth_store = store if store is not None else _default_store()
        try:
            user = bootstrap_admin(
                auth_store,
                args.org_id,
                args.email,
                password,
                force=args.force,
                enable_local_sign_in=args.enable_local_sign_in,
            )
        except BootstrapError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"Created admin {user.email} (id={user.id}, org_id={user.org_id})")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
