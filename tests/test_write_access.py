from unittest.mock import Mock

import pytest
from app import messages, policy
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, alerts, create_org, investigations, proposals, write_access
from app.store.audit import list_audit_events

ORG = DEFAULT_ORG_ID
ACTION = "rebuild_price_cache"
FIX = {"action": ACTION, "target": "orders-sync", "reason": "Cached prices are stale."}
ADMIN = "U_ADMIN"
CONNECTION = "f07fd78b-bedb-4267-9cb5-f39013d97853"


def test_write_defaults_are_off_and_guardrail_wins():
    store = MemoryStore()
    other = create_org(store, "other")["id"]
    assert write_access.get_settings(store, ORG, ACTION) == write_access.WriteSettings(False, False, False, False)
    options = {"write_settings_store": store, "alert_connection_id": CONNECTION}
    assert policy.check("request", ACTION, ORG, **options).reason == "org_write_disabled"
    write_access.set_write_access(store, ORG, True, actor_id=ADMIN)
    assert policy.check("request", ACTION, ORG, **options).reason == "connection_write_disabled"
    write_access.set_alert_write_enabled(store, ORG, CONNECTION, True, actor_id=ADMIN)
    assert policy.check("request", ACTION, ORG, **options).reason == "action_not_allowlisted"
    write_access.set_action_allowed(store, ORG, ACTION, True, actor_id=ADMIN)
    assert policy.check("request", ACTION, ORG, **options).requires_approval
    write_access.set_action_blocked(store, ORG, ACTION, True, actor_id=ADMIN)
    assert policy.check("request", ACTION, ORG, **options).reason == "action_guardrail_blocked"
    assert write_access.get_settings(store, other, ACTION, CONNECTION) == write_access.WriteSettings(
        False, False, False, False,
    )
    rows = list_audit_events(store, ORG)
    assert {row["payload"]["setting"] for row in rows} == {
        "write_access", "write_enabled", "action_allowlist", "action_guardrails",
    }
    assert all(row["actor_id"] == ADMIN and row["payload"]["enabled"] is True for row in rows)
    with pytest.raises(ValueError, match="non-empty"):
        write_access.set_action_blocked(store, ORG, " ", True, actor_id=ADMIN)
    assert len(list_audit_events(store, ORG)) == 4


@pytest.mark.parametrize(("settings", "notice"), [
    ("org_write_disabled", "Write access is off"),
    ("connection_write_disabled", "Write access is off"),
    ("action_not_allowlisted", "Routed to normal review: this action is not on"),
    ("action_guardrail_blocked", "Routed to normal review: an organization guardrail"),
])
def test_fix_recommendation_has_no_controls(settings, notice):
    _, blocks = messages.fix_proposal_message(FIX, "p1", write_refusal=settings)
    assert notice in str(blocks)
    assert FIX["reason"] in str(blocks)
    assert ACTION in str(blocks)
    assert not any(block["type"] == "actions" or "accessory" in block for block in blocks)


def test_read_only_investigation_posts_recommendation_without_filing_approval(monkeypatch):
    store = MemoryStore()
    flow = Flow(Mock(), "UBOT", "BBOT", EventLog(store=store), store=store)
    post = Mock(return_value="1.2")
    monkeypatch.setattr(flow, "post_for_investigation", post)
    monkeypatch.setattr(flow, "update_summary", Mock())
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    result = flow._run_propose_fix_step("C1", inv["id"], {"fix": FIX}, "", {"ok": True}, {})
    assert result["reason"] == "org_write_disabled"
    assert proposals.list_proposals(store, ORG) == []
    assert FIX["reason"] in str(post.call_args.args[2])
    assert "approve_fix" not in str(post.call_args.args[2])


@pytest.mark.parametrize("revoke", ["block", "unallow", "org", "connection"])
def test_click_rechecks_live_write_settings(revoke, approvers, monkeypatch):
    store = MemoryStore()
    slack = Mock()
    slack.users_info.return_value = {"user": {"id": ADMIN, "name": "admin"}}
    flow = Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store)
    execute = Mock()
    monkeypatch.setattr(flow, "execute", execute)
    post = Mock(return_value="1.2")
    monkeypatch.setattr(flow, "post_for_investigation", post)
    monkeypatch.setattr(flow, "update_summary", Mock())
    alert = alerts.put_memory_alert(store, {
        "org_id": ORG, "connection_id": CONNECTION, "source_id": "a", "fingerprint": "fp",
        "action": "fire", "alert_time": None,
    })
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1", alert_record_id=alert["id"])
    write_access.set_write_access(store, ORG, True, actor_id=ADMIN)
    write_access.set_alert_write_enabled(store, ORG, CONNECTION, True, actor_id=ADMIN)
    write_access.set_action_allowed(store, ORG, ACTION, True, actor_id=ADMIN)
    result = flow._run_propose_fix_step("C1", inv["id"], {"fix": FIX}, "", {"ok": True}, {})
    proposal_id = result["proposal_id"]
    assert proposal_id is not None
    assert "approve_fix" in str(post.call_args.args[2])

    if revoke == "block":
        write_access.set_action_blocked(store, ORG, ACTION, True, actor_id=ADMIN)
    elif revoke == "unallow":
        write_access.set_action_allowed(store, ORG, ACTION, False, actor_id=ADMIN)
    elif revoke == "org":
        write_access.set_write_access(store, ORG, False, actor_id=ADMIN)
    else:
        write_access.set_alert_write_enabled(store, ORG, CONNECTION, False, actor_id=ADMIN)

    flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": ADMIN}}, approve=True)
    execute.assert_not_called()
    assert proposals.get_proposal(store, ORG, proposal_id)["state"] == "needs_approval"
    assert "approve_fix" not in str(slack.chat_update.call_args)
