"""Unit tests for M03-11: approver rules, chat confirmation fallback, and PagerDuty approval."""

from unittest.mock import MagicMock

import pytest
from app.actor import ActorResult
from app.policy import InMemoryPolicyStore, PolicyDecision, approver_denial_reason, can_approve, check
from app.store import DEFAULT_ORG_ID, proposals
from connectors.store import InMemoryConnectionStore
from conftest import enable_fix_writes
from test_slack_identity import FakeActorClient, _make_flow, _seed_pending_proposal
from tools.registry import InMemoryToolRegistry, ToolKind

ORG = DEFAULT_ORG_ID


def person_actor(**overrides) -> ActorResult:
    values = {
        "mapped": True,
        "is_bot": False,
        "user_id": "user-1",
        "org_id": ORG,
        "email": "person@example.test",
        "role": "admin",
        "permissions": ("investigations.run", "actions.policy"),
        "can_approve": True,
        "principal_kind": "person",
        "slack_confirmed": True,
    }
    values.update(overrides)
    return ActorResult(**values)


# ---------- policy.can_approve: person, role, bot, org, and confirmation matrix ----------


@pytest.mark.parametrize(("role", "expected"), [("admin", True), ("member", True), ("viewer", False)])
def test_can_approve_requires_admin_or_member_role(role, expected):
    request = {"org_id": ORG, "requester_user_id": "someone-else"}
    assert can_approve(person_actor(role=role), request) is expected


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"is_bot": True, "role": "admin"}, "bot"),
        ({"principal_kind": "service_account"}, "not_person"),
        ({"mapped": False, "can_approve": False, "role": None, "reason": "not_linked"}, "not_linked"),
        ({"org_id": "00000000-0000-4000-8000-000000000002"}, "wrong_org"),
        ({"role": "viewer"}, "no_run_right"),
        ({"can_approve": False}, "missing_action_rights"),
    ],
)
def test_can_approve_refuses_non_people_bots_unlinked_wrong_org_and_missing_rights(overrides, reason):
    actor = person_actor(**overrides)
    assert approver_denial_reason(actor, {"org_id": ORG}) == reason
    assert can_approve(actor, {"org_id": ORG}) is False


def test_can_approve_accepts_the_people_row_shape():
    row = {
        "org_id": ORG,
        "id": "person-1",
        "role": "member",
        "slack_user_id": "U_PERSON",
        "slack_confirmed_at": "2026-12-26T09:00:00+00:00",
    }
    assert can_approve(row, {"org_id": ORG}, surface="slack", require_confirmed_slack=True) is True
    assert can_approve(
        {**row, "slack_confirmed_at": None}, {"org_id": ORG}, surface="slack", require_confirmed_slack=True
    ) is False


def test_requester_is_not_special_cased():
    viewer_requester = person_actor(user_id="requester-1", role="viewer")
    member_other = person_actor(user_id="member-2", role="member")
    request = {"org_id": ORG, "requester_user_id": "requester-1"}
    assert can_approve(viewer_requester, request) is False
    assert can_approve(member_other, request) is True


def test_slack_confirmation_is_required_only_for_chat_surfaces():
    unconfirmed = person_actor(slack_confirmed=False)
    confirmed = person_actor(slack_confirmed=True)
    request = {"org_id": ORG}

    assert approver_denial_reason(
        unconfirmed, request, surface="slack", require_confirmed_slack=True
    ) == "slack_unconfirmed"
    assert can_approve(unconfirmed, request, surface="slack", require_confirmed_slack=True) is False
    assert can_approve(confirmed, request, surface="slack", require_confirmed_slack=True) is True
    # Browser/API approvals are already behind sign-in and the Admin/Member route guard.
    assert can_approve(unconfirmed, request, surface="web", require_confirmed_slack=True) is True
    assert can_approve(unconfirmed, request, surface="api", require_confirmed_slack=True) is True


# ---------- PagerDuty always needs a person, even under always_allow ----------


def _pagerduty_policy_world():
    connections = InMemoryConnectionStore()
    pd_connection = connections.create_connection(
        ORG, "pagerduty prod", "pagerduty", (), {}, access_level="read_write"
    )
    registry = InMemoryToolRegistry()
    pd_tool = registry.register({
        "org_id": ORG,
        "connection_id": pd_connection.id,
        "name": "pagerduty_acknowledge_incident",
        "kind": ToolKind.WRITE,
    })
    policies = InMemoryPolicyStore()
    policies.set_policy(ORG, pd_tool.name, "always_allow", set_by="admin-1")
    return connections, pd_connection, registry, pd_tool, policies


def test_pagerduty_always_allow_is_downgraded_to_approval_and_requires_a_person():
    _connections, connection, registry, tool, policies = _pagerduty_policy_world()
    common = {
        "policies": policies,
        "registry": registry,
        "connection": connection,
        "connection_store": _connections,
    }

    request_result = check("request", tool, ORG, **common)
    assert request_result.decision is PolicyDecision.NEEDS_APPROVAL
    assert request_result.reason == "pagerduty_requires_approval"

    unapproved = check("run", tool, ORG, actor=person_actor(), approved=False, **common)
    assert unapproved.decision is PolicyDecision.DENY
    assert unapproved.reason == "approval_required"

    approved = check("run", tool, ORG, actor=person_actor(), approved=True, **common)
    assert approved.decision is PolicyDecision.ALLOW
    assert approved.reason == "approved"

    bot = check("run", tool, ORG, actor=person_actor(is_bot=True, role="admin"), approved=True, **common)
    service = check(
        "run", tool, ORG, actor=person_actor(principal_kind="service_account"), approved=True, **common
    )
    bare_worker_id = check("run", tool, ORG, actor="worker-service-1", approved=True, **common)
    assert bot.denied and service.denied and bare_worker_id.denied
    assert bare_worker_id.reason == "pagerduty_requires_person"


