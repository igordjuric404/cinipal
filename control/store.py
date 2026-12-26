"""Orgs, users, web sessions, OIDC login state, local login attempts, API keys, API sessions, and investigations (0401-0404).

Session tokens arrive here already hashed. Password hashes are Argon2id strings.
PostgresAuthStore is the real store; MemoryAuthStore has the same behaviour for tests.
"""

import threading
import uuid
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.store import MemoryStore, PostgresStore

from .service_account_store import MemoryServiceAccountStore, PostgresServiceAccountStore, ServiceAccountStore

DEFAULT_ORG_ID = "00000000-0000-4000-8000-000000000001"
VALID_ROLES = frozenset({"admin", "member"})
VALID_STATUSES = frozenset({"active", "disabled"})
VALID_KEY_KINDS = frozenset({"personal", "mcp"})
VALID_LINKED_BY = frozenset({"email_match", "explicit_link", "admin"})


@dataclass(frozen=True)
class Org:
    id: str
    org_id: str
    name: str
    local_sign_in_enabled: bool = False
    oidc_enabled: bool = True
    slack_allowed_email_domains: tuple[str, ...] = ()
    timezone: str = "UTC"
    block_manual_work: bool = False
    cap_notify_channel: str | None = None
    cap_thresholds: tuple[int, ...] = (80, 100)
    created_at: datetime | None = None


@dataclass(frozen=True)
class SlackIdentity:
    org_id: str
    slack_team_id: str
    slack_user_id: str
    user_id: str
    linked_by: str
    linked_at: datetime
    verified_email: str | None = None
    slack_confirmed_at: datetime | None = None


@dataclass(frozen=True)
class SlackLinkCode:
    code_hash: str
    org_id: str
    user_id: str
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None = None


@dataclass(frozen=True)
class LoginState:
    state: str
    org_id: str
    nonce: str
    code_verifier: str
    browser_hash: str
    return_to: str
    expires_at: datetime


@dataclass(frozen=True)
class User:
    id: str
    org_id: str
    email: str
    oidc_issuer: str | None
    oidc_subject: str | None
    status: str = "active"
    role: str = "member"
    password_hash: str | None = None
    last_sign_in_at: datetime | None = None
    slack_email_link_disabled: bool = False
    display_timezone: str = "UTC"
    display_hour24: bool = True


@dataclass(frozen=True)
class WebSession:
    id: str
    org_id: str
    user_id: str
    token_hash: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    refresh_token_enc: bytes | None = None
    refresh_due_at: datetime | None = None
    auth_method: str = "oidc"


@dataclass(frozen=True)
class LoginAttempt:
    org_id: str
    email_norm: str
    attempted_at: datetime
    succeeded: bool


@dataclass(frozen=True)
class ApiKey:
    id: str
    org_id: str
    kind: str
    owner_user_id: str
    prefix: str
    key_hash: str
    created_by: str
    created_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    revoked_by: str | None = None


@dataclass(frozen=True)
class ApiSession:
    id: str
    org_id: str
    investigation_id: str
    api_version: str = "v1"
    status: str = "running"
    created_by_user_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class InvestigationRecord:
    id: str
    org_id: str
    owner_id: str | None = None
    status: str = "open"
    slack_channel_id: str | None = None
    thread_ts: str | None = None
    alert_record_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None
    origin: str = "slack"
    starter_id: str | None = None
    name: str = ""
    started_at: datetime | None = None
    trigger_class: str = "auto"
    trigger_source: str = "alert"


class AuthStore(Protocol):
    db: MemoryStore | PostgresStore
    @property
    def service_accounts(self) -> ServiceAccountStore: ...

    def get_org(self, org_id: str) -> Org | None: ...

    def upsert_org(self, org_id: str, name: str, *, local_sign_in_enabled: bool = False,
                   oidc_enabled: bool = True) -> Org: ...

    def set_org_sign_in(self, org_id: str, *, local_sign_in_enabled: bool | None = None,
                        oidc_enabled: bool | None = None) -> Org | None: ...

    def set_org_slack_email_domains(self, org_id: str, domains: Sequence[str]) -> Org | None: ...

    def set_org_timezone(self, org_id: str, tz_name: str) -> Org | None: ...

    def set_org_cap_settings(
        self,
        org_id: str,
        *,
        block_manual_work: bool | None = None,
        cap_notify_channel: object = ...,
        cap_thresholds: Sequence[int] | None = None,
    ) -> Org | None: ...

    def get_slack_identity(self, org_id: str, slack_team_id: str, slack_user_id: str) -> SlackIdentity | None: ...

    def slack_transaction(self, org_id: str): ...

    def unlink_slack(self, org_id: str, user_id: str) -> int: ...

    def set_display_preferences(self, org_id: str, user_id: str, timezone: str, hour24: bool) -> None: ...

    def list_slack_identities_for_user(self, org_id: str, user_id: str) -> list[SlackIdentity]: ...

    def upsert_slack_identity(self, row: SlackIdentity) -> SlackIdentity: ...

    def create_slack_link_code(self, row: SlackLinkCode, now: datetime) -> None: ...

    def consume_slack_link_code(self, org_id: str, code_hash: str, now: datetime) -> SlackLinkCode | None: ...

    def add_login_state(self, row: LoginState, now: datetime) -> None:
        """Save a login and drop expired ones."""

    def take_login_state(self, state: str, browser_hash: str, now: datetime) -> LoginState | None:
        """Delete and return a live login begun by this browser, so a state works once."""

    def upsert_oidc_user(self, org_id: str, issuer: str, subject: str, email: str) -> User: ...

    def get_oidc_user(self, org_id: str, issuer: str, subject: str) -> User | None: ...

    def get_user(self, org_id: str, user_id: str) -> User | None: ...

    def get_user_by_email(self, org_id: str, email: str) -> User | None: ...

    def list_users(self, org_id: str, *, role: str | None = None) -> list[User]: ...

    def create_local_user(self, org_id: str, email: str, password_hash: str, *,
                          role: str = "member", status: str = "active") -> User: ...

    def set_last_sign_in(self, org_id: str, user_id: str, now: datetime) -> None: ...

    def set_user_status(self, org_id: str, user_id: str, status: str) -> User | None: ...

    def set_user_role(self, org_id: str, user_id: str, role: str) -> User | None: ...

    def record_local_login_attempt(self, org_id: str, email_norm: str, now: datetime, *, succeeded: bool) -> None: ...

    def local_login_lockout_remaining(self, org_id: str, email_norm: str, now: datetime,
                                      window: timedelta, max_failures: int) -> float: ...

    def add_session(self, row: WebSession) -> None: ...

    def touch_session(self, token_hash: str, now: datetime, ttl: timedelta,
                      max_age: timedelta) -> tuple[WebSession, User] | None:
        """Return a live session of an active user and move its idle deadline."""

    def revoke_session(self, org_id: str, session_id: str, now: datetime) -> None: ...

    def claim_due_refreshes(self, now: datetime, lease: timedelta) -> list[WebSession]:
        """Live sessions whose provider token must be refreshed, postponed by `lease` for other callers."""

    def save_refresh(self, org_id: str, session_id: str, refresh_token_enc: bytes, due_at: datetime) -> None: ...

    def add_api_key(self, row: ApiKey) -> ApiKey: ...

    def get_api_key(self, org_id: str, key_id: str) -> ApiKey | None: ...

    def list_api_keys(self, org_id: str, owner_user_id: str) -> list[ApiKey]: ...

    def touch_api_key(self, org_id: str, key_hash: str, now: datetime) -> tuple[ApiKey, User] | None:
        """Return a live API key and its active owner in `org_id`, updating `last_used_at`."""

    def revoke_api_key(self, org_id: str, key_id: str, revoked_by: str, now: datetime) -> ApiKey | None: ...

    def add_api_session(self, row: ApiSession) -> ApiSession: ...

    def record_session_view(self, org_id: str, session_id: str, user_id: str, viewed_at: datetime) -> bool:
        """Record a user's first view of a session; returns True on first view, False if already recorded."""

    def list_api_sessions(
        self,
        org_id: str,
        *,
        api_version: str = "v1",
        scope: str = "all",
        user_id: str | None = None,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[ApiSession], tuple[datetime, str] | None]: ...

    def add_investigation(self, row: InvestigationRecord) -> InvestigationRecord: ...

    def list_investigations(
        self,
        org_id: str,
        *,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[InvestigationRecord], tuple[datetime, str] | None]: ...


