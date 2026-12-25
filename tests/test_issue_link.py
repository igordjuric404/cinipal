"""Unit tests for M10-12: deterministic issue matching, linking, creation proposals and unlink."""

import json
import re
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, issues, proposals
from conftest import ROOT

COMPONENT = "database"
SUMMARY = (
    "The database connection pool is exhausted because worker pool orders-writer-12 stopped releasing connections."
)
SIMILAR = "Database connections are exhausted: worker pool orders-writer-99 is not releasing them back to the pool."
DIFFERENT = "A payment webhook signing key rotation is rejecting callbacks with signature failures."


class FakeSlackClient:
    def __init__(self):
        self.posted = []
        self.updated = []
        self.ephemerals = []
        self._n = 0

    def users_info(self, *, user):
        return {"user": {"id": user, "is_bot": False, "real_name": "A Human", "team_id": "T1"}}

    def conversations_join(self, *, channel):
        return {"ok": True}

    def conversations_history(self, *, channel, limit=50):
        return {"messages": []}

    def conversations_info(self, *, channel):
        return {"channel": {"id": channel, "name": "inc-0001-orderssyncerrors"}}

    def chat_postMessage(self, **kwargs):
        self._n += 1
        ts = f"1700000000.{self._n:06d}"
        self.posted.append({**kwargs, "ts": ts})
        return {"ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}


def make_flow(tmp_path):
    store = MemoryStore()
    events = EventLog(str(tmp_path / "events.jsonl"), store=store)
    client = FakeSlackClient()
    flow = Flow(client, "UBOT", "BBOT", events, store=store)
    flow.wait_for_alert = lambda cid: "synthetic alert"
    return flow, client, store


def investigate_result(summary=SUMMARY, component=COMPONENT):
    return {
        "root_cause": {"summary": summary, "component": component, "trigger_component": component},
        "evidence": [],
        "ruled_out": [],
        "seen_before": {"count": 0, "source": "none"},
        "fix": {"action": "none", "target": "orders-sync", "params": {}, "reason": "needs a person"},
        "confidence": "high",
    }


def run_investigation(flow, cid, summary=SUMMARY, component=COMPONENT):
    result = investigate_result(summary, component)

    def fake_agent_turn(channel, turn, status_ts, input_obj, name=None, investigation_id=None, **_kwargs):
        return {"ok": True, "result": result, "session_id": "agent-session-1"}

    flow.agent_turn = fake_agent_turn
    flow.run_incident(cid, "inc-0001-orderssyncerrors")
    inv = investigations.get_by_slack_thread(flow.store, flow.org_id, cid, "")
    assert inv is not None
    return inv


def block_text(message: dict, block_id: str) -> str:
    chunks = []
    for block in message.get("blocks") or []:
        if str(block.get("block_id") or "").startswith(block_id):
            text = block.get("text") or {}
            chunks.append(str(text.get("text") or ""))
    return "\n".join(chunks)


def posted_with_block(client, block_id):
    return [m for m in client.posted if block_text(m, block_id)]


def test_issue_migration_has_required_tables_org_id_status_and_link_shape():
    sql = (ROOT / "db" / "migrations" / "1012_issues.sql").read_text(encoding="utf-8")
    assert re.search(
        r"CREATE TABLE IF NOT EXISTS issues\s*\(.*org_id uuid NOT NULL", sql, re.IGNORECASE | re.DOTALL
    )
    assert re.search(
        r"CREATE TABLE IF NOT EXISTS issue_links\s*\(.*org_id uuid NOT NULL", sql, re.IGNORECASE | re.DOTALL
    )
    for status in ("open", "fix_in_progress", "resolved"):
        assert f"'{status}'" in sql
    assert "PRIMARY KEY (issue_id, investigation_id)" in sql
    assert "linked_by text NOT NULL CHECK (linked_by IN ('agent', 'person'))" in sql


def test_matching_threshold_and_component_mismatch():
    store = MemoryStore()
    issue = issues.create_issue(
        store,
        DEFAULT_ORG_ID,
        title="Pool exhaustion",
        component=COMPONENT,
        root_cause_summary=SUMMARY,
    )

    matched, score = issues.match_open_issue(
        store, DEFAULT_ORG_ID, component=COMPONENT, root_cause_summary=SIMILAR, threshold=0.55
    )
    assert matched is not None and matched["id"] == issue["id"]
    assert 0.55 <= score <= 1.0

    matched, score = issues.match_open_issue(
        store, DEFAULT_ORG_ID, component=COMPONENT, root_cause_summary=DIFFERENT, threshold=0.65
    )
    assert matched is None
    assert score < 0.65

    # The component gate is hard: even identical text in another component cannot match.
    matched, score = issues.match_open_issue(
        store, DEFAULT_ORG_ID, component="payment-webhook", root_cause_summary=SUMMARY, threshold=0.1
    )
    assert matched is None and score == 0.0

    # A fix in progress is still unresolved, so a recurrence links instead of duplicating it.
    issues.update_issue_status(store, DEFAULT_ORG_ID, issue["id"], "fix_in_progress")
    matched, _ = issues.match_open_issue(
        store, DEFAULT_ORG_ID, component=COMPONENT, root_cause_summary=SUMMARY, threshold=0.1
    )
    assert matched is not None and matched["id"] == issue["id"]

    # Resolved issues are not match candidates.
    issues.update_issue_status(store, DEFAULT_ORG_ID, issue["id"], "resolved")
    matched, _ = issues.match_open_issue(
        store, DEFAULT_ORG_ID, component=COMPONENT, root_cause_summary=SUMMARY, threshold=0.1
    )
    assert matched is None


def test_same_component_but_different_cause_does_not_match():
    store = MemoryStore()
    component = "supplier-sync"
    rate_limited = (
        "The feed nordwind-feeds-12 is rate limited, so the supplier sync cannot refresh prices."
    )
    dependency_down = (
        "The feed nordwind-feeds-12 is down, so the supplier sync cannot refresh prices."
    )
    issues.create_issue(
        store,
        DEFAULT_ORG_ID,
        title="Supplier dependency down",
        component=component,
        root_cause_summary=dependency_down,
    )

    matched, score = issues.match_open_issue(
        store,
        DEFAULT_ORG_ID,
        component=component,
        root_cause_summary=rate_limited,
        threshold=0.65,
    )

    assert matched is None
    assert score < 0.65

    impact = " Prices become stale across the shop and customers see old product prices."
    verbose_rate_limited = rate_limited + impact
    verbose_dependency_down = dependency_down + impact
    score = issues.summary_similarity(verbose_rate_limited, verbose_dependency_down)
    assert score < 0.65, "shared impact wording must not hide the different cause words"


def test_link_records_reason_and_relinking_is_idempotent():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID)
    issue = issues.create_issue(
        store, DEFAULT_ORG_ID, title="Pool exhaustion", component=COMPONENT, root_cause_summary=SUMMARY
    )
    reason = "component database matched; root-cause similarity 0.910 >= threshold 0.650"
    first = issues.link_issue(
        store, DEFAULT_ORG_ID, issue_id=issue["id"], investigation_id=inv["id"],
        match_reason=reason, linked_by="agent"
    )
    second = issues.link_issue(
        store, DEFAULT_ORG_ID, issue_id=issue["id"], investigation_id=inv["id"],
        match_reason=reason, linked_by="agent"
    )
    assert first["created"] is True
    assert second["created"] is False
    links = issues.list_issue_links(store, DEFAULT_ORG_ID, issue_id=issue["id"])
    assert len(links) == 1
    assert links[0]["org_id"] == DEFAULT_ORG_ID
    assert links[0]["match_reason"] == reason
    assert links[0]["linked_by"] == "agent"


