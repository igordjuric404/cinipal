"""Investigation-to-issue matching, creation proposals and unlink clicks (M10-12)."""

import json
import os
import re
import uuid

from . import messages as M
from .store import events as store_events
from .store import issues as store_issues
from .store import proposals as store_proposals

ISSUE_CREATE_ACTION = "issue_create"
DEFAULT_MATCH_THRESHOLD = 0.65


def configured_threshold() -> float:
    raw = os.environ.get("ISSUE_MATCH_THRESHOLD", "").strip()
    if not raw:
        return DEFAULT_MATCH_THRESHOLD
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_MATCH_THRESHOLD
    return min(1.0, max(0.0, value))


def issue_title(summary: str, component: str) -> str:
    """A short human title derived deterministically from the root-cause summary."""
    text = re.sub(r"\s+", " ", str(summary or "")).strip()
    sentence = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0] if text else ""
    title = sentence.rstrip(".!?") or f"Recurring problem in {component or 'unknown component'}"
    return title[:97].rstrip() + "..." if len(title) > 100 else title


def payload_from_result(body: dict) -> dict:
    rc = body.get("root_cause") or {}
    summary = str(rc.get("summary") or "").strip()
    component = str(rc.get("component") or "").strip()
    return {
        "title": issue_title(summary, component),
        "component": component,
        "root_cause_summary": summary,
    }