class MemoryAuthStore:
    def __init__(self) -> None:
        self.service_accounts = MemoryServiceAccountStore()
        self.lock = threading.RLock()
        self.db = MemoryStore()
        self.orgs: dict[str, Org] = {
            DEFAULT_ORG_ID: Org(id=DEFAULT_ORG_ID, org_id=DEFAULT_ORG_ID, name="default",
                                local_sign_in_enabled=False, oidc_enabled=True, timezone="UTC"),
        }
        self.logins: dict[str, LoginState] = {}
        self.users: dict[str, User] = {}
        self.sessions: dict[str, WebSession] = {}
        self.login_attempts: list[LoginAttempt] = []
        self.api_keys: dict[str, ApiKey] = {}
        self.slack_identities: dict[tuple[str, str, str], SlackIdentity] = {}
        self.slack_link_codes: dict[str, SlackLinkCode] = {}
        self.api_sessions: dict[str, ApiSession] = {}
        self.session_views: dict[tuple[str, str, str], datetime] = {}
        self.investigations: dict[str, InvestigationRecord] = {}

    def get_org(self, org_id: str) -> Org | None:
        with self.lock:
            return self.orgs.get(org_id)

    def upsert_org(self, org_id: str, name: str, *, local_sign_in_enabled: bool = False,
                   oidc_enabled: bool = True, timezone_name: str = "UTC") -> Org:
        with self.lock:
            existing = self.orgs.get(org_id)
            tz = existing.timezone if existing and timezone_name == "UTC" else timezone_name
            org = Org(id=org_id, org_id=org_id, name=name,
                      local_sign_in_enabled=local_sign_in_enabled, oidc_enabled=oidc_enabled,
                      timezone=tz)
            self.orgs[org_id] = org
            with self.db.db.lock:
                self.db.db.orgs[org_id] = {
                    "id": org_id,
                    "org_id": org_id,
                    "name": name,
                    "timezone": tz,
                    "created_at": datetime.now(timezone.utc),
                }
            return org

    def set_org_sign_in(self, org_id: str, *, local_sign_in_enabled: bool | None = None,
                        oidc_enabled: bool | None = None) -> Org | None:
        with self.lock:
            org = self.orgs.get(org_id)
            if not org:
                return None
            if local_sign_in_enabled is not None:
                org = replace(org, local_sign_in_enabled=local_sign_in_enabled)
            if oidc_enabled is not None:
                org = replace(org, oidc_enabled=oidc_enabled)
            self.orgs[org_id] = org
            return org

    def set_org_slack_email_domains(self, org_id: str, domains: Sequence[str]) -> Org | None:
        norm = tuple(sorted({d.strip().lower().lstrip("@") for d in domains if d.strip()}))
        with self.lock:
            org = self.orgs.get(org_id)
            if not org:
                return None
            org = replace(org, slack_allowed_email_domains=norm)
            self.orgs[org_id] = org
            return org

    def set_org_timezone(self, org_id: str, tz_name: str) -> Org | None:
        with self.lock:
            org = self.orgs.get(org_id)
            if not org:
                return None
            org = replace(org, timezone=tz_name)
            self.orgs[org_id] = org
            with self.db.db.lock:
                db_org = self.db.db.orgs.get(org_id)
                if db_org is not None:
                    db_org["timezone"] = tz_name
            return org

    def set_org_cap_settings(
        self,
        org_id: str,
        *,
        block_manual_work: bool | None = None,
        cap_notify_channel: object = ...,
        cap_thresholds: Sequence[int] | None = None,
    ) -> Org | None:
        with self.lock:
            org = self.orgs.get(org_id)
            if not org:
                return None
            updates: dict = {}
            if block_manual_work is not None:
                updates["block_manual_work"] = block_manual_work
            if cap_notify_channel is not ...:
                updates["cap_notify_channel"] = cap_notify_channel
            if cap_thresholds is not None:
                updates["cap_thresholds"] = tuple(int(x) for x in cap_thresholds)
            if updates:
                org = replace(org, **updates)
                self.orgs[org_id] = org
                with self.db.db.lock:
                    db_org = self.db.db.orgs.get(org_id)
                    if db_org is not None:
                        if block_manual_work is not None:
                            db_org["block_manual_work"] = block_manual_work
                        if cap_notify_channel is not ...:
                            db_org["cap_notify_channel"] = cap_notify_channel
                        if cap_thresholds is not None:
                            db_org["cap_thresholds"] = [int(x) for x in cap_thresholds]
            return org

    def slack_transaction(self, org_id: str):
        return self.lock

    def set_display_preferences(self, org_id, user_id, timezone, hour24):
        with self.lock:
            user = self.get_user(org_id, user_id)
            self.users[user_id] = replace(user, display_timezone=timezone, display_hour24=hour24)

    def unlink_slack(self, org_id: str, user_id: str) -> int:
        with self.lock:
            user = self.get_user(org_id, user_id)
            self.users[user_id] = replace(user, slack_email_link_disabled=True)
            links = [key for key, row in self.slack_identities.items()
                     if row.org_id == org_id and row.user_id == user_id]
            for key in links:
                del self.slack_identities[key]
            self.slack_link_codes = {key: row for key, row in self.slack_link_codes.items()
                                     if (row.org_id, row.user_id) != (org_id, user_id)}
            return len(links)

    def get_slack_identity(self, org_id: str, slack_team_id: str, slack_user_id: str) -> SlackIdentity | None:
        with self.lock:
            return self.slack_identities.get((org_id, slack_team_id, slack_user_id))

    def list_slack_identities_for_user(self, org_id: str, user_id: str) -> list[SlackIdentity]:
        with self.lock:
            return [
                row for row in self.slack_identities.values()
                if row.org_id == org_id and row.user_id == user_id
            ]

    def upsert_slack_identity(self, row: SlackIdentity) -> SlackIdentity:
        if row.linked_by not in VALID_LINKED_BY:
            raise ValueError(f"invalid linked_by: {row.linked_by!r}")
        with self.lock:
            key = (row.org_id, row.slack_team_id, row.slack_user_id)
            existing = self.slack_identities.get(key)
            if existing is not None and existing.user_id == row.user_id and row.slack_confirmed_at is None:
                row = replace(row, slack_confirmed_at=existing.slack_confirmed_at)
            self.slack_identities[key] = row
            return row

    def create_slack_link_code(self, row: SlackLinkCode, now: datetime) -> None:
        with self.lock:
            self.slack_link_codes = {
                k: v for k, v in self.slack_link_codes.items()
                if v.expires_at > now and v.used_at is None
            }
            self.slack_link_codes[row.code_hash] = row

    def consume_slack_link_code(self, org_id: str, code_hash: str, now: datetime) -> SlackLinkCode | None:
        with self.lock:
            row = self.slack_link_codes.get(code_hash)
            if not row or row.org_id != org_id or row.used_at is not None or row.expires_at <= now:
                return None
            used = replace(row, used_at=now)
            self.slack_link_codes[code_hash] = used
            return used

    def add_login_state(self, row, now):
        with self.lock:
            self.logins = {k: v for k, v in self.logins.items() if v.expires_at > now}
            self.logins[row.state] = row

    def take_login_state(self, state, browser_hash, now):
        with self.lock:
            row = self.logins.get(state)
            if not row or row.browser_hash != browser_hash or row.expires_at <= now:
                return None
            return self.logins.pop(state)

    def upsert_oidc_user(self, org_id, issuer, subject, email):
        with self.lock:
            for user in self.users.values():
                if (user.org_id, user.oidc_issuer, user.oidc_subject) == (org_id, issuer, subject):
                    self.users[user.id] = replace(user, email=email)
                    return self.users[user.id]
            user = User(str(uuid.uuid4()), org_id, email, issuer, subject)
            self.users[user.id] = user
            return user

    def get_oidc_user(self, org_id, issuer, subject):
        with self.lock:
            return next((user for user in self.users.values()
                         if (user.org_id, user.oidc_issuer, user.oidc_subject) == (org_id, issuer, subject)), None)

    def get_user(self, org_id: str, user_id: str) -> User | None:
        with self.lock:
            user = self.users.get(user_id)
            return user if (user and user.org_id == org_id) else None

    def get_user_by_email(self, org_id: str, email: str) -> User | None:
        target = email.strip().lower()
        with self.lock:
            for user in self.users.values():
                if user.org_id == org_id and user.email.strip().lower() == target:
                    return user
            return None

    def list_users(self, org_id: str, *, role: str | None = None) -> list[User]:
        with self.lock:
            return [
                user for user in self.users.values()
                if user.org_id == org_id and (role is None or user.role == role)
            ]

    def create_local_user(self, org_id: str, email: str, password_hash: str, *,
                          role: str = "member", status: str = "active") -> User:
        if role not in VALID_ROLES:
            raise ValueError(f"invalid role: {role!r}")
        if status not in VALID_STATUSES:
            raise ValueError(f"invalid status: {status!r}")
        email_clean = email.strip()
        with self.lock:
            existing = self.get_user_by_email(org_id, email_clean)
            if existing is not None:
                raise ValueError(f"user already exists for email {email_clean!r} in org {org_id!r}")
            user = User(
                id=str(uuid.uuid4()),
                org_id=org_id,
                email=email_clean,
                oidc_issuer=None,
                oidc_subject=None,
                status=status,
                role=role,
                password_hash=password_hash,
            )
            self.users[user.id] = user
            return user

    def set_last_sign_in(self, org_id: str, user_id: str, now: datetime) -> None:
        with self.lock:
            user = self.users.get(user_id)
            if user and user.org_id == org_id:
                self.users[user_id] = replace(user, last_sign_in_at=now)

    def set_user_status(self, org_id: str, user_id: str, status: str) -> User | None:
        if status not in VALID_STATUSES:
            raise ValueError(f"invalid status: {status!r}")
        with self.lock:
            user = self.users.get(user_id)
            if not user or user.org_id != org_id:
                return None
            self.users[user_id] = replace(user, status=status)
            return self.users[user_id]

    def set_user_role(self, org_id: str, user_id: str, role: str) -> User | None:
        if role not in VALID_ROLES:
            raise ValueError(f"invalid role: {role!r}")
        with self.lock:
            user = self.users.get(user_id)
            if not user or user.org_id != org_id:
                return None
            self.users[user_id] = replace(user, role=role)
            return self.users[user_id]

    def record_local_login_attempt(self, org_id: str, email_norm: str, now: datetime, *, succeeded: bool) -> None:
        with self.lock:
            self.login_attempts.append(LoginAttempt(org_id=org_id, email_norm=email_norm,
                                                    attempted_at=now, succeeded=succeeded))

    def local_login_lockout_remaining(self, org_id: str, email_norm: str, now: datetime,
                                      window: timedelta, max_failures: int) -> float:
        cutoff = now - window
        with self.lock:
            matching = [
                a for a in self.login_attempts
                if a.org_id == org_id and a.email_norm == email_norm and a.attempted_at > cutoff
            ]
        last_success = max((a.attempted_at for a in matching if a.succeeded), default=None)
        failures = sorted(
            (a.attempted_at for a in matching
             if not a.succeeded and (last_success is None or a.attempted_at > last_success)),
            reverse=True,
        )
        if len(failures) < max_failures:
            return 0.0
        unlock_at = failures[max_failures - 1] + window
        return max(0.0, (unlock_at - now).total_seconds())

    def add_session(self, row):
        with self.lock:
            self.sessions[row.id] = row

    def touch_session(self, token_hash, now, ttl, max_age):
        with self.lock:
            for row in self.sessions.values():
                if row.token_hash != token_hash:
                    continue
                user = self.users[row.user_id]
                if row.revoked_at or row.expires_at <= now or user.status != "active":
                    return None
                row = replace(row, last_seen_at=now, expires_at=min(now + ttl, row.created_at + max_age))
                self.sessions[row.id] = row
                return row, user
            return None

    def revoke_session(self, org_id, session_id, now):
        with self.lock:
            row = self.sessions.get(session_id)
            if row and row.org_id == org_id and not row.revoked_at:
                self.sessions[session_id] = replace(row, revoked_at=now, refresh_token_enc=None, refresh_due_at=None)

    def claim_due_refreshes(self, now, lease):
        with self.lock:
            due = [r for r in self.sessions.values()
                   if r.refresh_due_at and r.refresh_due_at <= now and not r.revoked_at and r.expires_at > now]
            for row in due:
                self.sessions[row.id] = replace(row, refresh_due_at=now + lease)
            return due

    def save_refresh(self, org_id, session_id, refresh_token_enc, due_at):
        with self.lock:
            row = self.sessions.get(session_id)
            if row and row.org_id == org_id and not row.revoked_at:
                self.sessions[session_id] = replace(row, refresh_token_enc=refresh_token_enc, refresh_due_at=due_at)

    def add_api_key(self, row: ApiKey) -> ApiKey:
        if row.kind not in VALID_KEY_KINDS:
            raise ValueError(f"invalid key kind: {row.kind!r}")
        with self.lock:
            self.api_keys[row.id] = row
            return row

    def get_api_key(self, org_id: str, key_id: str) -> ApiKey | None:
        with self.lock:
            row = self.api_keys.get(key_id)
            return row if (row and row.org_id == org_id) else None

    def list_api_keys(self, org_id: str, owner_user_id: str) -> list[ApiKey]:
        with self.lock:
            rows = [
                row for row in self.api_keys.values()
                if row.org_id == org_id and row.owner_user_id == owner_user_id
            ]
        return sorted(rows, key=lambda r: r.created_at)

    def touch_api_key(self, org_id: str, key_hash: str, now: datetime) -> tuple[ApiKey, User] | None:
        with self.lock:
            for row in self.api_keys.values():
                if row.org_id != org_id or row.key_hash != key_hash:
                    continue
                if row.revoked_at is not None:
                    return None
                user = self.users.get(row.owner_user_id)
                if not user or user.org_id != org_id or user.status != "active":
                    return None
                updated = replace(row, last_used_at=now)
                self.api_keys[row.id] = updated
                return updated, user
            return None

    def revoke_api_key(self, org_id: str, key_id: str, revoked_by: str, now: datetime) -> ApiKey | None:
        with self.lock:
            row = self.api_keys.get(key_id)
            if not row or row.org_id != org_id:
                return None
            if row.revoked_at is None:
                row = replace(row, revoked_at=now, revoked_by=revoked_by)
                self.api_keys[row.id] = row
            return row

    def add_api_session(self, row: ApiSession) -> ApiSession:
        now = datetime.now(timezone.utc)
        created = row.created_at or now
        updated = row.updated_at or created
        stored = replace(row, created_at=created, updated_at=updated)
        with self.lock:
            self.api_sessions[stored.id] = stored
        return stored

    def record_session_view(self, org_id: str, session_id: str, user_id: str, viewed_at: datetime) -> bool:
        key = (org_id, session_id, user_id)
        with self.lock:
            if key in self.session_views:
                return False
            self.session_views[key] = viewed_at
            return True

    def list_api_sessions(
        self,
        org_id: str,
        *,
        api_version: str = "v1",
        scope: str = "all",
        user_id: str | None = None,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[ApiSession], tuple[datetime, str] | None]:
        with self.lock:
            rows = [
                row for row in self.api_sessions.values()
                if row.org_id == org_id and row.api_version == api_version
            ]
            if scope == "all":
                filtered = rows
            elif scope == "created_or_viewed":
                filtered = [
                    row for row in rows
                    if user_id is not None and (
                        row.created_by_user_id == user_id
                        or (org_id, row.id, user_id) in self.session_views
                    )
                ]
            elif scope == "created_only":
                filtered = [
                    row for row in rows
                    if user_id is not None and row.created_by_user_id == user_id
                ]
            else:
                raise ValueError(f"unknown session scope: {scope!r}")

        ordered = sorted(
            filtered,
            key=lambda r: (r.created_at or datetime.min.replace(tzinfo=timezone.utc), r.id),
            reverse=True,
        )
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            ordered = [
                row for row in ordered
                if ((row.created_at or datetime.min.replace(tzinfo=timezone.utc)), row.id) < (cursor_ts, cursor_id)
            ]
        page = ordered[:limit]
        next_cursor = None
        if len(ordered) > limit and page:
            last = page[-1]
            next_cursor = (last.created_at or datetime.min.replace(tzinfo=timezone.utc), last.id)
        return page, next_cursor

    def add_investigation(self, row: InvestigationRecord) -> InvestigationRecord:
        now = datetime.now(timezone.utc)
        created = row.created_at or now
        updated = row.updated_at or created
        started = row.started_at or created
        origin = row.origin or "slack"
        stored = replace(row, created_at=created, updated_at=updated, started_at=started, origin=origin)
        with self.lock:
            self.investigations[stored.id] = stored
        return stored

    def list_investigations(
        self,
        org_id: str,
        *,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[InvestigationRecord], tuple[datetime, str] | None]:
        with self.lock:
            rows = [row for row in self.investigations.values() if row.org_id == org_id]
        ordered = sorted(
            rows,
            key=lambda r: (r.created_at or datetime.min.replace(tzinfo=timezone.utc), r.id),
            reverse=True,
        )
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            ordered = [
                row for row in ordered
                if ((row.created_at or datetime.min.replace(tzinfo=timezone.utc)), row.id) < (cursor_ts, cursor_id)
            ]
        page = ordered[:limit]
        next_cursor = None
        if len(ordered) > limit and page:
            last = page[-1]
            next_cursor = (last.created_at or datetime.min.replace(tzinfo=timezone.utc), last.id)
        return page, next_cursor


