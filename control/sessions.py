"""Web session rules: start, look up, end, and the server-side provider refresh."""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidTag

from .oidc import OidcClient, OidcRejected, OidcUnavailable, Tokens
from .security import hash_token, new_token, seal, unseal
from .settings import Settings
from .store import AuthStore, User, WebSession

log = logging.getLogger("cinipal.control")

REFRESH_RETRY = timedelta(minutes=1)
Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SessionService:
    def __init__(self, settings: Settings, store: AuthStore, oidc: OidcClient, clock: Clock = utc_now):
        self.settings = settings
        self.store = store
        self.oidc = oidc
        self.clock = clock

    def start_session(
        self, user: User, tokens: Tokens | None = None, *, auth_method: str = "oidc"
    ) -> tuple[str, WebSession]:
        """Create a session and return ``(plain_token, session)``. Only the hash is stored."""
        token = new_token()
        now = self.clock()
        session_id = str(uuid.uuid4())
        sealed, due = None, None
        # Without a key-encryption key the refresh token is dropped, never stored in the clear.
        if tokens and tokens.refresh_token and self.settings.kek:
            sealed = seal(self.settings.kek, tokens.refresh_token, session_id)
            due = now + timedelta(seconds=tokens.expires_in)
        session = WebSession(
            id=session_id, org_id=user.org_id, user_id=user.id, token_hash=hash_token(token),
            created_at=now, last_seen_at=now,
            expires_at=now + min(self.settings.session_ttl, self.settings.session_max),
            refresh_token_enc=sealed, refresh_due_at=due, auth_method=auth_method,
        )
        self.store.add_session(session)
        return token, session

    def start(self, user: User, tokens: Tokens | None = None, *, auth_method: str = "oidc") -> str:
        """Create a session and return its token. Only the hash is stored."""
        token, _ = self.start_session(user, tokens, auth_method=auth_method)
        return token

    def current(self, token: str | None) -> tuple[WebSession, User] | None:
        if not token:
            return None
        return self.store.touch_session(hash_token(token), self.clock(), self.settings.session_ttl,
                                        self.settings.session_max)

    def end(self, session: WebSession) -> None:
        self.store.revoke_session(session.org_id, session.id, self.clock())

    def refresh_due(self) -> None:
        """Refresh provider tokens that ran out. A provider that refuses ends the session."""
        if not self.settings.kek:
            return
        for session in self.store.claim_due_refreshes(self.clock(), REFRESH_RETRY):
            try:
                old = unseal(self.settings.kek, session.refresh_token_enc, session.id)
                tokens = self.oidc.refresh(old)
            except (OidcRejected, InvalidTag):
                log.info("session %s ended: the provider refused the refresh", session.id)
                self.end(session)
                continue
            except OidcUnavailable:
                log.warning("session %s: provider refresh failed, will retry", session.id)
                continue
            sealed = seal(self.settings.kek, tokens.refresh_token or old, session.id)
            self.store.save_refresh(session.org_id, session.id, sealed,
                                    self.clock() + timedelta(seconds=tokens.expires_in))
