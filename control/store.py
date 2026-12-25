"""Orgs, users, web sessions, OIDC login state and local login attempts (0401, 0402).

Session tokens arrive here already hashed. Password hashes are Argon2id strings.
PostgresAuthStore is the real store; MemoryAuthStore has the same behaviour for tests.
"""

import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol

DEFAULT_ORG_ID = "00000000-0000-4000-8000-000000000001"
VALID_ROLES = frozenset({"admin", "member"})
VALID_STATUSES = frozenset({"active", "disabled"})


@dataclass(frozen=True)
class Org:
    id: str
    org_id: str
    name: str
    local_sign_in_enabled: bool = False
    oidc_enabled: bool = True
    created_at: datetime | None = None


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


@dataclass(frozen=True)
class LoginAttempt:
    org_id: str
    email_norm: str
    attempted_at: datetime
    succeeded: bool


class AuthStore(Protocol):
    def get_org(self, org_id: str) -> Org | None: ...

    def upsert_org(self, org_id: str, name: str, *, local_sign_in_enabled: bool = False,
                   oidc_enabled: bool = True) -> Org: ...

    def set_org_sign_in(self, org_id: str, *, local_sign_in_enabled: bool | None = None,
                        oidc_enabled: bool | None = None) -> Org | None: ...

    def add_login_state(self, row: LoginState, now: datetime) -> None:
        """Save a login and drop expired ones."""

    def take_login_state(self, state: str, browser_hash: str, now: datetime) -> LoginState | None:
        """Delete and return a live login begun by this browser, so a state works once."""

    def upsert_oidc_user(self, org_id: str, issuer: str, subject: str, email: str) -> User: ...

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


class MemoryAuthStore:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.orgs: dict[str, Org] = {
            DEFAULT_ORG_ID: Org(id=DEFAULT_ORG_ID, org_id=DEFAULT_ORG_ID, name="default",
                                local_sign_in_enabled=False, oidc_enabled=True),
        }
        self.logins: dict[str, LoginState] = {}
        self.users: dict[str, User] = {}
        self.sessions: dict[str, WebSession] = {}
        self.login_attempts: list[LoginAttempt] = []

    def get_org(self, org_id: str) -> Org | None:
        with self.lock:
            return self.orgs.get(org_id)

    def upsert_org(self, org_id: str, name: str, *, local_sign_in_enabled: bool = False,
                   oidc_enabled: bool = True) -> Org:
        with self.lock:
            org = Org(id=org_id, org_id=org_id, name=name,
                      local_sign_in_enabled=local_sign_in_enabled, oidc_enabled=oidc_enabled)
            self.orgs[org_id] = org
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


SESSION_COLUMNS = ("id", "org_id", "user_id", "token_hash", "created_at", "last_seen_at", "expires_at",
                   "revoked_at", "refresh_token_enc", "refresh_due_at")
USER_COLUMNS = "id, org_id, email, oidc_issuer, oidc_subject, status, role, password_hash, last_sign_in_at"
ORG_COLUMNS = "id, org_id, name, local_sign_in_enabled, oidc_enabled, created_at"


def _org(row: dict) -> Org:
    return Org(
        id=str(row["id"]),
        org_id=str(row["org_id"]),
        name=row["name"],
        local_sign_in_enabled=bool(row["local_sign_in_enabled"]),
        oidc_enabled=bool(row["oidc_enabled"]),
        created_at=row.get("created_at"),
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
    )


def _session(row: dict) -> WebSession:
    values = {name: row[name] for name in SESSION_COLUMNS}
    for name in ("id", "org_id", "user_id"):
        values[name] = str(values[name])
    if values["refresh_token_enc"] is not None:
        values["refresh_token_enc"] = bytes(values["refresh_token_enc"])
    return WebSession(**values)


class PostgresAuthStore:
    """`db` is the connector's PostgresStore (one short-lived connection per call)."""

    def __init__(self, db) -> None:
        self.db = db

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