SESSION_COLUMNS = ("id", "org_id", "user_id", "token_hash", "created_at", "last_seen_at", "expires_at",
                   "revoked_at", "refresh_token_enc", "refresh_due_at", "auth_method")
API_KEY_COLUMNS = ("id", "org_id", "kind", "owner_user_id", "prefix", "key_hash",
                   "created_by", "created_at", "last_used_at", "revoked_at", "revoked_by")
API_SESSION_COLUMNS = ("id", "org_id", "investigation_id", "api_version", "status",
                       "created_by_user_id", "created_at", "updated_at")
INVESTIGATION_COLUMNS = ("id", "org_id", "owner_id", "status", "slack_channel_id",
                         "thread_ts", "alert_record_id", "created_at", "updated_at", "closed_at",
                         "origin", "starter_id", "name", "started_at", "trigger_class", "trigger_source")
USER_COLUMNS = ("id, org_id, email, oidc_issuer, oidc_subject, status, role, password_hash, last_sign_in_at,"
                " slack_email_link_disabled, display_timezone, display_hour24")
ORG_COLUMNS = (
    "id, org_id, name, local_sign_in_enabled, oidc_enabled, slack_allowed_email_domains, "
    "timezone, block_manual_work, cap_notify_channel, cap_thresholds, created_at"
)
SLACK_IDENTITY_COLUMNS = (
    "org_id, slack_team_id, slack_user_id, user_id, linked_by, linked_at, verified_email, slack_confirmed_at"
)
SLACK_LINK_CODE_COLUMNS = "code_hash, org_id, user_id, created_at, expires_at, used_at"


