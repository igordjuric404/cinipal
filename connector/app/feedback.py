"""Slack thumbs-up and thumbs-down feedback capture for investigations and chat answers (M10-13).

Feedback is quality data stored per investigation (with re-investigation lineage) and never
modifies memory, knowledge, or agent state.
"""

import json

from slack_sdk.errors import SlackApiError

from . import messages as M
from .store import feedback as store_feedback
from .store import investigations as store_investigations

FEEDBACK_UP_ACTION = M.FEEDBACK_UP_ACTION
FEEDBACK_DOWN_ACTION = M.FEEDBACK_DOWN_ACTION
FEEDBACK_MODAL_CALLBACK = M.FEEDBACK_MODAL_CALLBACK
FEEDBACK_DESC_BLOCK = M.FEEDBACK_DESC_BLOCK
FEEDBACK_DESC_ACTION = M.FEEDBACK_DESC_ACTION
feedback_modal_view = M.feedback_modal_view


class FeedbackHandler:
    """Handles feedback_up / feedback_down button clicks and feedback_modal submissions."""

    def __init__(self, flow):
        self.flow = flow

    def _is_human(self, user_id: str, *, team_id: str = "") -> tuple[bool, str]:
        """Any human channel member may vote (D15); bot users are ignored."""
        if not user_id:
            return False, "no user id"
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            return False, why
        if actor is not None and actor.is_bot:
            return False, "the user is a bot"
        return True, ""

    def _resolve_investigation_id(self, cid: str, raw_inv_id: str) -> str:
        if raw_inv_id:
            return raw_inv_id
        if cid:
            with self.flow.lock:
                inv_id = self.flow.investigations.get((cid, ""))
            if inv_id:
                return inv_id
            for inv in store_investigations.list_investigations(self.flow.store, self.flow.org_id):
                if inv.get("slack_channel_id") == cid:
                    return inv["id"]
        return ""

    def _ignored(
        self,
        cid: str,
        what: str,
        inv_id: str,
        user_id: str,
        reason: str,
        source: str,
    ) -> None:
        print(f"feedback {what} on {inv_id or cid} ignored: {reason}", flush=True)
        self.flow.events.add(
            cid or inv_id,
            "feedback_click_ignored",
            {
                "what": what,
                "investigation_id": inv_id,
                "user_id": user_id,
                "reason": reason,
                "source": source,
            },
            investigation_id=inv_id or None,
        )

    def on_click(self, body: dict, direction: str) -> None:
        """Handle feedback_up or feedback_down button click. Runs in a thread after ack()."""
        action = (body.get("actions") or [{}])[0]
        raw_inv_id, session_id = M.parse_feedback_value(action.get("value"))
        cid = (
            (body.get("channel") or {}).get("id")
            or (body.get("container") or {}).get("channel_id")
            or ""
        )
        message_ts = (
            (body.get("container") or {}).get("message_ts")
            or (body.get("message") or {}).get("ts")
            or ""
        )
        user_id = (body.get("user") or {}).get("id", "")
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        source = body.get("_cinipal_click_source", "slack")

        inv_id = self._resolve_investigation_id(cid, raw_inv_id)
        if not inv_id:
            return self._ignored(cid, direction, "", user_id, "unknown investigation id", source)

        ok, why = self._is_human(user_id, team_id=team_id)
        if not ok:
            return self._ignored(cid, direction, inv_id, user_id, why, source)

        if session_id is None:
            with self.flow.lock:
                session_id = self.flow.session_rows.get(inv_id)

        if direction == "up":
            self._save_signal(
                cid=cid,
                inv_id=inv_id,
                session_id=session_id,
                user_id=user_id,
                direction="up",
                description=None,
                click_source=source,
            )
            return

        if direction == "down":
            existing = store_feedback.get_user_feedback(
                self.flow.store, self.flow.org_id, inv_id, user_id
            )
            initial_desc = (
                existing["description"]
                if existing and existing.get("direction") == "down" and existing.get("description")
                else ""
            )
            view = M.feedback_modal_view(
                inv_id,
                session_id=session_id,
                channel_id=cid,
                message_ts=message_ts,
                initial_description=initial_desc,
            )
            opened_ok, error = True, ""
            try:
                self.flow.client.views_open(trigger_id=body.get("trigger_id") or "", view=view)
            except SlackApiError as e:
                opened_ok, error = False, str((e.response or {}).get("error") or e)
            except Exception as e:
                opened_ok, error = False, M.redact(e)[:300]
            self.flow.events.add(
                cid or inv_id,
                "feedback_modal_opened",
                {
                    "investigation_id": inv_id,
                    "session_id": session_id,
                    "user_id": user_id,
                    "source": source,
                    "ok": opened_ok,
                    "error": error,
                    "view": view,
                },
                investigation_id=inv_id,
            )
            return

        self._ignored(cid, direction, inv_id, user_id, f"invalid direction: {direction}", source)

    def on_submit(self, ack, body: dict, view: dict) -> None:
        """Handle feedback_modal view_submission. Runs in Bolt's listener: ack() immediately."""
        view = view or {}
        raw_meta = str(view.get("private_metadata") or "")
        inv_id, session_id = M.parse_feedback_value(raw_meta)
        cid = ""
        if raw_meta.startswith("{"):
            try:
                meta = json.loads(raw_meta)
                if isinstance(meta, dict):
                    cid = str(meta.get("channel_id") or "").strip()
            except ValueError:
                pass
        user_id = (body.get("user") or {}).get("id", "")
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        source = body.get("_cinipal_view_source", "slack")
        values = (view.get("state") or {}).get("values") or {}
        description = str(
            ((values.get(FEEDBACK_DESC_BLOCK) or {}).get(FEEDBACK_DESC_ACTION) or {}).get("value")
            or ""
        )

        if not inv_id:
            ack(
                response_action="errors",
                errors={FEEDBACK_DESC_BLOCK: "Unknown investigation. Nothing was saved."},
            )
            return self._ignored(cid, "down_submit", "", user_id, "unknown investigation id", source)

        if not description.strip():
            ack(
                response_action="errors",
                errors={
                    FEEDBACK_DESC_BLOCK: (
                        "Please describe what was wrong. A description is required for thumbs down."
                    )
                },
            )
            return self._ignored(cid, "down_submit", inv_id, user_id, "empty description", source)

        ack()
        self.flow.start(
            self._submitted,
            cid,
            inv_id,
            session_id,
            user_id,
            team_id,
            description,
            source,
        )

    def _submitted(
        self,
        cid: str,
        inv_id: str,
        session_id: str | None,
        user_id: str,
        team_id: str,
        description: str,
        source: str,
    ) -> None:
        ok, why = self._is_human(user_id, team_id=team_id)
        if not ok:
            return self._ignored(cid, "down_submit", inv_id, user_id, why, source)
        self._save_signal(
            cid=cid,
            inv_id=inv_id,
            session_id=session_id,
            user_id=user_id,
            direction="down",
            description=description,
            click_source=source,
        )

    def _save_signal(
        self,
        *,
        cid: str,
        inv_id: str,
        session_id: str | None,
        user_id: str,
        direction: str,
        description: str | None,
        click_source: str,
    ) -> None:
        previous = store_feedback.get_user_feedback(
            self.flow.store, self.flow.org_id, inv_id, user_id
        )
        try:
            row = store_feedback.record_feedback(
                self.flow.store,
                self.flow.org_id,
                inv_id,
                user_id=user_id,
                direction=direction,
                source="slack_button",
                description=description,
                session_id=session_id,
            )
        except store_feedback.FeedbackValidationError as e:
            return self._ignored(cid, direction, inv_id, user_id, str(e), click_source)
        except Exception as e:
            return self._ignored(cid, direction, inv_id, user_id, M.redact(e)[:300], click_source)

        replaced = previous is not None and previous["id"] != row["id"]
        self.flow.events.add(
            cid or inv_id,
            "feedback_recorded",
            {
                "feedback_id": row["id"],
                "investigation_id": inv_id,
                "session_id": row["session_id"],
                "user_id": user_id,
                "direction": row["direction"],
                "source": row["source"],
                "replaced_feedback_id": previous["id"] if replaced else None,
                "click_source": click_source,
            },
            investigation_id=inv_id,
        )
        if cid and user_id:
            if direction == "up":
                note = "Updated your feedback to thumbs up." if replaced else "Thanks for the thumbs-up feedback."
            else:
                note = (
                    "Updated your feedback to thumbs down. Your note was recorded."
                    if replaced
                    else "Thanks for the feedback. Your note was recorded."
                )
            self.flow.ephemeral(cid, user_id, note)
