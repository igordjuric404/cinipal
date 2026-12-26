"""M10-14: the Reinvestigate button on a root cause message runs the same alert again."""

from . import messages as M
from .store import events as store_events
from .store import investigations as store_investigations
from .store import ledger as store_ledger
from .store import sessions as store_sessions

ENDED_TEXT = "This incident has ended."
RUNNING_TEXT = "An investigation of this alert is already running. Nothing new was started."
UNKNOWN_TEXT = "I could not find the alert of that investigation. Nothing was started."
RUNNING_STATUSES = ("running", "follow_up_running")


class Reinvestigator:
    def __init__(self, flow):
        self.flow = flow
        self.channels: set[str] = set()  # channels with a re-run in progress

    def on_click(self, body: dict) -> None:
        """Handle the `reinvestigate` button. Runs in a thread after ack()."""
        flow = self.flow
        action = (body.get("actions") or [{}])[0]
        parent_id = action.get("value") or ""
        click_id = body.get("trigger_id") or action.get("action_ts") or ""
        cid = (body.get("channel") or {}).get("id") or (body.get("container") or {}).get("channel_id") or ""
        user = body.get("user") or {}
        user_id = user.get("id", "")
        team_id = (body.get("team") or {}).get("id") or user.get("team_id") or ""

        profile, actor, why = flow.resolve_slack_actor(user_id, team_id=team_id)
        if profile is None or (actor is not None and actor.is_bot):
            print(f"reinvestigate click ignored: {why or 'the user is a bot'}", flush=True)
            return
        if actor is not None and not (actor.mapped and actor.has_role()):
            return self._refuse(cid, user_id, parent_id, flow._refusal_message(actor, action="start an investigation"))

        with flow.lock:
            busy = cid in self.channels
            self.channels.add(cid)
        if busy:
            return self._refuse(cid, user_id, parent_id, RUNNING_TEXT)
        try:
            self._start(cid, parent_id, click_id, user_id, actor)
        except Exception as e:
            flow.fail(cid, "I could not start the reinvestigation.", str(e))
        finally:
            with flow.lock:
                self.channels.discard(cid)

    def _start(self, cid: str, parent_id: str, click_id: str, user_id: str, actor) -> None:
        flow = self.flow
        started = store_events.list_events(
            flow.store, flow.org_id, incident_id=cid, event_type="reinvestigate_started"
        )
        if click_id and any(row["data"].get("click_id") == click_id for row in started):
            return

        invs = store_investigations.list_investigations(flow.store, flow.org_id, slack_channel_id=cid)
        parent = next((inv for inv in invs if inv["id"] == parent_id), None)
        if parent is None:
            return self._refuse(cid, user_id, parent_id, UNKNOWN_TEXT)
        if self._ended(cid, parent):
            return self._refuse(cid, user_id, parent_id, ENDED_TEXT)
        for inv in invs:
            session = store_sessions.get_latest_session(flow.store, flow.org_id, inv["id"])
            if session and session["status"] in RUNNING_STATUSES:
                return self._refuse(cid, user_id, parent_id, RUNNING_TEXT)
        alert_text = next(
            (
                entry["payload"].get("text")
                for entry in store_ledger.list_ledger_entries(flow.store, flow.org_id, parent_id, kind="message")
                if entry["payload"].get("role") == "alert"
            ),
            None,
        )
        if not alert_text:
            return self._refuse(cid, user_id, parent_id, UNKNOWN_TEXT)

        flow.events.add(
            cid,
            "reinvestigate_started",
            {"click_id": click_id, "user_id": user_id, "parent_investigation_id": parent_id},
            investigation_id=parent_id,
        )
        flow.run_incident(
            cid,
            flow.channel_name(cid),
            rerun={"parent_id": parent_id, "alert_text": alert_text, "user_id": user_id, "actor": actor},
        )

    def _ended(self, cid: str, parent: dict) -> bool:
        """The judge incident ended or was reset, or the investigation was closed."""
        flow = self.flow
        with flow.lock:
            if cid in flow.ended_channels:
                return True
        return parent.get("closed_at") is not None or bool(
            store_events.list_events(flow.store, flow.org_id, incident_id=cid, event_type="proposals_ended")
        )

    def _refuse(self, cid: str, user_id: str, parent_id: str, text: str) -> None:
        self.flow.events.add(
            cid, "reinvestigate_refused", {"user_id": user_id, "investigation_id": parent_id, "reason": M.redact(text)}
        )
        self.flow.ephemeral(cid, user_id, text)