def _org(row: dict) -> Org:
    domains = row.get("slack_allowed_email_domains") or ()
    raw_thresholds = row.get("cap_thresholds")
    thresholds = tuple(int(x) for x in raw_thresholds) if raw_thresholds is not None else (80, 100)
    return Org(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        name=row["name"],
        local_sign_in_enabled=bool(row["local_sign_in_enabled"]),
        oidc_enabled=bool(row["oidc_enabled"]),
        slack_allowed_email_domains=tuple(str(d) for d in domains),
        timezone=str(row.get("timezone") or "UTC"),
        block_manual_work=bool(row.get("block_manual_work", False)),
        cap_notify_channel=row.get("cap_notify_channel"),
        cap_thresholds=thresholds,
        created_at=row.get("created_at"),
    )


def _slack_identity(row: dict) -> SlackIdentity:
    return SlackIdentity(
        org_id=str(row["org_id"]),
        slack_team_id=row["slack_team_id"],
        slack_user_id=row["slack_user_id"],
        user_id=str(row["user_id"]),
        linked_by=row["linked_by"],
        linked_at=row["linked_at"],
        verified_email=row.get("verified_email"),
        slack_confirmed_at=row.get("slack_confirmed_at"),
    )


def _slack_link_code(row: dict) -> SlackLinkCode:
    return SlackLinkCode(
        code_hash=row["code_hash"],
        org_id=str(row["org_id"]),
        user_id=str(row["user_id"]),
        created_at=row["created_at"],
        expires_at=row["expires_at"],
        used_at=row.get("used_at"),
    )


