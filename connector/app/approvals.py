"""One approval path for Slack, web, and the future Teams adapter (M18)."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from control.policy.approval import (
    DENIAL_BOT,
    DENIAL_MISSING_ACTION_RIGHTS,
    DENIAL_NO_RUN_RIGHT,
    DENIAL_NOT_LINKED,
    evaluate_approval,
)

from common.github_identity import CONNECT_GITHUB_MESSAGE, github_signin_path, is_github_write_request

from . import audit
from . import messages as M
from .actions import ActionState
from .actor import ActorResult
from .policy import approver_denial_reason
from .store import oauth_tokens, proposals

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
    return _decide(request_id, actor, source, ActionState.RUNNING, flow, reply, on_ended, background)


def reject(request_id: str, actor: ActorInput, source: str, *, flow: "Flow", reply: Reply | None = None,
           on_ended: Ended | None = None) -> Decision:
    return _decide(request_id, actor, source, ActionState.REJECTED, flow, reply, on_ended, False)


def dismiss(request_id: str, actor: ActorInput, source: str, *, flow: "Flow", reply: Reply | None = None,
            on_ended: Ended | None = None) -> Decision:
    return _decide(request_id, actor, source, ActionState.DISMISSED, flow, reply, on_ended, False)


def _authority_message(flow: "Flow", identity: ActorResult, reason: str, missing: tuple[str, ...] = ()) -> str:
    if reason == DENIAL_BOT:
        text = "Bots cannot approve actions. Use a linked person account."
    elif reason == DENIAL_NO_RUN_RIGHT:
        text = "You need permission to run investigations before you can approve actions."
    elif reason == DENIAL_MISSING_ACTION_RIGHTS:
        needed = f" ({', '.join(missing)})" if missing else ""
        text = f"You do not hold the permissions this action requires{needed}. Contact an admin."
    else:
        text = flow._refusal_message(identity, action="approve actions")
    return f"{text} (reason: {reason})"


def _decide(request_id, actor, source, state, flow, reply, on_ended, background) -> Decision:
    row = proposals.get_proposal(flow.store, flow.org_id, request_id) if request_id else None
    if row is None:
        return Decision("not_found", "Approval request not found.")
    p = flow._proposal_entry(row)
    cid, ts, fix = p["channel"], p["ts"], p["fix"]
    inv_id = p.get("investigation_id")
    origin = source if source in audit.ORIGINS else "slack"
    approve = state == ActionState.RUNNING

    def respond(state: str, text: str) -> Decision:
        if reply:
            reply(cid, text)
        return Decision(state, text)

    def ended_decision(text: str) -> Decision:
        if on_ended:
            on_ended(p, request_id, text)
        return Decision("decided", text)

    def closed_decision(current: dict) -> Decision:
        if current["state"] == ActionState.EXPIRED:
            return respond(ActionState.EXPIRED, "This approval request has expired. "
                           "Propose the action again before it can run.")
        return respond("decided", "This approval request has already been decided.")

    with flow.lock:
        ended = flow._ended_text(p)
    if ended:
        return ended_decision(ended)
    row = flow._expire_if_due(row)
    if row["state"] != ActionState.NEEDS_APPROVAL:
        return closed_decision(row)

    actor = actor() if callable(actor) else actor
    if actor is None:
        identity = ActorResult(mapped=False, is_bot=False, reason=DENIAL_NOT_LINKED)
        user_id = ""
        actor_name = ""
    else:
        identity, user_id = actor.identity, actor.id
        actor_name = actor.name
    chat_click = source not in ("web", "api")
    confirmation_required = bool(
        approve and chat_click and getattr(flow, "require_confirmed_slack_approval", False)
    )
    rule_reason = approver_denial_reason(
        identity, row, surface=source, require_confirmed_slack=confirmation_required,
    )
    approver_id = identity.user_id or user_id
    allowed = identity.has_role() and identity.can_approve and identity.org_id in (None, flow.org_id)
    refusal = "You do not have permission to decide approval requests."
    if not allowed and reply:
        refusal = flow._refusal_message(identity, action="approve actions")

    def refusal_event(reason: str, extra: dict | None = None) -> dict:
        data = {
            "proposal_id": request_id, "approve": approve, "source": source, "actor_surface": origin,
            "stage": "approve" if approve else "decide", "actor": approver_id, "actor_id": approver_id,
            "user_id": user_id, "slack_user_id": user_id if chat_click else None,
            "reason": reason, "approval_denied_reason": reason, "outcome": "denied",
        }
        if extra:
            data.update(extra)
        return data

    def refuse(reason: str, text: str, extra: dict | None = None) -> Decision:
        if approve:
            stored = reason if reason in {"not_linked", "bot", "no_run_right", "missing_action_rights"} else (
                "bot" if reason in ("bot", "not_person") else "not_linked"
            )
            proposals.record_approval_denial(flow.store, flow.org_id, request_id, stored)
        if reply:
            reply(cid, text)
        event_type = "approval_refused" if approve else "fix_click_rejected"
        flow.events.add(cid, event_type, refusal_event(reason, extra), investigation_id=inv_id)
        return Decision("refused", text)

    if confirmation_required and rule_reason in ("slack_unconfirmed", "not_linked", "missing_actor"):
        text = flow.web_approval_message(request_id, linked=identity.mapped)
        return refuse(rule_reason if rule_reason != "missing_actor" else "not_linked", text)
    if rule_reason in ("bot", "not_person"):
        return refuse("bot" if rule_reason == "bot" else rule_reason,
                      _authority_message(flow, identity, DENIAL_BOT if rule_reason == "bot" else rule_reason))

    if approve:
        authority = evaluate_approval(identity, row, flow.tool_registry)
        authority_reason = authority.reason
        if identity.org_id not in (None, flow.org_id):
            authority_reason = DENIAL_NOT_LINKED
        elif authority.allowed and not identity.can_approve:
            authority_reason = DENIAL_NO_RUN_RIGHT
        elif rule_reason == "no_run_right":
            authority_reason = DENIAL_NO_RUN_RIGHT
        if not authority.allowed or not allowed or authority_reason is not None:
            reason = authority_reason or rule_reason or DENIAL_NOT_LINKED
            refusal = _authority_message(flow, identity, reason, authority.missing_permissions)
            return refuse(reason, refusal, {"required_permissions": list(authority.required_permissions)})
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
                        write_refusal=check.reason,
                    ))
            decision = respond("refused", refusal)
            flow.events.add(cid, "approval_refused", {
                **event_data, "approve": approve, "source": source, "actor_surface": origin,
                "reason": check.reason, "outcome": "denied",
            }, investigation_id=inv_id)
            return decision
        flow.events.add(cid, "policy_check", event_data, investigation_id=inv_id)
        if is_github_write_request(row):
            person_id = identity.user_id or user_id
            token = oauth_tokens.lookup_approver_token(
                flow.store, flow.org_id, person_id, user_id, clock=flow._action_clock,
            )
            if not token:
                signin = f"{flow.public_url}{github_signin_path(request_id)}"
                text = CONNECT_GITHUB_MESSAGE
                if chat_click:
                    text = f"{CONNECT_GITHUB_MESSAGE}: <{signin}|Connect GitHub>"
                    if ts:
                        flow.update_quiet(cid, ts, M.fix_proposal_message(fix, request_id, signin_url=signin))
                flow.events.add(cid, "approval_refused", {
                    "proposal_id": request_id, "approve": True, "source": source, "actor_surface": origin,
                    "reason": "github_identity_required", "outcome": "denied", "user_id": user_id,
                }, investigation_id=inv_id)
                return respond("refused", text)
    elif not allowed:
        decision = respond("refused", refusal)
        flow.events.add(cid, "fix_click_rejected", {
            "proposal_id": request_id, "approve": approve, "source": source,
            "reason": identity.reason or ("role_denied" if identity.mapped else "not_linked"),
        }, investigation_id=inv_id)
        return decision

    event_data = {
        **flow._action_audit_context(
            cid, inv_id,
            approver_id=None if state == ActionState.DISMISSED else (identity.user_id or user_id),
            origin=origin,
        ),
        "user_name": actor_name, "click_source": source, "actor_surface": origin,
    }
    if state != ActionState.DISMISSED:
        event_data["approver"] = identity.user_id or user_id
        event_data["approved_by_user_id"] = identity.user_id or user_id
    if approve:
        event_data.update(permission=check.permission.value, identity=check.identity)
    with flow.lock:
        ended = flow._ended_text(p)
        claimed = None if ended else flow._action_transition(
            row, state, user_id, state, data=event_data,
            approved_by_user_id=(identity.user_id or user_id) if approve else None,
        )
    if ended:
        return ended_decision(ended)
    if claimed is None:
        current = proposals.get_proposal(flow.store, flow.org_id, request_id) or row
        return closed_decision(flow._expire_if_due(current))

    p = flow._proposal_entry(claimed)
    label = M.approver_label(user_id)
    if state == ActionState.DISMISSED:
        flow._sync_closed_card(claimed, f"Dismissed by {label}. No fix will run.")
    elif p["ts"]:
        detail = f"Approved by {label}." if approve else f"Rejected by {label}. No fix will run."
        flow.update_quiet(cid, p["ts"], M.fix_proposal_message(p["fix"], request_id, f"*{state.label}.* {detail}"))
    if not approve:
        flow.tasks.closed(request_id, state)
        return Decision(state)
    task = flow.tasks.fix_task(request_id)
    run, args = (flow.tasks.approved, (task,)) if task else (flow.execute, (cid, p, request_id, user_id))
    if background:
        flow.start(run, *args)
    else:
        run(*args)
    return Decision("approved")