class IssueLinker:
    """Small workflow object owned by Flow. It keeps issue matching out of the agent."""

    def __init__(self, flow, threshold: float | None = None):
        self.flow = flow
        self.threshold = configured_threshold() if threshold is None else threshold

    def match_and_link(self, cid: str, investigation_id: str, body: dict) -> dict | None:
        """Link this investigation to the best matching open issue, if it is over threshold."""
        payload = payload_from_result(body)
        if not payload["component"] or not payload["root_cause_summary"]:
            return None
        issue, score = store_issues.match_open_issue(
            self.flow.store,
            self.flow.org_id,
            component=payload["component"],
            root_cause_summary=payload["root_cause_summary"],
            threshold=self.threshold,
        )
        if issue is None:
            return None
        reason = (
            f"component {payload['component']} matched; root-cause similarity "
            f"{score:.3f} >= threshold {self.threshold:.3f}"
        )
        link = store_issues.link_issue(
            self.flow.store,
            self.flow.org_id,
            issue_id=issue["id"],
            investigation_id=investigation_id,
            match_reason=reason,
            linked_by="agent",
        )
        return {"issue": issue, "link": link, "score": score, "match_reason": reason}

    def propose_create(self, cid: str, investigation_id: str, body: dict, root_cause_ts: str) -> str | None:
        """Post and persist an issue_create proposal. No issue row exists yet."""
        payload = payload_from_result(body)
        if not payload["component"] or not payload["root_cause_summary"]:
            return None
        for row in store_proposals.list_proposals(
            self.flow.store, self.flow.org_id, investigation_id=investigation_id, state="pending"
        ):
            if row["action"] == ISSUE_CREATE_ACTION:
                return row["id"]

        proposal_id = "issue-prop-" + uuid.uuid4().hex[:12]
        ts = self.flow.post(cid, M.issue_create_message(payload, proposal_id))
        params = dict(payload)
        params["root_cause_message_ts"] = root_cause_ts
        row = store_proposals.create_proposal(
            self.flow.store,
            self.flow.org_id,
            proposal_id=proposal_id,
            investigation_id=investigation_id,
            slack_channel_id=cid,
            slack_ts=ts,
            action=ISSUE_CREATE_ACTION,
            target=payload["component"],
            params=params,
            reason=f"No open issue in component {payload['component']} reached the match threshold.",
            state="pending",
        )
        with self.flow.lock:
            self.flow.proposals[proposal_id] = self.flow._proposal_entry(row)
        self.flow.events.add(cid, "issue_create_proposed", {
            "proposal_id": proposal_id,
            "component": payload["component"],
            "title": payload["title"],
            "message_ts": ts,
        }, investigation_id=investigation_id)
        return proposal_id

    def execute_create(self, cid: str, p: dict, proposal_id: str, user_id: str) -> None:
        """Publish an approved issue_create proposal, then link this investigation to the issue."""
        investigation_id = p.get("investigation_id")
        payload = dict(p.get("issue") or {})
        store_proposals.update_proposal_state(self.flow.store, self.flow.org_id, proposal_id, "publishing")

        existing, score = store_issues.match_open_issue(
            self.flow.store,
            self.flow.org_id,
            component=str(payload.get("component") or ""),
            root_cause_summary=str(payload.get("root_cause_summary") or ""),
            threshold=self.threshold,
        )
        created = existing is None
        if created:
            issue = store_issues.create_issue(
                self.flow.store,
                self.flow.org_id,
                title=str(payload.get("title") or issue_title(str(payload.get("root_cause_summary") or ""), "")),
                component=str(payload.get("component") or ""),
                root_cause_summary=str(payload.get("root_cause_summary") or ""),
            )
            reason = f"created from approved issue_create proposal {proposal_id}"
        else:
            issue = existing
            reason = (
                f"approved proposal {proposal_id} matched the existing issue; "
                f"root-cause similarity {score:.3f} >= threshold {self.threshold:.3f}"
            )

        if investigation_id:
            link = store_issues.link_issue(
                self.flow.store,
                self.flow.org_id,
                issue_id=issue["id"],
                investigation_id=investigation_id,
                match_reason=reason,
                linked_by="agent",
            )
        else:
            link = None
        store_proposals.update_proposal_state(self.flow.store, self.flow.org_id, proposal_id, "published")
        if created:
            self.flow.events.add(cid, "issue_created", {
                "issue_id": issue["id"],
                "proposal_id": proposal_id,
                "title": issue.get("title"),
                "component": issue.get("component"),
                "approved_by": user_id,
            }, investigation_id=investigation_id)
        if link:
            self.flow.events.add(cid, "issue_linked", {
                "issue_id": issue["id"],
                "investigation_id": investigation_id,
                "title": issue.get("title"),
                "match_reason": reason,
                "linked_by": "agent",
                "proposal_id": proposal_id,
            }, investigation_id=investigation_id)
            self.show_on_root_cause(cid, investigation_id, issue)
        decision = f"*Approved by <@{user_id}>*. Issue {'created' if created else 'matched'} and linked."
        self.flow.update_quiet(cid, p["ts"], M.issue_create_message(payload, proposal_id, decision))

    def show_on_root_cause(self, cid: str, investigation_id: str, issue: dict | None) -> None:
        """Re-render the stored root-cause message with (or, for unlink, without) its issue line."""
        rows = store_events.list_events(
            self.flow.store,
            self.flow.org_id,
            investigation_id=investigation_id,
            event_type="root_cause_posted",
        )
        if not rows:
            return
        data = rows[-1].get("data") or {}
        ts = data.get("message_ts")
        result = data.get("result")
        if not ts or not isinstance(result, dict):
            return
        self.flow.update_quiet(
            cid,
            ts,
            M.root_cause_message(
                result,
                data.get("seen_before"),
                issue,
                investigation_id=investigation_id,
                session_id=data.get("feedback_session_id"),
            ),
        )

    def on_unlink_click(self, body: dict) -> None:
        """A person's unlink click: remove the active link and record who removed it."""
        action = (body.get("actions") or [{}])[0]
        try:
            value = json.loads(action.get("value") or "{}")
        except ValueError:
            value = {}
        issue_id = str(value.get("issue_id") or "")
        investigation_id = str(value.get("investigation_id") or "")
        cid = (body.get("channel") or {}).get("id") or ""
        user_id = (body.get("user") or {}).get("id", "")
        if not issue_id or not investigation_id or not cid:
            return
        team_id = (body.get("team") or {}).get("id") or (body.get("user") or {}).get("team_id") or ""
        user, actor, why = self.flow.resolve_slack_actor(user_id, team_id=team_id)
        if user is None:
            print(f"issue unlink ignored: {why}", flush=True)
            return
        if actor is not None:
            if actor.is_bot:
                print("issue unlink ignored: bot actor refused", flush=True)
                return
            if not actor.has_role() or not actor.can_approve:
                reason = actor.reason or ("role_denied" if actor.mapped else "not_linked")
                self.flow.ephemeral(cid, user_id, self.flow._refusal_message(actor, action="unlink issues"))
                self.flow.events.add(cid, "issue_unlink_rejected", {
                    "issue_id": issue_id,
                    "investigation_id": investigation_id,
                    "reason": reason,
                }, investigation_id=investigation_id)
                return

        removed = store_issues.unlink_issue(
            self.flow.store,
            self.flow.org_id,
            issue_id=issue_id,
            investigation_id=investigation_id,
        )
        if removed is None:
            print(f"issue unlink ignored: no link {issue_id}/{investigation_id}", flush=True)
            return
        self.flow.events.add(cid, "issue_unlinked", {
            "issue_id": issue_id,
            "investigation_id": investigation_id,
            "user_id": user_id,
            "user_name": user.get("real_name") or user.get("name", ""),
        }, investigation_id=investigation_id)
        self.show_on_root_cause(cid, investigation_id, None)
        self.flow.ephemeral(cid, user_id, "Issue unlinked.")
