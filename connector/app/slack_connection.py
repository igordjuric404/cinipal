"""Slack auto-join fallback and connected-state health check (M11-05, REQ-SLK-002, REQ-INT-089)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from .slack_scopes import SLACK_BOT_SCOPES, slack_auto_join_enabled
from .store.db import now_utc, to_iso

JOIN_FALLBACK_ERRORS: frozenset[str] = frozenset(
    {
        "not_in_channel",
        "method_not_supported_for_channel_type",
        "missing_scope",
    }
)

MANUAL_INVITE_MESSAGE = "invite @cinipal to keep investigating"
SLACK_STATUSES: tuple[str, ...] = ("connected", "unhealthy", "not_connected")


def _extract_slack_error(exc: Exception) -> str:
    resp = getattr(exc, "response", None)
    if isinstance(resp, dict) and resp.get("error"):
        return str(resp["error"])
    if resp is not None and hasattr(resp, "get"):
        err = resp.get("error")
        if err:
            return str(err)
    text = str(exc)
    for code in JOIN_FALLBACK_ERRORS:
        if code in text:
            return code
    return text or exc.__class__.__name__


class SlackJoinManager:
    """Manages conversations.join with SLACK_AUTO_JOIN and manual-invite fallback."""

    def __init__(self, *, auto_join: bool | None = None) -> None:
        self.auto_join = slack_auto_join_enabled() if auto_join is None else bool(auto_join)
        self.channel_states: dict[str, str] = {}
        self._manual_invite_posted: set[str] = set()

    def join_channel(
        self,
        client: Any,
        channel_id: str,
        *,
        post_fn: Callable[[str, str], Any] | None = None,
    ) -> dict[str, Any]:
        if not self.auto_join:
            return {"joined": False, "status": "auto_join_disabled", "channel_id": channel_id}

        try:
            resp = client.conversations_join(channel=channel_id)
            if isinstance(resp, dict) and resp.get("ok") is False:
                err = str(resp.get("error") or "join_failed")
                if err in JOIN_FALLBACK_ERRORS:
                    return self._handle_fallback(client, channel_id, err, post_fn=post_fn)
                raise RuntimeError(f"conversations.join failed: {err}")
        except Exception as exc:
            err = _extract_slack_error(exc)
            if err in JOIN_FALLBACK_ERRORS:
                return self._handle_fallback(client, channel_id, err, post_fn=post_fn)
            raise

        self.channel_states[channel_id] = "joined"
        return {"joined": True, "status": "joined", "channel_id": channel_id}

    def _handle_fallback(
        self,
        client: Any,
        channel_id: str,
        error_code: str,
        *,
        post_fn: Callable[[str, str], Any] | None = None,
    ) -> dict[str, Any]:
        self.channel_states[channel_id] = "needs_manual_invite"
        posted = False
        if channel_id not in self._manual_invite_posted:
            self._manual_invite_posted.add(channel_id)
            if post_fn is not None:
                post_fn(channel_id, MANUAL_INVITE_MESSAGE)
                posted = True
            elif hasattr(client, "chat_postMessage"):
                try:
                    client.chat_postMessage(channel=channel_id, text=MANUAL_INVITE_MESSAGE)
                    posted = True
                except Exception:
                    posted = False
        return {
            "joined": False,
            "status": "needs_manual_invite",
            "error": error_code,
            "posted_instruction": posted,
            "channel_id": channel_id,
        }

    def mark_manually_invited(self, channel_id: str) -> None:
        self.channel_states[channel_id] = "joined"


def upsert_slack_connection(
    store: Any,
    org_id: str,
    *,
    team_id: str,
    bot_user_id: str,
    scopes: list[str],
    status: str,
    last_health_at: datetime | None,
    last_error: str | None,
) -> dict[str, Any]:
    if status not in SLACK_STATUSES:
        raise ValueError(f"invalid slack connection status: {status!r}")
    ts = (last_health_at or now_utc()).astimezone(timezone.utc)

    if store.is_memory:
        with store.db.lock:
            row = {
                "org_id": org_id,
                "team_id": team_id,
                "bot_user_id": bot_user_id,
                "scopes": list(scopes),
                "status": status,
                "last_health_at": to_iso(ts),
                "last_error": last_error,
            }
            store.db.slack_connections[(org_id, team_id)] = row
            return dict(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO slack_connections (
                org_id, team_id, bot_user_id, scopes, status, last_health_at, last_error, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, team_id) DO UPDATE SET
                bot_user_id = EXCLUDED.bot_user_id,
                scopes = EXCLUDED.scopes,
                status = EXCLUDED.status,
                last_health_at = EXCLUDED.last_health_at,
                last_error = EXCLUDED.last_error,
                updated_at = EXCLUDED.updated_at
            RETURNING org_id, team_id, bot_user_id, scopes, status, last_health_at, last_error
            """,
            (org_id, team_id, bot_user_id, list(scopes), status, ts, last_error, ts),
        ).fetchone()
    return {
        "org_id": str(row["org_id"]),
        "team_id": row["team_id"],
        "bot_user_id": row["bot_user_id"],
        "scopes": list(row["scopes"] or []),
        "status": row["status"],
        "last_health_at": to_iso(row["last_health_at"]) if row["last_health_at"] else None,
        "last_error": row["last_error"],
    }