def test_investigation_without_match_creates_only_a_proposal_then_approval_creates_and_links(tmp_path):
    flow, client, store = make_flow(tmp_path)
    inv = run_investigation(flow, "CINC1")

    assert issues.list_issues(store, DEFAULT_ORG_ID) == []
    rows = proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
    issue_proposals = [row for row in rows if row["action"] == "issue_create"]
    assert len(issue_proposals) == 1
    proposal = issue_proposals[0]
    assert proposal["state"] == "pending"
    assert proposal["org_id"] == DEFAULT_ORG_ID
    assert proposal["params"]["component"] == COMPONENT
    cards = posted_with_block(client, "cinipal_issue_create")
    assert cards, "the issue creation review card was not posted"
    actions = [b for m in cards for b in m.get("blocks") or [] if b.get("type") == "actions"]
    assert any(e.get("action_id") == "approve_issue" for block in actions for e in block.get("elements") or [])

    flow.on_click({"actions": [{"value": proposal["id"]}], "user": {"id": "U-HUMAN"}}, approve=True)

    created = issues.list_issues(store, DEFAULT_ORG_ID)
    assert len(created) == 1
    assert created[0]["org_id"] == DEFAULT_ORG_ID
    assert created[0]["component"] == COMPONENT
    assert created[0]["root_cause_summary"] == SUMMARY
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, proposal["id"])["state"] == "published"
    link = issues.get_link(store, DEFAULT_ORG_ID, issue_id=created[0]["id"], investigation_id=inv["id"])
    assert link is not None
    assert link["linked_by"] == "agent"
    assert proposal["id"] in link["match_reason"]
    assert any("Issue:" in str(call.get("blocks") or []) for call in client.updated)


