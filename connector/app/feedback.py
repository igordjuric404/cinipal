"""Thumbs feedback on investigation reports and chat answers (M10-13).

The buttons only write rows in the feedback table. Feedback is quality data: this module
never writes memory, knowledge, instructions or agent state.
"""

import json
import uuid

from slack_sdk.errors import SlackApiError

from .messages import feedback_value, redact
from .store import feedback as store_feedback
from .store import sessions as store_sessions

MODAL_CALLBACK = "feedback_modal"
DESCRIPTION_BLOCK = "feedback_description"
DESCRIPTION_ACTION = "feedback_description_input"
MAX_DESCRIPTION = 2000


def parse_payload(raw: str) -> dict:
    """Decode a feedback button or modal payload. Bad input gives an empty dict."""
    try:
        value = json.loads(str(raw or ""))
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def modal_view(investigation_id: str, session_id: str | None = None) -> dict:
    """The thumbs-down modal. The description is required in Slack and again on submit."""
    return {
        "type": "modal",
        "callback_id": MODAL_CALLBACK,
        "private_metadata": feedback_value(investigation_id, session_id),
        "title": {"type": "plain_text", "text": "What was wrong?"},
        "submit": {"type": "plain_text", "text": "Send feedback"},
        "close": {"type": "plain_text", "text": "Cancel"},
        "blocks": [
            {"type": "context", "elements": [{
                "type": "mrkdwn",
                "text": "Your thumbs-down is stored against this investigation. It does not change memory or knowledge."}]},
            {"type": "input", "block_id": DESCRIPTION_BLOCK,
             "label": {"type": "plain_text", "text": "Description"},
             "element": {"type": "plain_text_input", "action_id": DESCRIPTION_ACTION, "multiline": True,
                         "max_length": MAX_DESCRIPTION,
                         "placeholder": {"type": "plain_text", "text": "Tell us what was wrong"}}},
        ],
    }