def get_slack_connection(store: Any, org_id: str, *, team_id: str) -> dict[str, Any]:
    if store.is_memory:
        with store.db.lock:
            row = store.db.slack_connections.get((org_id, team_id))
            if row is not None:
                return dict(row)
        return {
            "org_id": org_id,
            "team_id": team_id,
            "bot_user_id": "",
            "scopes": list(SLACK_BOT_SCOPES),
            "status": "not_connected",
            "last_health_at": None,
            "last_error": None,
        }

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, team_id, bot_user_id, scopes, status, last_health_at, last_error
            FROM slack_connections
            WHERE org_id = %s AND team_id = %s
            """,
            (org_id, team_id),
        ).fetchone()
    if row is None:
        return {
            "org_id": org_id,
            "team_id": team_id,
            "bot_user_id": "",
            "scopes": list(SLACK_BOT_SCOPES),
            "status": "not_connected",
            "last_health_at": None,
            "last_error": None,
        }
    return {
        "org_id": str(row["org_id"]),
        "team_id": row["team_id"],
        "bot_user_id": row["bot_user_id"],
        "scopes": list(row["scopes"] or []),
        "status": row["status"],
        "last_health_at": to_iso(row["last_health_at"]) if row["last_health_at"] else None,
        "last_error": row["last_error"],
    }


def check_slack_health(
    client: Any,
    *,
    socket_connected: bool,
    store: Any = None,
    org_id: str | None = None,
    team_id: str = "",
    bot_user_id: str = "",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run Slack health check (auth.test + socket + conversations.list/channels:read)."""
    ts = (now or now_utc()).astimezone(timezone.utc)
    errors: list[str] = []
    resolved_team = team_id
    resolved_bot = bot_user_id

    # 1. auth.test
    try:
        auth = client.auth_test()
        if not isinstance(auth, dict) or not auth.get("ok", True):
            errors.append(f"auth.test failed: {auth.get('error', 'not_ok') if isinstance(auth, dict) else 'invalid'}")
        else:
            resolved_team = str(auth.get("team_id") or resolved_team)
            resolved_bot = str(auth.get("user_id") or resolved_bot)
    except Exception as exc:
        errors.append(f"auth.test failed: {_extract_slack_error(exc)}")

    # 2. Socket Mode connected
    if not socket_connected:
        errors.append("socket_mode disconnected")

    # 3. conversations.list (channels:read)
    try:
        listed = client.conversations_list(limit=1)
        if not isinstance(listed, dict) or not listed.get("ok", True):
            errors.append(
                f"conversations.list failed: {listed.get('error', 'not_ok') if isinstance(listed, dict) else 'invalid'}"
            )
    except Exception as exc:
        errors.append(f"conversations.list failed: {_extract_slack_error(exc)}")

    status = "connected" if not errors else "unhealthy"
    last_error = "; ".join(errors) if errors else None
    result = {
        "status": status,
        "ok": status == "connected",
        "team_id": resolved_team,
        "bot_user_id": resolved_bot,
        "scopes": list(SLACK_BOT_SCOPES),
        "last_health_at": to_iso(ts),
        "last_error": last_error,
    }
    if store is not None and org_id is not None:
        upsert_slack_connection(
            store,
            org_id,
            team_id=resolved_team or "default",
            bot_user_id=resolved_bot,
            scopes=list(SLACK_BOT_SCOPES),
            status=status,
            last_health_at=ts,
            last_error=last_error,
        )
    return result