def test_second_investigation_with_same_root_cause_links_same_open_issue(tmp_path):
    flow, client, store = make_flow(tmp_path)
    first = run_investigation(flow, "CINC1")
    proposal = next(
        row for row in proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=first["id"])
        if row["action"] == "issue_create"
    )
    flow.on_click({"actions": [{"value": proposal["id"]}], "user": {"id": "U-HUMAN"}}, approve=True)
    issue = issues.list_issues(store, DEFAULT_ORG_ID)[0]

    second = run_investigation(flow, "CINC2", SIMILAR)

    assert len(issues.list_issues(store, DEFAULT_ORG_ID)) == 1
    assert issues.get_link(store, DEFAULT_ORG_ID, issue_id=issue["id"], investigation_id=second["id"]) is not None
    assert len(issues.list_issue_links(store, DEFAULT_ORG_ID, issue_id=issue["id"])) == 2
    assert not [
        row for row in proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=second["id"])
        if row["action"] == "issue_create"
    ]
    root_updates = [
        m for m in client.updated
        if m.get("channel") == "CINC2" and block_text(m, "cinipal_root_cause")
    ]
    assert root_updates and "Issue:" in block_text(root_updates[-1], "cinipal_root_cause")
    action_blocks = [b for b in root_updates[-1].get("blocks") or [] if b.get("block_id") == "cinipal_issue_actions"]
    assert action_blocks
    value = json.loads(action_blocks[0]["elements"][0]["value"])
    assert value == {"issue_id": issue["id"], "investigation_id": second["id"]}
    linked_events = [
        ev for ev in flow.events.get("CINC2")
        if ev["type"] == "issue_linked" and ev["data"].get("issue_id") == issue["id"]
    ]
    assert linked_events and "similarity" in linked_events[0]["data"]["match_reason"]
    event_types = [ev["type"] for ev in flow.events.get("CINC2")]
    assert event_types.index("root_cause_posted") < event_types.index("issue_linked")


def test_pending_issue_proposal_can_be_approved_after_a_connector_restart(tmp_path):
    flow, client, store = make_flow(tmp_path)
    inv = run_investigation(flow, "CINC1")
    proposal = next(
        row for row in proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
        if row["action"] == "issue_create"
    )

    restarted = Flow(client, "UBOT", "BBOT", flow.events, store=store)
    restarted.on_click({"actions": [{"value": proposal["id"]}], "user": {"id": "U-HUMAN"}}, approve=True)

    created = issues.list_issues(store, DEFAULT_ORG_ID)
    assert len(created) == 1
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, proposal["id"])["state"] == "published"
    assert issues.get_link(store, DEFAULT_ORG_ID, issue_id=created[0]["id"], investigation_id=inv["id"]) is not None


def test_denied_issue_proposal_creates_no_issue(tmp_path):
    flow, _client, store = make_flow(tmp_path)
    inv = run_investigation(flow, "CINC1")
    proposal = next(
        row for row in proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
        if row["action"] == "issue_create"
    )

    flow.on_click({"actions": [{"value": proposal["id"]}], "user": {"id": "U-HUMAN"}}, approve=False)

    assert issues.list_issues(store, DEFAULT_ORG_ID) == []
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, proposal["id"])["state"] == "denied"
    assert any(ev["type"] == "issue_create_denied" for ev in flow.events.get("CINC1"))


def test_unlink_removes_link_and_records_who_unlinked(tmp_path):
    flow, client, store = make_flow(tmp_path)
    inv = run_investigation(flow, "CINC1")
    proposal = next(
        row for row in proposals.list_proposals(store, DEFAULT_ORG_ID, investigation_id=inv["id"])
        if row["action"] == "issue_create"
    )
    flow.on_click({"actions": [{"value": proposal["id"]}], "user": {"id": "U-HUMAN"}}, approve=True)
    issue = issues.list_issues(store, DEFAULT_ORG_ID)[0]
    value = json.dumps({"issue_id": issue["id"], "investigation_id": inv["id"]}, separators=(",", ":"))

    flow.issues.on_unlink_click({
        "actions": [{"value": value}],
        "channel": {"id": "CINC1"},
        "user": {"id": "U-HUMAN", "team_id": "T1"},
        "team": {"id": "T1"},
    })

    assert issues.get_link(store, DEFAULT_ORG_ID, issue_id=issue["id"], investigation_id=inv["id"]) is None
    events = [ev for ev in flow.events.get("CINC1") if ev["type"] == "issue_unlinked"]
    assert len(events) == 1
    assert events[0]["data"]["user_id"] == "U-HUMAN"
    assert events[0]["data"]["issue_id"] == issue["id"]
    assert client.ephemerals[-1]["text"] == "Issue unlinked."
