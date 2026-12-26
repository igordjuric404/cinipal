"""One approval path for Slack, web, and the future Teams adapter (M18)."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from . import audit
from . import messages as M
from .actor import ActorResult
from .store import proposals
from .store.db import now_utc

if TYPE_CHECKING:
    from .flow import Flow


@dataclass(frozen=True)
class Actor:
    id: str
    identity: ActorResult
    name: str = ""


@dataclass(frozen=True)
class Decision:
    state: str
    message: str = ""


class Surface(Protocol):
    """A Teams adapter renders a request and delegates its clicks to approve or reject."""

    def render_card(self, request: dict) -> object: ...

    def handle_click(self, source: str, actor: Actor, action: str) -> Decision: ...


ActorInput = Actor | Callable[[], Actor | None]
Reply = Callable[[str, str], None]
Ended = Callable[[dict, str, str], None]


def approve(request_id: str, actor: ActorInput, source: str, *, flow: "Flow", reply: Reply | None = None,
            on_ended: Ended | None = None, background: bool = False) -> Decision:
    return _decide(request_id, actor, source, True, flow, reply, on_ended, background)


def reject(request_id: str, actor: ActorInput, source: str, *, flow: "Flow", reply: Reply | None = None,
           on_ended: Ended | None = None) -> Decision:
    return _decide(request_id, actor, source, False, flow, reply, on_ended, False)


def _decide(request_id, actor, source, approve, flow, reply, on_ended, background) -> Decision:
    row = proposals.get_proposal(flow.store, flow.org_id, request_id) if request_id else None
    if row is None:
        return Decision("not_found", "Approval request not found.")
    p = flow._proposal_entry(row)
    cid, ts, fix = p["channel"], p["ts"], p["fix"]
    inv_id = p.get("investigation_id")
    origin = source if source in audit.ORIGINS else "slack"

    def respond(state: str, text: str) -> Decision:
        if reply:
            reply(cid, text)
        return Decision(state, text)

    def ended_decision(text: str) -> Decision:
        if on_ended:
            on_ended(p, request_id, text)
        return Decision("decided", text)

    with flow.lock:
        ended = flow._ended_text(p)
    if ended:
        return ended_decision(ended)
    if p["state"] != "pending":
        return respond("decided", "This approval request has already been decided.")
    now = now_utc()
    if row.get("expires_at") is not None and row["expires_at"] <= now:
        expired = proposals.claim_proposal(flow.store, flow.org_id, request_id, "ended", decided_at=now)
        if expired:
            flow._record_ended_action(expired)
            flow.tasks.closed(request_id, "ended")
        return respond("decided", "This approval request has expired.")

    actor = actor() if callable(actor) else actor
    if actor is None or actor.identity.is_bot:
        return Decision("refused", "Only a verified person can decide an approval request.")
    identity, user_id = actor.identity, actor.id
    allowed = identity.has_role() and identity.can_approve and identity.org_id in (None, flow.org_id)
    refusal = "You do not have permission to decide approval requests."
    if not allowed and reply:
        refusal = flow._refusal_message(identity, action="approve actions")
    if approve:
        check = flow._check_policy(
            "approve", p["plan"], cid=cid, inv_id=inv_id, task_id=inv_id, actor=identity,
            stored_permission=p.get("frozen_permission"), approval_record=row, log_event=False,
        )
        event_data = {**check.to_event_data(), "proposal_id": request_id, "user_id": user_id}
        if check.denied:
            if check.reason.startswith("connection_"):
                flow.events.add(cid, "write_refused", {
                    **check.to_event_data(), "proposal_id": request_id,
                }, investigation_id=inv_id)
            if allowed:
                refusal = f"Approval refused: `{check.tool_id}` is not allowed by policy ({check.reason})."
                if ts:
                    flow.update_quiet(cid, ts, M.fix_proposal_message(
                        fix, request_id, f"*Approval refused: blocked by policy ({check.reason}).*",
                    ))
            decision = respond("refused", refusal)
            flow.events.add(cid, "approval_refused", {
                **event_data, "approve": approve, "source": source, "actor_surface": origin,
            }, investigation_id=inv_id)
            return decision
        flow.events.add(cid, "policy_check", event_data, investigation_id=inv_id)
    elif not allowed:
        decision = respond("refused", refusal)
        flow.events.add(cid, "fix_click_rejected", {
            "proposal_id": request_id, "approve": approve, "source": source,
            "reason": identity.reason or ("role_denied" if identity.mapped else "not_linked"),
        }, investigation_id=inv_id)
        return decision

    state = "approved" if approve else "rejected"
    with flow.lock:
        ended = flow._ended_text(p)
        claimed = None if ended else proposals.claim_proposal(
            flow.store, flow.org_id, request_id, state, decided_by=user_id,
        )
    if ended:
        return ended_decision(ended)
    if claimed is None:
        return respond("decided", "This approval request has already been decided.")

    p = flow._proposal_entry(claimed)
    if p["ts"]:
        decision = f"*{state.title()} by {M.approver_label(user_id)}*"
        if not approve:
            decision += ". No fix will run."
        flow.update_quiet(cid, p["ts"], M.fix_proposal_message(p["fix"], request_id, decision))
    event_data = {
        **flow._action_audit_context(cid, inv_id, approver_id=user_id, origin=origin),
        "approver": identity.user_id or user_id,
        "user_id": user_id, "proposal_id": request_id, "click_source": source, "actor_surface": origin,
    }
    if not approve:
        permission = claimed["permission_at_request"] or event_data["permission"]
        event_data.update(permission=permission, identity="shared" if permission == "always_allow" else "user")
        flow.events.add(cid, "approval_rejected", event_data, investigation_id=inv_id,
                        action_request=claimed, action_outcome="not_applied")
        flow.tasks.closed(request_id, "denied")
        return Decision(state)
    flow.events.add(cid, "fix_approved", {
        **event_data, "user_name": actor.name, "permission": check.permission.value, "identity": check.identity,
    }, investigation_id=inv_id, action_request=claimed, action_outcome="pending")
    task = flow.tasks.fix_task(request_id)
    run, args = (flow.tasks.approved, (task,)) if task else (flow.execute, (cid, p, request_id, user_id))
    if background:
        flow.start(run, *args)
    else:
        run(*args)
    return Decision(state)
