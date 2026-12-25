"""Users, web sessions and OIDC login state (db/migrations/0401_web_sign_in.sql).

Session tokens arrive here already hashed. PostgresAuthStore is the real store;
MemoryAuthStore has the same behaviour for tests.
"""

import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol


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


class AuthStore(Protocol):
    def add_login_state(self, row: LoginState, now: datetime) -> None:
        """Save a login and drop expired ones."""

    def take_login_state(self, state: str, browser_hash: str, now: datetime) -> LoginState | None:
        """Delete and return a live login begun by this browser, so a state works once."""

    def upsert_oidc_user(self, org_id: str, issuer: str, subject: str, email: str) -> User: ...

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
        self.logins: dict[str, LoginState] = {}
        self.users: dict[str, User] = {}
        self.sessions: dict[str, WebSession] = {}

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
                " RETURNING id, org_id, email, oidc_issuer, oidc_subject, status",
                (org_id, email, issuer, subject),
            ).fetchone()
        return User(**{**row, "id": str(row["id"]), "org_id": str(row["org_id"])})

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
                " RETURNING s.*, u.email, u.oidc_issuer, u.oidc_subject, u.status",
                {"now": now, "idle": now + ttl, "max_age": max_age, "hash": token_hash},
            ).fetchone()
        if not row:
            return None
        session = _session(row)
        return session, User(session.user_id, session.org_id, row["email"], row["oidc_issuer"],
                             row["oidc_subject"], row["status"])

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