def test_non_pagerduty_always_allow_still_runs_without_prior_approval():
    connections = InMemoryConnectionStore()
    connection = connections.create_connection(
        ORG, "orders-sync", "orders-sync", (), {}, access_level="read_write"
    )
    registry = InMemoryToolRegistry()
    tool = registry.register({
        "org_id": ORG,
        "connection_id": connection.id,
        "name": "ordinary_write",
        "kind": ToolKind.WRITE,
    })
    policies = InMemoryPolicyStore()
    policies.set_policy(ORG, tool.name, "always_allow", set_by="admin-1")

    common = {"policies": policies, "registry": registry, "connection": connection, "connection_store": connections}
    assert check("request", tool, ORG, **common).decision is PolicyDecision.ALLOW
    assert check("run", tool, ORG, actor=person_actor(), approved=False, **common).decision is PolicyDecision.ALLOW


# ---------- Slack clicks: refusal event, fallback link, and first-decision behavior ----------


def _click_world(tmp_path, mapping):
    users = {
        uid: {
            "id": uid,
            "team_id": "T1",
            "is_bot": uid == "U_BOT",
            "real_name": uid,
            "profile": {"email": f"{uid.lower()}@example.test"},
        }
        for uid in set(mapping) | {"U_BOT", "U_UNLINKED"}
    }
    actor_client = FakeActorClient(mapping)
    flow, client, store, _db = _make_flow(tmp_path, users=users, actor_client=actor_client)
    flow.require_confirmed_slack_approval = True
    flow.public_url = "https://cinipal.example.test"
    flow.execute = MagicMock()
    enable_fix_writes(store)
    _seed_pending_proposal(store, pid="prop-1")
    return flow, client, store


def _click(flow, user_id="U_MEMBER"):
    flow.on_click(
        {"actions": [{"value": "prop-1"}], "user": {"id": user_id}, "team": {"id": "T1"}},
        approve=True,
    )


def _approval_refusals(flow, cid="CINC1"):
    return [event for event in flow.events.get(cid) if event["type"] == "approval_refused"]


def test_confirmed_person_click_runs_exactly_once(tmp_path):
    flow, _client, store = _click_world(tmp_path, {"U_MEMBER": person_actor()})

    _click(flow)
    _click(flow)

    assert flow.execute.call_count == 1
    assert proposals.get_proposal(store, ORG, "prop-1")["state"] in ("running", "executed", "failed")
    assert _approval_refusals(flow) == []


def test_unconfirmed_slack_click_gets_web_link_and_no_execution(tmp_path):
    flow, client, store = _click_world(tmp_path, {"U_MEMBER": person_actor(slack_confirmed=False)})

    _click(flow)

    assert flow.execute.call_count == 0
    assert proposals.get_proposal(store, ORG, "prop-1")["state"] == "needs_approval"
    assert len(client.ephemerals) == 1
    text = client.ephemerals[0]["text"]
    assert "https://cinipal.example.test/approve/prop-1" in text
    [refused] = _approval_refusals(flow)
    assert refused["data"]["reason"] == "slack_unconfirmed"
    assert refused["data"]["outcome"] == "denied"
    assert refused["data"]["actor"] == "user-1"
    assert refused["data"]["user_id"] == "U_MEMBER"


def test_unlinked_slack_click_gets_web_link_and_is_logged(tmp_path):
    flow, client, store = _click_world(tmp_path, {})

    _click(flow, "U_UNLINKED")

    assert flow.execute.call_count == 0
    assert proposals.get_proposal(store, ORG, "prop-1")["state"] == "needs_approval"
    assert len(client.ephemerals) == 1
    assert "/approve/prop-1" in client.ephemerals[0]["text"]
    [refused] = _approval_refusals(flow)
    assert refused["data"]["reason"] == "not_linked"
    assert refused["data"]["user_id"] == "U_UNLINKED"


def test_bot_click_is_refused_and_logged_without_execution(tmp_path):
    flow, client, store = _click_world(tmp_path, {})

    _click(flow, "U_BOT")

    assert flow.execute.call_count == 0
    assert proposals.get_proposal(store, ORG, "prop-1")["state"] == "needs_approval"
    [refused] = _approval_refusals(flow)
    assert refused["data"]["reason"] == "bot"
    assert refused["data"]["outcome"] == "denied"
    assert refused["data"]["user_id"] == "U_BOT"


def test_wrong_role_click_is_refused_and_request_stays_pending(tmp_path):
    flow, _client, store = _click_world(tmp_path, {"U_MEMBER": person_actor(role="viewer")})

    _click(flow)

    assert flow.execute.call_count == 0
    assert proposals.get_proposal(store, ORG, "prop-1")["state"] == "needs_approval"
    [refused] = _approval_refusals(flow)
    assert refused["data"]["reason"] == "no_run_right"


def test_slack_confirmation_is_checked_again_immediately_before_execution(tmp_path):
    flow, _client, _store = _click_world(tmp_path, {"U_MEMBER": person_actor(slack_confirmed=False)})

    unresolved = flow._run_actor("U_MEMBER")
    assert unresolved.mapped is False
    assert unresolved.reason == "slack_unconfirmed"

    flow.actor_client.mapping["U_MEMBER"] = person_actor(slack_confirmed=True)
    resolved = flow._run_actor("U_MEMBER")
    assert resolved.mapped is True
    assert resolved.role == "admin"