class Feedback:
    """Slack feedback clicks and modal submissions. Instances are owned by Flow."""

    def __init__(self, flow):
        self.flow = flow

    def human(self, user_id: str, *, team_id: str = "") -> tuple[dict | None, str]:
        """Validate that the voter is a real Slack human. Any human channel member may vote."""
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            return None, why
        if actor is not None and actor.is_bot:
            return None, "the user is a bot"
        return user, ""

    def ignored(self, cid: str, what: str, user_id: str, why: str, source: str,
                investigation_id: str | None = None) -> None:
        print(f"feedback {what} ignored: {why}", flush=True)
        try:
            self.flow.events.add(cid, "feedback_click_ignored", {
                "what": what, "user_id": user_id, "reason": why, "source": source,
            }, investigation_id=investigation_id)
        except Exception as e:
            print(f"feedback ignore event failed: {redact(e)}", flush=True)

    def _payload_investigation(self, body: dict) -> tuple[dict, str, str | None, str, str, str]:
        action = (body.get("actions") or [{}])[0]
        payload = parse_payload(action.get("value"))
        investigation_id = str(payload.get("investigation_id") or "")
        session_id = str(payload.get("session_id") or "") or None
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id", "")
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_cinipal_click_source", "slack")
        return payload, investigation_id, session_id, cid, user_id, source

    def on_click(self, body: dict, direction: str) -> None:
        """feedback_up writes at once; feedback_down only opens the required-description modal."""
        _payload, investigation_id, session_id, cid, user_id, source = self._payload_investigation(body)
        if not investigation_id:
            return self.ignored(cid, direction, user_id, "the button has no investigation id", source)
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        user, why = self.human(user_id, team_id=team_id)
        if not user:
            return self.ignored(cid, direction, user_id, why, source, investigation_id)
        expected_cid = self.investigation_channel(investigation_id)
        if cid and expected_cid and cid != expected_cid:
            return self.ignored(cid, direction, user_id, "the feedback button does not belong to this channel",
                                source, investigation_id)
        if direction == "down":
            return self.open_modal(body, investigation_id, session_id, cid, user_id, source)
        self.record(cid, investigation_id, session_id, user_id, "up", None, source)

    def open_modal(self, body: dict, investigation_id: str, session_id: str | None,
                   cid: str, user_id: str, source: str) -> None:
        view = modal_view(investigation_id, session_id)
        ok, error = True, ""
        try:
            self.flow.client.views_open(trigger_id=body.get("trigger_id") or "", view=view)
        except SlackApiError as e:
            ok, error = False, str((e.response or {}).get("error") or e)
        except Exception as e:
            ok, error = False, redact(e)[:300]
        # The view is logged too: with the test hook the trigger is synthetic, but the modal
        # payload can still be submitted through the same hook.
        self.flow.events.add(cid, "feedback_modal_opened", {
            "investigation_id": investigation_id, "user_id": user_id, "source": source,
            "ok": ok, "error": error, "view": view,
        }, investigation_id=investigation_id)

    def on_submit(self, ack, body: dict, view: dict) -> None:
        """view_submission of the thumbs-down modal. Empty descriptions are rejected before ack."""
        view = view or {}
        payload = parse_payload(view.get("private_metadata"))
        investigation_id = str(payload.get("investigation_id") or "")
        session_id = str(payload.get("session_id") or "") or None
        user_id = (body.get("user") or {}).get("id", "")
        source = body.get("_cinipal_view_source", "slack")
        values = (view.get("state") or {}).get("values") or {}
        description = str(((values.get(DESCRIPTION_BLOCK) or {}).get(DESCRIPTION_ACTION) or {}).get("value") or "")
        cid = self.investigation_channel(investigation_id)
        if not investigation_id:
            ack(response_action="errors", errors={DESCRIPTION_BLOCK: "This feedback target is unknown. Nothing was saved."})
            return self.ignored(cid, "submit", user_id, "the modal has no investigation id", source)
        if not description.strip():
            ack(response_action="errors", errors={DESCRIPTION_BLOCK: "A description is required for thumbs down."})
            return self.ignored(cid, "submit", user_id, "empty description", source, investigation_id)
        ack()
        self.flow.start(self._submitted, investigation_id, session_id, user_id, description, source)

    def _submitted(self, investigation_id: str, session_id: str | None, user_id: str,
                   description: str, source: str) -> None:
        cid = self.investigation_channel(investigation_id)
        user, why = self.human(user_id)
        if not user:
            return self.ignored(cid, "submit", user_id, why, source, investigation_id)
        self.record(cid, investigation_id, session_id, user_id, "down", description, source)

    def investigation_channel(self, investigation_id: str) -> str:
        """Best-effort channel lookup for events and ephemeral replies."""
        with self.flow.lock:
            items = list(self.flow.investigations.items())
        for (cid, _thread_ts), inv_id in items:
            if inv_id == investigation_id:
                return cid
        try:
            from .store import investigations as store_investigations
            row = store_investigations.get_investigation(self.flow.store, self.flow.org_id, investigation_id)
            return (row or {}).get("slack_channel_id") or ""
        except Exception:
            return ""

    def record(self, cid: str, investigation_id: str, session_id: str | None, user_id: str,
               direction: str, description: str | None, source: str) -> dict | None:
        """Write the signal. An ended or reset investigation is still a valid target."""
        if description is not None:
            description = redact(description)[:MAX_DESCRIPTION].strip()
        if session_id:
            try:
                uuid.UUID(session_id)
            except (TypeError, ValueError):
                session_id = None
            else:
                session = store_sessions.get_session(self.flow.store, self.flow.org_id, session_id)
                if not session or session.get("investigation_id") != investigation_id:
                    session_id = None
        try:
            row = store_feedback.record_feedback(
                self.flow.store,
                self.flow.org_id,
                investigation_id=investigation_id,
                session_id=session_id,
                user_id=user_id,
                direction=direction,
                description=description,
                source="slack_button",
            )
        except Exception as e:
            error = redact(e)[:500]
            try:
                self.flow.events.add(cid, "feedback_failed", {
                    "user_id": user_id, "direction": direction, "error": error, "source": source,
                }, investigation_id=investigation_id)
            except Exception as event_error:
                print(f"feedback failure event failed: {redact(event_error)}", flush=True)
            if cid and user_id:
                self.flow.ephemeral(cid, user_id, "I could not save your feedback. Please try again.")
            print(f"feedback write failed: {error}", flush=True)
            return None

        self.flow.events.add(cid, "feedback_recorded", {
            "feedback_id": row["id"], "user_id": user_id, "direction": direction,
            "source": row["source"], "click_source": source, "created": row["created"],
            "replaced": row["replaced"], "session_id": row.get("session_id"),
        }, investigation_id=investigation_id)
        if cid and user_id:
            word = "updated" if row["replaced"] else "recorded"
            self.flow.ephemeral(cid, user_id, f"Thanks. Your feedback was {word}.")
        return row