def _user(row: dict) -> User:
    return User(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        email=row["email"],
        oidc_issuer=row["oidc_issuer"],
        oidc_subject=row["oidc_subject"],
        status=row["status"],
        role=row["role"],
        password_hash=row["password_hash"],
        last_sign_in_at=row["last_sign_in_at"],
        slack_email_link_disabled=row["slack_email_link_disabled"],
        display_timezone=row["display_timezone"],
        display_hour24=row["display_hour24"],
    )


def _session(row: dict) -> WebSession:
    values = {name: row[name] for name in SESSION_COLUMNS}
    for name in ("id", "org_id", "user_id"):
        values[name] = str(values[name])
    if values["refresh_token_enc"] is not None:
        values["refresh_token_enc"] = bytes(values["refresh_token_enc"])
    return WebSession(**values)


def _api_key(row: dict) -> ApiKey:
    values = {name: row[name] for name in API_KEY_COLUMNS}
    for name in ("id", "org_id", "owner_user_id", "created_by"):
        values[name] = str(values[name])
    if values["revoked_by"] is not None:
        values["revoked_by"] = str(values["revoked_by"])
    return ApiKey(**values)


def _api_session(row: dict) -> ApiSession:
    values = {name: row[name] for name in API_SESSION_COLUMNS}
    for name in ("id", "org_id", "investigation_id"):
        values[name] = str(values[name])
    if values["created_by_user_id"] is not None:
        values["created_by_user_id"] = str(values["created_by_user_id"])
    return ApiSession(**values)


def _investigation(row: dict) -> InvestigationRecord:
    values = {name: row.get(name) for name in INVESTIGATION_COLUMNS}
    for name in ("id", "org_id"):
        values[name] = str(values[name])
    values["origin"] = values.get("origin") or "slack"
    values["name"] = values.get("name") or ""
    values["started_at"] = values.get("started_at") or values.get("created_at")
    values["trigger_class"] = values.get("trigger_class") or "auto"
    values["trigger_source"] = values.get("trigger_source") or "alert"
    return InvestigationRecord(**values)


