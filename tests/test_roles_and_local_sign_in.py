"""M04-02 unit tests: role matrix, route-table permission check, argon2id, lockout, org scoping, bootstrap CLI."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import Depends, FastAPI

from control.app import create_app
from control.authz import (
    ROLE_PERMISSIONS,
    ROLE_RANK,
    check_route_permissions,
    has_permission,
    permissions_for_role,
    require,
)
from control.cli import BootstrapError, bootstrap_admin, main as cli_main
from control.passwords import hash_password, verify_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore

OTHER_ORG_ID = "00000000-0000-4000-8000-000000000002"


def test_role_rank_admin_includes_every_member_permission():
    assert ROLE_RANK == {"member": 1, "admin": 2}
    member_perms = set(permissions_for_role("member"))
    admin_perms = set(permissions_for_role("admin"))
    assert member_perms < admin_perms
    assert admin_perms == set(ROLE_PERMISSIONS)
    assert not has_permission("member", "actions.policy")
    assert not has_permission("member", "events.read")
    assert has_permission("member", "sessions.read")
    assert has_permission("member", "knowledge.read")
    assert has_permission("admin", "actions.policy")
    assert has_permission("admin", "events.read")
    assert not has_permission(None, "sessions.read")
    assert not has_permission("unknown", "sessions.read")


def test_require_rejects_unknown_permission():
    with pytest.raises(ValueError, match="unknown permission"):
        require("nonexistent.permission")


def test_route_table_permission_check_flags_unknown_and_unguarded_routes(tmp_path):
    app = create_app(Settings(web_dist=tmp_path), MemoryAuthStore(), DEFAULT_ORG_ID)
    assert check_route_permissions(app) == []

    # A route declaring a permission not in ROLE_PERMISSIONS fails the check.
    bad_app = FastAPI()

    def _bogus_guard():
        return None

    _bogus_guard.required_permission = "invented.perm"

    @bad_app.get("/api/v1/custom", dependencies=[Depends(_bogus_guard)])
    def _custom():
        return {}

    errors = check_route_permissions(bad_app)
    assert any("unknown permission 'invented.perm'" in err for err in errors)

    # Guarded prefixes without a sufficient permission fail the check.
    missing_app = FastAPI()

    @missing_app.get("/api/v1/sessions")
    def _sessions():
        return {}

    @missing_app.get("/api/v1/knowledge/files")
    def _knowledge():
        return {}

    @missing_app.get("/events", dependencies=[Depends(require("sessions.read"))])
    def _events():
        return {}

    prefix_errors = check_route_permissions(missing_app)
    assert len(prefix_errors) == 3
    assert any("/api/v1/sessions" in err for err in prefix_errors)
    assert any("/api/v1/knowledge/files" in err for err in prefix_errors)
    assert any("/events" in err for err in prefix_errors)

    # Properly guarded prefixes pass.
    good_app = FastAPI()

    @good_app.get("/api/v1/sessions", dependencies=[Depends(require("sessions.read"))])
    def _good_sessions():
        return {}

    @good_app.get("/api/v1/knowledge/files", dependencies=[Depends(require("knowledge.read"))])
    def _good_knowledge():
        return {}

    @good_app.get("/api/v1/events", dependencies=[Depends(require("events.read"))])
    def _good_events():
        return {}

    assert check_route_permissions(good_app) == []


def test_argon2id_password_round_trip():
    digest = hash_password("correct-horse-battery")
    assert digest.startswith("$argon2id$")
    assert "correct-horse-battery" not in digest
    assert verify_password(digest, "correct-horse-battery") is True
    assert verify_password(digest, "wrong-password") is False
    assert verify_password("not-a-valid-hash", "anything") is False


def test_lockout_counter_locks_after_10_failures_for_15_minutes():
    store = MemoryAuthStore()
    t0 = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    window = timedelta(minutes=15)

    for i in range(9):
        store.record_local_login_attempt(DEFAULT_ORG_ID, "ada@example.test", t0 + timedelta(seconds=i), succeeded=False)
    assert store.local_login_lockout_remaining(DEFAULT_ORG_ID, "ada@example.test", t0 + timedelta(seconds=9),
                                               window, 10) == 0.0

    store.record_local_login_attempt(DEFAULT_ORG_ID, "ada@example.test", t0 + timedelta(seconds=10), succeeded=False)
    remaining = store.local_login_lockout_remaining(DEFAULT_ORG_ID, "ada@example.test", t0 + timedelta(seconds=10),
                                                    window, 10)
    assert 880 <= remaining <= 900

    # Other org is unaffected.
    assert store.local_login_lockout_remaining(OTHER_ORG_ID, "ada@example.test", t0 + timedelta(seconds=10),
                                               window, 10) == 0.0

    # Still locked at 14 minutes 59 seconds; unlocked at 15 minutes 1 second.
    assert store.local_login_lockout_remaining(DEFAULT_ORG_ID, "ada@example.test",
                                               t0 + timedelta(minutes=14, seconds=59), window, 10) > 0
    assert store.local_login_lockout_remaining(DEFAULT_ORG_ID, "ada@example.test",
                                               t0 + timedelta(minutes=15, seconds=1), window, 10) == 0.0


def test_org_isolation_across_users_roles_and_orgs():
    store = MemoryAuthStore()
    store.upsert_org(OTHER_ORG_ID, "other")
    u_default = store.create_local_user(DEFAULT_ORG_ID, "alice@example.test", hash_password("secret-1234"),
                                        role="admin")
    assert u_default.org_id == DEFAULT_ORG_ID
    assert store.get_org(DEFAULT_ORG_ID).org_id == DEFAULT_ORG_ID
    assert store.get_user(OTHER_ORG_ID, u_default.id) is None
    assert store.get_user_by_email(OTHER_ORG_ID, "alice@example.test") is None
    assert store.list_users(OTHER_ORG_ID) == []
    assert store.list_users(OTHER_ORG_ID, role="admin") == []
    assert store.set_user_role(OTHER_ORG_ID, u_default.id, "member") is None
    assert store.set_user_status(OTHER_ORG_ID, u_default.id, "disabled") is None


def test_bootstrap_admin_creates_one_and_refuses_second_without_force(capsys):
    store = MemoryAuthStore()
    first = bootstrap_admin(store, DEFAULT_ORG_ID, "admin@example.test", "super-secret-pass")
    assert first.role == "admin"
    assert first.org_id == DEFAULT_ORG_ID
    assert first.password_hash.startswith("$argon2id$")

    with pytest.raises(BootstrapError, match="--force"):
        bootstrap_admin(store, DEFAULT_ORG_ID, "second@example.test", "another-secret-pass")
    assert len(store.list_users(DEFAULT_ORG_ID, role="admin")) == 1

    # CLI refuses without --force and succeeds with --force.
    rc = cli_main(["admin", "create", "--email", "second@example.test", "--password", "another-secret-pass"],
                  store=store)
    assert rc == 1
    assert "--force" in capsys.readouterr().err

    rc = cli_main(
        ["admin", "create", "--email", "second@example.test", "--password", "another-secret-pass", "--force"],
        store=store,
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "second@example.test" in out
    assert "another-secret-pass" not in out
    assert len(store.list_users(DEFAULT_ORG_ID, role="admin")) == 2
