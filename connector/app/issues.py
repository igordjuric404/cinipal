"""Link an investigation to an issue, or propose a new one for a person to approve (M10-12, REQ-WF-122)."""

import uuid

from . import issue_match
from . import messages as M
from .store import issues as store_issues


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


class Issues:
    def __init__(self, flow):
        self.flow = flow
        self.store = flow.store
        self.org_id = flow.org_id
        self.threshold = issue_match.threshold_from_env()

    def _match(self, proposal: dict, candidates: list[dict]) -> tuple[dict, str] | None:
        m = issue_match.find_match(
            proposal["component"], proposal["root_cause_summary"], candidates, self.threshold
        )
        return (m.issue, m.reason) if m else None

    def after_root_cause(self, cid: str, inv_id: str, body: dict, rc_ts: str | None, rc_message: tuple) -> None:
        """Never raises: a problem here must not turn a finished investigation into a failed one."""
        try:
            self._link_or_propose(cid, inv_id, body, rc_ts, rc_message)
        except Exception as e:
            self._failed(cid, inv_id, "match", e)

    def _failed(self, cid: str, inv_id: str | None, step: str, error: Exception) -> None:
        print(f"issue {step} failed: {M.redact(error)}", flush=True)
        try:
            self.flow.events.add(
                cid, "issue_failed", {"step": step, "error": M.redact(error)[:500]}, investigation_id=inv_id
            )
        except Exception as e:
            print(f"could not log issue_failed: {M.redact(e)}", flush=True)

    def _link_or_propose(self, cid: str, inv_id: str, body: dict, rc_ts: str | None, rc_message: tuple) -> None:
        rc = body.get("root_cause") or {}
        component = str(rc.get("component") or "").strip()
        summary = M.redact(str(rc.get("summary") or "")).strip()
        if not component or not summary:
            return
        candidates = store_issues.list_unresolved_issues(self.store, self.org_id, component)
        match = issue_match.find_match(component, summary, candidates, self.threshold)
        if match:
            store_issues.link_investigation(
                self.store, self.org_id, match.issue["id"], inv_id, match_reason=match.reason, linked_by="agent"
            )
            self.flow.events.add(cid, "issue_linked", {
                "issue_id": match.issue["id"], "match_reason": match.reason, "linked_by": "agent",
            }, investigation_id=inv_id)
            if rc_ts:
                self.flow.update_quiet(
                    cid, rc_ts, M.with_issue_block(rc_message, M.issue_link_block(match.issue, inv_id))
                )
            return
        prop = store_issues.create_proposal(
            self.store,
            self.org_id,
            investigation_id=inv_id,
            slack_channel_id=cid,
            root_cause_ts=rc_ts or "",
            title=issue_match.title_from_summary(summary),
            component=component,
            root_cause_summary=summary,
        )
        ts = self.flow.post(cid, M.issue_proposal_message(prop), proactive=True)
        if ts:
            store_issues.set_proposal_ts(self.store, self.org_id, prop["id"], ts)
        self.flow.events.add(cid, "issue_proposed", {
            "issue_proposal_id": prop["id"], "component": component, "message_ts": ts,
        }, investigation_id=inv_id)

    def _may_decide(self, body: dict, cid: str, inv_id: str, user_id: str) -> bool:
        """Any member of the org may decide on an issue. Bots and unlinked users may not."""
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            print(f"issue click ignored: {why}", flush=True)
            return False
        if actor is None or (actor.has_role() and not actor.is_bot):
            return True
        if not actor.is_bot:
            self.flow.ephemeral(cid, user_id, self.flow._refusal_message(actor, action="change issues"))
        self.flow.events.add(cid, "issue_click_rejected", {
            "reason": actor.reason or ("role_denied" if actor.mapped else "not_linked"),
        }, investigation_id=inv_id)
        return False

    def on_proposal_click(self, body: dict, approve: bool) -> None:
        """Runs in a thread after ack()."""
        proposal_id = (body.get("actions") or [{}])[0].get("value", "")
        user_id = (body.get("user") or {}).get("id", "")
        prop = store_issues.get_proposal(self.store, self.org_id, proposal_id) if _is_uuid(proposal_id) else None
        if prop is None or prop["state"] != "proposed":
            print(f"click on issue proposal {proposal_id} ignored: not pending", flush=True)
            return
        cid, inv_id = prop["slack_channel_id"], prop["investigation_id"]
        if not self._may_decide(body, cid, inv_id, user_id):
            return
        ts = (body.get("container") or {}).get("message_ts") or prop["slack_ts"]
        try:
            if approve:
                decision = self._approve(prop, user_id)
            elif store_issues.reject_proposal(self.store, self.org_id, proposal_id, decided_by=user_id):
                decision = f"*Dismissed by <@{user_id}>*. No issue was created."
                self.flow.events.add(
                    cid, "issue_rejected", {"issue_proposal_id": proposal_id, "user_id": user_id}, investigation_id=inv_id
                )
            else:
                decision = None
        except Exception as e:
            self._failed(cid, inv_id, "decision", e)
            self.flow.ephemeral(cid, user_id, "I could not save this decision. Please try again.")
            return
        if decision and ts:
            self.flow.update_quiet(cid, ts, M.issue_proposal_message(prop, decision))

    def _approve(self, prop: dict, user_id: str) -> str | None:
        cid, inv_id = prop["slack_channel_id"], prop["investigation_id"]
        res = store_issues.approve_proposal(
            self.store, self.org_id, prop["id"], decided_by=user_id, find_match=self._match
        )
        if res is None:
            return None
        issue = res["issue"]
        self.flow.events.add(cid, "issue_created" if res["created"] else "issue_proposal_linked", {
            "issue_proposal_id": prop["id"], "issue_id": issue["id"], "user_id": user_id, "linked_by": "person",
        }, investigation_id=inv_id)
        if prop["root_cause_ts"]:
            self._show_in_root_cause(cid, prop["root_cause_ts"], M.issue_link_block(issue, inv_id))
        if res["created"]:
            return f"*Issue created by <@{user_id}>*"
        return f"*Approved by <@{user_id}>*. Linked to the existing issue: {M._esc(issue['title'])}"

    def on_unlink_click(self, body: dict) -> None:
        """Runs in a thread after ack()."""
        issue_id, _, inv_id = (body.get("actions") or [{}])[0].get("value", "").partition(":")
        user_id = (body.get("user") or {}).get("id", "")
        container = body.get("container") or {}
        cid = (body.get("channel") or {}).get("id") or container.get("channel_id", "")
        if not cid or not _is_uuid(issue_id) or not _is_uuid(inv_id):
            return
        if not self._may_decide(body, cid, inv_id, user_id):
            return
        try:
            if not store_issues.unlink_investigation(self.store, self.org_id, issue_id, inv_id):
                return
        except Exception as e:
            self._failed(cid, inv_id, "unlink", e)
            self.flow.ephemeral(cid, user_id, "I could not remove this link. Please try again.")
            return
        self.flow.events.add(
            cid, "issue_unlinked", {"issue_id": issue_id, "user_id": user_id}, investigation_id=inv_id
        )
        ts = container.get("message_ts") or (body.get("message") or {}).get("ts") or ""
        if ts:
            self._show_in_root_cause(cid, ts, M.issue_unlinked_block(user_id), body.get("message"))

    def _show_in_root_cause(self, cid: str, ts: str, block: dict, message: dict | None = None) -> None:
        """Redraw only the issue line. The rest comes from the message itself, so this works after a restart."""
        try:
            if not (message or {}).get("blocks"):
                found = self.flow.client.conversations_history(channel=cid, latest=ts, inclusive=True, limit=1)
                message = next((m for m in found["messages"] if m.get("ts") == ts), None)
            if not message or not message.get("blocks"):
                raise LookupError(f"message {ts} not found")
            self.flow.update(cid, ts, M.with_issue_block((message.get("text") or "", message["blocks"]), block))
        except Exception as e:
            print(f"could not update the issue line of {ts}: {M.redact(e)}", flush=True)
