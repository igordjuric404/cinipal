"""Evaluate a page recommendation without changing the upstream rotation."""

from datetime import timedelta
from uuid import NAMESPACE_URL, UUID, uuid5

from ..actions import ActionState
from ..store import decisions, ledger, paging, proposals
from ..store.db import now_utc
from ..store.investigation_start import intake_transaction
from .guard import PagingWriteRefused, guarded_write, paging_write_refusal

PAGING_CLOSE = "pagerduty_resolve"

def approval_refusal(store, org_id, page_id, clock=now_utc):
    refusal = paging_write_refusal(store, org_id, "resolve", paging.get_connection(store, org_id))
    if refusal:
        return refusal
    hold = paging.get_hold(store, org_id, page_id)
    if hold is None or hold["decision"] is not None or hold["timeout_at"] <= clock():
        return "paging_timeout"
    return None


def recommend(store, org_id, investigation_id, *, alert_id, page_id, fired_at, recommendation,
              channel_id=None, clock=now_utc):
    proposal = recommendation if isinstance(recommendation, dict) else {}
    kind = proposal.get("outcome")
    reason = str(proposal.get("reason") or "No recommendation before the investigation ended.")
    refs = proposal.get("evidence_ids") or []
    valid = []
    for ref in refs:
        if not isinstance(ref, str):
            continue
        try:
            citation = ledger.read_citation(store, org_id, investigation_id, str(UUID(ref)))
        except ValueError:
            citation = None
        if citation is not None:
            valid.append(ref)
    if kind == "close" and not valid:
        kind, reason = "escalate", "no cited evidence"
    connection = paging.get_connection(store, org_id) or {}
    shadow = not connection.get("live_enabled")
    approval_id = None
    if kind == "close" and not shadow:
        if channel_id and approval_refusal(store, org_id, page_id, clock) is None:
            approval_id = str(uuid5(NAMESPACE_URL, f"cinipal:{org_id}:{alert_id}:close"))
            kind = None  # The final outcome is recorded by the approval dispatch.
        else:
            kind, reason = "escalate", "The paging close could not be requested. Paging timeout remains active."
    outcome = {
        "close": "would_close" if shadow else "closed",
        "escalate": "would_escalate" if shadow else "escalated",
    }.get(kind, "none")
    criteria = decisions.criteria_at(store, org_id, fired_at)
    with intake_transaction(store):
        row = decisions.record_page_decision(
            store, org_id, investigation_id, alert_id=alert_id, page_id=page_id, decision=outcome,
            reason=reason, evidence_ids=valid, fired_at=fired_at,
            criteria_revision_id=criteria["id"] if criteria else None, approval_request_id=approval_id, clock=clock,
        )
        if row and approval_id:
            proposals.create_proposal(
                store, org_id, proposal_id=approval_id, investigation_id=investigation_id,
                slack_channel_id=channel_id, slack_ts="", action=PAGING_CLOSE, target="paging",
                params={"page_id": page_id}, reason=row["reason"], frozen_permission="needs_approval",
                requested_at=clock(),
            )
    return row


def _finish(store, org_id, proposal_id, page_id, closed, reason, clock):
    with intake_transaction(store):
        outcome = decisions.finish_close(store, org_id, proposal_id, closed, reason, clock())
        if outcome and outcome["decision"] == "closed":
            paging.record_hold_decision(store, org_id, page_id, "close", at=clock())
        return outcome


def dispatch_approved_close(adapter, store, org_id, proposal_id, *, clock=now_utc, recover=False,
                            reconcile_only=False):
    request = proposals.get_proposal(store, org_id, proposal_id)
    if (request is None or request["action"] != PAGING_CLOSE or request["state"] != ActionState.RUNNING
            or not request.get("approved_by_user_id")):
        return None
    page_id = request["params"]["page_id"]
    row = None if reconcile_only else decisions.claim_close(store, org_id, proposal_id, page_id, clock())
    if row is None:
        if not recover:
            return None
        previous = next((item for item in decisions.list_page_decisions(store, org_id, request["investigation_id"])
                         if str(item["approval_request_id"]) == proposal_id and item["page_id"] == page_id), None)
        if previous is None or previous["decision"] != "none":
            return previous
        claimed_at = previous.get("dispatch_claimed_at")
        if claimed_at is None or clock() - claimed_at < timedelta(minutes=2):
            return None
        return reconcile_close(adapter, store, org_id, proposal_id, page_id, clock)
    refusal = approval_refusal(store, org_id, page_id, clock)
    if refusal is None:
        try:
            result = guarded_write(adapter, page_id, "resolve", row["reason"], store=store, org_id=org_id)
            if result.ok and result.changed:
                return _finish(store, org_id, proposal_id, page_id, True, row["reason"], clock)
            refusal = result.reason or "paging write did not complete"
            if refusal.startswith("write_failed_5"):
                return reconcile_close(adapter, store, org_id, proposal_id, page_id, clock)
        except PagingWriteRefused as exc:
            refusal = exc.reason
        except Exception:
            return reconcile_close(adapter, store, org_id, proposal_id, page_id, clock)
    return _finish(store, org_id, proposal_id, page_id, False, refusal, clock)


def reconcile_close(adapter, store, org_id, proposal_id, page_id, clock):
    try:
        status = adapter.page_state(page_id).status
    except Exception:
        return None
    if status == "unknown":
        return None
    closed = status == "resolved"
    reason = "The provider reports the page resolved." if closed else "The provider still shows an open page."
    return _finish(store, org_id, proposal_id, page_id, closed, reason, clock)