def _valid_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class PostgresAuthStore:
    """`db` is the connector's PostgresStore (one short-lived connection per call)."""

    def __init__(self, db) -> None:
        self.db = db
        self.service_accounts = PostgresServiceAccountStore(db)

    def get_org(self, org_id: str) -> Org | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {ORG_COLUMNS} FROM orgs WHERE org_id = %s",
                (org_id,),
            ).fetchone()
        return _org(row) if row else None

    def upsert_org(self, org_id: str, name: str, *, local_sign_in_enabled: bool = False,
                   oidc_enabled: bool = True) -> Org:
        with self.db.connection() as conn:
            row = conn.execute(
                "INSERT INTO orgs (id, org_id, name, local_sign_in_enabled, oidc_enabled)"
                " VALUES (%s, %s, %s, %s, %s)"
                " ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name,"
                " local_sign_in_enabled = EXCLUDED.local_sign_in_enabled,"
                " oidc_enabled = EXCLUDED.oidc_enabled"
                f" RETURNING {ORG_COLUMNS}",
                (org_id, org_id, name, local_sign_in_enabled, oidc_enabled),
            ).fetchone()
        return _org(row)

    def set_org_sign_in(self, org_id: str, *, local_sign_in_enabled: bool | None = None,
                        oidc_enabled: bool | None = None) -> Org | None:
        sets: list[str] = []
        params: list = []
        if local_sign_in_enabled is not None:
            sets.append("local_sign_in_enabled = %s")
            params.append(local_sign_in_enabled)
        if oidc_enabled is not None:
            sets.append("oidc_enabled = %s")
            params.append(oidc_enabled)
        if not sets:
            return self.get_org(org_id)
        params.append(org_id)
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE orgs SET {', '.join(sets)} WHERE org_id = %s RETURNING {ORG_COLUMNS}",
                tuple(params),
            ).fetchone()
        return _org(row) if row else None

    def set_org_slack_email_domains(self, org_id: str, domains: Sequence[str]) -> Org | None:
        norm = sorted({d.strip().lower().lstrip("@") for d in domains if d.strip()})
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE orgs SET slack_allowed_email_domains = %s WHERE org_id = %s RETURNING {ORG_COLUMNS}",
                (norm, org_id),
            ).fetchone()
        return _org(row) if row else None

    def set_org_timezone(self, org_id: str, tz_name: str) -> Org | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE orgs SET timezone = %s WHERE org_id = %s RETURNING {ORG_COLUMNS}",
                (tz_name, org_id),
            ).fetchone()
        return _org(row) if row else None

    def set_org_cap_settings(
        self,
        org_id: str,
        *,
        block_manual_work: bool | None = None,
        cap_notify_channel: object = ...,
        cap_thresholds: Sequence[int] | None = None,
    ) -> Org | None:
        sets: list[str] = []
        params: list = []
        if block_manual_work is not None:
            sets.append("block_manual_work = %s")
            params.append(block_manual_work)
        if cap_notify_channel is not ...:
            sets.append("cap_notify_channel = %s")
            params.append(cap_notify_channel)
        if cap_thresholds is not None:
            sets.append("cap_thresholds = %s")
            params.append([int(x) for x in cap_thresholds])
        if not sets:
            return self.get_org(org_id)
        params.append(org_id)
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE orgs SET {', '.join(sets)} WHERE org_id = %s RETURNING {ORG_COLUMNS}",
                tuple(params),
            ).fetchone()
        return _org(row) if row else None

    @contextmanager
    def slack_transaction(self, org_id: str):
        with self.db.transaction() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"slack-link:{org_id}",))
            yield

    def set_display_preferences(self, org_id, user_id, timezone, hour24):
        with self.db.connection() as conn:
            conn.execute("UPDATE users SET display_timezone = %s, display_hour24 = %s WHERE org_id = %s AND id = %s",
                         (timezone, hour24, org_id, user_id))

    def unlink_slack(self, org_id: str, user_id: str) -> int:
        with self.db.connection() as conn:
            conn.execute("UPDATE users SET slack_email_link_disabled = true WHERE org_id = %s AND id = %s",
                         (org_id, user_id))
            conn.execute("DELETE FROM slack_link_codes WHERE org_id = %s AND user_id = %s", (org_id, user_id))
            return conn.execute("DELETE FROM slack_identities WHERE org_id = %s AND user_id = %s",
                                (org_id, user_id)).rowcount

    def get_slack_identity(self, org_id: str, slack_team_id: str, slack_user_id: str) -> SlackIdentity | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {SLACK_IDENTITY_COLUMNS} FROM slack_identities"
                " WHERE org_id = %s AND slack_team_id = %s AND slack_user_id = %s",
                (org_id, slack_team_id, slack_user_id),
            ).fetchone()
        return _slack_identity(row) if row else None

    def list_slack_identities_for_user(self, org_id: str, user_id: str) -> list[SlackIdentity]:
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT {SLACK_IDENTITY_COLUMNS} FROM slack_identities"
                " WHERE org_id = %s AND user_id = %s ORDER BY linked_at ASC",
                (org_id, user_id),
            ).fetchall()
        return [_slack_identity(r) for r in rows]

    def upsert_slack_identity(self, row: SlackIdentity) -> SlackIdentity:
        if row.linked_by not in VALID_LINKED_BY:
            raise ValueError(f"invalid linked_by: {row.linked_by!r}")
        with self.db.connection() as conn:
            saved = conn.execute(
                f"INSERT INTO slack_identities ({SLACK_IDENTITY_COLUMNS})"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (org_id, slack_team_id, slack_user_id) DO UPDATE SET"
                " user_id = EXCLUDED.user_id, linked_by = EXCLUDED.linked_by,"
                " linked_at = EXCLUDED.linked_at, verified_email = EXCLUDED.verified_email,"
                " slack_confirmed_at = COALESCE(EXCLUDED.slack_confirmed_at, slack_identities.slack_confirmed_at)"
                f" RETURNING {SLACK_IDENTITY_COLUMNS}",
                (row.org_id, row.slack_team_id, row.slack_user_id, row.user_id,
                 row.linked_by, row.linked_at, row.verified_email, row.slack_confirmed_at),
            ).fetchone()
        return _slack_identity(saved)

    def create_slack_link_code(self, row: SlackLinkCode, now: datetime) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM slack_link_codes WHERE expires_at <= %s OR used_at IS NOT NULL", (now,))
            conn.execute(
                f"INSERT INTO slack_link_codes ({SLACK_LINK_CODE_COLUMNS}) VALUES (%s, %s, %s, %s, %s, %s)",
                (row.code_hash, row.org_id, row.user_id, row.created_at, row.expires_at, row.used_at),
            )

    def consume_slack_link_code(self, org_id: str, code_hash: str, now: datetime) -> SlackLinkCode | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE slack_link_codes SET used_at = %s"
                " WHERE org_id = %s AND code_hash = %s AND used_at IS NULL AND expires_at > %s"
                f" RETURNING {SLACK_LINK_CODE_COLUMNS}",
                (now, org_id, code_hash, now),
            ).fetchone()
        return _slack_link_code(row) if row else None

    def add_login_state(self, row, now):
        with self.db.connection() as conn:
            conn.execute("DELETE FROM oidc_login_state WHERE expires_at <= %s", (now,))
            conn.execute(
                "INSERT INTO oidc_login_state (state, org_id, nonce, code_verifier, browser_hash, return_to, expires_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (row.state, row.org_id, row.nonce, row.code_verifier, row.browser_hash, row.return_to, row.expires_at),
            )

    def take_login_state(self, state, browser_hash, now):
        with self.db.connection() as conn:
            row = conn.execute(
                "DELETE FROM oidc_login_state WHERE state = %s AND browser_hash = %s AND expires_at > %s"
                " RETURNING state, org_id, nonce, code_verifier, browser_hash, return_to, expires_at",
                (state, browser_hash, now),
            ).fetchone()
        return LoginState(**{**row, "org_id": str(row["org_id"])}) if row else None

    def upsert_oidc_user(self, org_id, issuer, subject, email):
        with self.db.connection() as conn:
            row = conn.execute(
                "INSERT INTO users (org_id, email, oidc_issuer, oidc_subject) VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (org_id, oidc_issuer, oidc_subject) DO UPDATE SET email = EXCLUDED.email"
                f" RETURNING {USER_COLUMNS}",
                (org_id, email, issuer, subject),
            ).fetchone()
        return _user(row)

    def get_oidc_user(self, org_id, issuer, subject):
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE org_id = %s AND oidc_issuer = %s AND oidc_subject = %s",
                (org_id, issuer, subject),
            ).fetchone()
        return _user(row) if row else None

    def get_user(self, org_id: str, user_id: str) -> User | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE org_id = %s AND id = %s",
                (org_id, user_id),
            ).fetchone()
        return _user(row) if row else None

    def get_user_by_email(self, org_id: str, email: str) -> User | None:
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {USER_COLUMNS} FROM users WHERE org_id = %s AND lower(email) = lower(%s)",
                (org_id, email.strip()),
            ).fetchone()
        return _user(row) if row else None

    def list_users(self, org_id: str, *, role: str | None = None) -> list[User]:
        with self.db.connection() as conn:
            if role is None:
                rows = conn.execute(
                    f"SELECT {USER_COLUMNS} FROM users WHERE org_id = %s ORDER BY created_at ASC",
                    (org_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT {USER_COLUMNS} FROM users WHERE org_id = %s AND role = %s ORDER BY created_at ASC",
                    (org_id, role),
                ).fetchall()
        return [_user(row) for row in rows]

    def create_local_user(self, org_id: str, email: str, password_hash: str, *,
                          role: str = "member", status: str = "active") -> User:
        if role not in VALID_ROLES:
            raise ValueError(f"invalid role: {role!r}")
        if status not in VALID_STATUSES:
            raise ValueError(f"invalid status: {status!r}")
        with self.db.connection() as conn:
            row = conn.execute(
                "INSERT INTO users (org_id, email, password_hash, role, status)"
                f" VALUES (%s, %s, %s, %s, %s) RETURNING {USER_COLUMNS}",
                (org_id, email.strip(), password_hash, role, status),
            ).fetchone()
        return _user(row)

    def set_last_sign_in(self, org_id: str, user_id: str, now: datetime) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE users SET last_sign_in_at = %s WHERE org_id = %s AND id = %s",
                (now, org_id, user_id),
            )

    def set_user_status(self, org_id: str, user_id: str, status: str) -> User | None:
        if status not in VALID_STATUSES:
            raise ValueError(f"invalid status: {status!r}")
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE users SET status = %s WHERE org_id = %s AND id = %s RETURNING {USER_COLUMNS}",
                (status, org_id, user_id),
            ).fetchone()
        return _user(row) if row else None

    def set_user_role(self, org_id: str, user_id: str, role: str) -> User | None:
        if role not in VALID_ROLES:
            raise ValueError(f"invalid role: {role!r}")
        with self.db.connection() as conn:
            row = conn.execute(
                f"UPDATE users SET role = %s WHERE org_id = %s AND id = %s RETURNING {USER_COLUMNS}",
                (role, org_id, user_id),
            ).fetchone()
        return _user(row) if row else None

    def record_local_login_attempt(self, org_id: str, email_norm: str, now: datetime, *, succeeded: bool) -> None:
        with self.db.connection() as conn:
            conn.execute(
                "INSERT INTO local_login_attempts (org_id, email_norm, attempted_at, succeeded)"
                " VALUES (%s, %s, %s, %s)",
                (org_id, email_norm, now, succeeded),
            )

    def local_login_lockout_remaining(self, org_id: str, email_norm: str, now: datetime,
                                      window: timedelta, max_failures: int) -> float:
        cutoff = now - window
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT attempted_at, succeeded FROM local_login_attempts"
                " WHERE org_id = %s AND email_norm = %s AND attempted_at > %s"
                " ORDER BY attempted_at DESC",
                (org_id, email_norm, cutoff),
            ).fetchall()
        last_success = max((r["attempted_at"] for r in rows if r["succeeded"]), default=None)
        failures = [
            r["attempted_at"] for r in rows
            if not r["succeeded"] and (last_success is None or r["attempted_at"] > last_success)
        ]
        if len(failures) < max_failures:
            return 0.0
        unlock_at = failures[max_failures - 1] + window
        return max(0.0, (unlock_at - now).total_seconds())

    def add_session(self, row):
        with self.db.connection() as conn:
            conn.execute(
                f"INSERT INTO web_sessions ({', '.join(SESSION_COLUMNS)})"
                f" VALUES ({', '.join(['%s'] * len(SESSION_COLUMNS))})",
                tuple(getattr(row, name) for name in SESSION_COLUMNS),
            )

    def touch_session(self, token_hash, now, ttl, max_age):
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE web_sessions s SET last_seen_at = %(now)s,"
                " expires_at = LEAST(%(idle)s, s.created_at + %(max_age)s)"
                " FROM users u WHERE s.token_hash = %(hash)s AND s.revoked_at IS NULL AND s.expires_at > %(now)s"
                " AND u.id = s.user_id AND u.org_id = s.org_id AND u.status = 'active'"
                " RETURNING s.*, u.email, u.oidc_issuer, u.oidc_subject, u.status,"
                " u.role, u.password_hash, u.last_sign_in_at",
                {"now": now, "idle": now + ttl, "max_age": max_age, "hash": token_hash},
            ).fetchone()
        if not row:
            return None
        session = _session(row)
        return session, User(
            session.user_id, session.org_id, row["email"], row["oidc_issuer"],
            row["oidc_subject"], row["status"], row["role"], row["password_hash"], row["last_sign_in_at"],
        )

    def revoke_session(self, org_id, session_id, now):
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE web_sessions SET revoked_at = %s, refresh_token_enc = NULL, refresh_due_at = NULL"
                " WHERE org_id = %s AND id = %s AND revoked_at IS NULL",
                (now, org_id, session_id),
            )

    def claim_due_refreshes(self, now, lease):
        with self.db.connection() as conn:
            rows = conn.execute(
                "UPDATE web_sessions SET refresh_due_at = %s"
                " WHERE refresh_due_at <= %s AND revoked_at IS NULL AND expires_at > %s RETURNING *",
                (now + lease, now, now),
            ).fetchall()
        return [_session(row) for row in rows]

    def save_refresh(self, org_id, session_id, refresh_token_enc, due_at):
        with self.db.connection() as conn:
            conn.execute(
                "UPDATE web_sessions SET refresh_token_enc = %s, refresh_due_at = %s"
                " WHERE org_id = %s AND id = %s AND revoked_at IS NULL",
                (refresh_token_enc, due_at, org_id, session_id),
            )

    def add_api_key(self, row: ApiKey) -> ApiKey:
        if row.kind not in VALID_KEY_KINDS:
            raise ValueError(f"invalid key kind: {row.kind!r}")
        cols = ", ".join(API_KEY_COLUMNS)
        placeholders = ", ".join(["%s"] * len(API_KEY_COLUMNS))
        with self.db.connection() as conn:
            inserted = conn.execute(
                f"INSERT INTO api_keys ({cols}) VALUES ({placeholders}) RETURNING {cols}",
                tuple(getattr(row, name) for name in API_KEY_COLUMNS),
            ).fetchone()
        return _api_key(inserted)

    def get_api_key(self, org_id: str, key_id: str) -> ApiKey | None:
        if not _valid_uuid(key_id):
            return None
        cols = ", ".join(API_KEY_COLUMNS)
        with self.db.connection() as conn:
            row = conn.execute(
                f"SELECT {cols} FROM api_keys WHERE org_id = %s AND id = %s",
                (org_id, key_id),
            ).fetchone()
        return _api_key(row) if row else None

    def list_api_keys(self, org_id: str, owner_user_id: str) -> list[ApiKey]:
        cols = ", ".join(API_KEY_COLUMNS)
        with self.db.connection() as conn:
            rows = conn.execute(
                f"SELECT {cols} FROM api_keys WHERE org_id = %s AND owner_user_id = %s ORDER BY created_at ASC",
                (org_id, owner_user_id),
            ).fetchall()
        return [_api_key(row) for row in rows]

    def touch_api_key(self, org_id: str, key_hash: str, now: datetime) -> tuple[ApiKey, User] | None:
        key_cols = ", ".join(f"k.{name}" for name in API_KEY_COLUMNS)
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE api_keys k SET last_used_at = %(now)s"
                " FROM users u"
                " WHERE k.org_id = %(org_id)s AND k.key_hash = %(hash)s AND k.revoked_at IS NULL"
                " AND u.id = k.owner_user_id AND u.org_id = k.org_id AND u.status = 'active'"
                f" RETURNING {key_cols}, u.email, u.oidc_issuer, u.oidc_subject, u.status,"
                " u.role, u.password_hash, u.last_sign_in_at",
                {"now": now, "org_id": org_id, "hash": key_hash},
            ).fetchone()
        if not row:
            return None
        key = _api_key(row)
        return key, User(
            key.owner_user_id, key.org_id, row["email"], row["oidc_issuer"],
            row["oidc_subject"], row["status"], row["role"], row["password_hash"], row["last_sign_in_at"],
        )

    def revoke_api_key(self, org_id: str, key_id: str, revoked_by: str, now: datetime) -> ApiKey | None:
        if not _valid_uuid(key_id):
            return None
        cols = ", ".join(API_KEY_COLUMNS)
        with self.db.connection() as conn:
            row = conn.execute(
                "UPDATE api_keys SET revoked_at = COALESCE(revoked_at, %s), revoked_by = COALESCE(revoked_by, %s)"
                f" WHERE org_id = %s AND id = %s RETURNING {cols}",
                (now, revoked_by, org_id, key_id),
            ).fetchone()
        return _api_key(row) if row else None

    def add_api_session(self, row: ApiSession) -> ApiSession:
        now = datetime.now(timezone.utc)
        created = row.created_at or now
        updated = row.updated_at or created
        cols = ", ".join(API_SESSION_COLUMNS)
        with self.db.connection() as conn:
            inserted = conn.execute(
                f"INSERT INTO sessions ({cols}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING {cols}",
                (row.id, row.org_id, row.investigation_id, row.api_version, row.status,
                 row.created_by_user_id, created, updated),
            ).fetchone()
        return _api_session(inserted)

    def record_session_view(self, org_id: str, session_id: str, user_id: str, viewed_at: datetime) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                "INSERT INTO session_views (org_id, session_id, user_id, first_viewed_at)"
                " VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (org_id, session_id, user_id) DO NOTHING"
                " RETURNING session_id",
                (org_id, session_id, user_id, viewed_at),
            ).fetchone()
        return row is not None

    def list_api_sessions(
        self,
        org_id: str,
        *,
        api_version: str = "v1",
        scope: str = "all",
        user_id: str | None = None,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[ApiSession], tuple[datetime, str] | None]:
        cols = ", ".join(f"s.{name}" for name in API_SESSION_COLUMNS)
        clauses = ["s.org_id = %s", "s.api_version = %s"]
        params: list = [org_id, api_version]
        if scope == "all":
            pass
        elif scope == "created_or_viewed":
            if user_id is None:
                return [], None
            clauses.append(
                "(s.created_by_user_id = %s OR EXISTS ("
                "SELECT 1 FROM session_views v"
                " WHERE v.org_id = s.org_id AND v.session_id = s.id AND v.user_id = %s"
                "))"
            )
            params.extend([user_id, user_id])
        elif scope == "created_only":
            if user_id is None:
                return [], None
            clauses.append("s.created_by_user_id = %s")
            params.append(user_id)
        else:
            raise ValueError(f"unknown session scope: {scope!r}")

        if cursor is not None:
            cursor_ts, cursor_id = cursor
            clauses.append("(s.created_at, s.id) < (%s, %s)")
            params.extend([cursor_ts, cursor_id])

        params.append(limit + 1)
        sql = (
            f"SELECT {cols} FROM sessions s"
            f" WHERE {' AND '.join(clauses)}"
            " ORDER BY s.created_at DESC, s.id DESC"
            " LIMIT %s"
        )
        with self.db.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        items = [_api_session(row) for row in rows[:limit]]
        next_cursor = None
        if len(rows) > limit and items:
            last = items[-1]
            next_cursor = (last.created_at or datetime.min.replace(tzinfo=timezone.utc), last.id)
        return items, next_cursor

    def add_investigation(self, row: InvestigationRecord) -> InvestigationRecord:
        now = datetime.now(timezone.utc)
        created = row.created_at or now
        updated = row.updated_at or created
        started = row.started_at or created
        origin = row.origin or "slack"
        cols = ", ".join(INVESTIGATION_COLUMNS)
        with self.db.connection() as conn:
            inserted = conn.execute(
                f"INSERT INTO investigations ({cols})"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                f" RETURNING {cols}",
                (row.id, row.org_id, row.owner_id, row.status, row.slack_channel_id,
                 row.thread_ts, row.alert_record_id, created, updated, row.closed_at,
                 origin, row.starter_id, row.name, started, row.trigger_class, row.trigger_source),
            ).fetchone()
        return _investigation(inserted)

    def list_investigations(
        self,
        org_id: str,
        *,
        limit: int = 50,
        cursor: tuple[datetime, str] | None = None,
    ) -> tuple[list[InvestigationRecord], tuple[datetime, str] | None]:
        cols = ", ".join(INVESTIGATION_COLUMNS)
        clauses = ["org_id = %s"]
        params: list = [org_id]
        if cursor is not None:
            cursor_ts, cursor_id = cursor
            clauses.append("(created_at, id) < (%s, %s)")
            params.extend([cursor_ts, cursor_id])
        params.append(limit + 1)
        sql = (
            f"SELECT {cols} FROM investigations"
            f" WHERE {' AND '.join(clauses)}"
            " ORDER BY created_at DESC, id DESC"
            " LIMIT %s"
        )
        with self.db.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        items = [_investigation(row) for row in rows[:limit]]
        next_cursor = None
        if len(rows) > limit and items:
            last = items[-1]
            next_cursor = (last.created_at or datetime.min.replace(tzinfo=timezone.utc), last.id)
        return items, next_cursor
