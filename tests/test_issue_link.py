"""M10-12: link investigations to issues, propose new issues, unlink (REQ-WF-122)."""

import os
import uuid

import pytest
from findings_fakes import findings_turn, record_investigation_reads
from app import flow as flow_mod
from app import issue_match
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    audit as store_audit,
    create_org,
    investigations,
    issues,
    migrate,
)
from conftest import ROOT
from test_posting_controls import FakeWebClient

CACHE = "The nightly price import reset the price cache at 14:01:41. Since then the shop serves old prices."
CACHE_AGAIN = "Nightly price import job reset the live price cache at 02:10:07, so customers see old prices."
POOL = "The worker pool orders-writer-12 holds every database connection, so order writes time out."
MIGRATION = "A schema migration locks the orders table and blocks reads."


class SlackClient(FakeWebClient):
    """Keeps the current blocks of each message, as Slack does."""

    def users_info(self, *, user):
        return {"user": {"id": user, "is_bot": user == "UROBOT", "real_name": user}}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals = [*getattr(self, "ephemerals", []), kwargs]

    def current(self, cid, ts):
        msgs = [m for m in self.posted + self.updated if m["channel"] == cid and m["ts"] == ts]
        return msgs[-1] if msgs else None

    def conversations_history(self, *, channel, limit=50, latest=None, inclusive=False):
        if latest is None:
            return super().conversations_history(channel=channel, limit=limit)
        msg = self.current(channel, latest)
        return {"messages": [msg] if msg else []}


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m10-12-{uuid.uuid4()}")["org_id"]


class Bench:
    def __init__(self, world, tmp_path, monkeypatch, actor_client=None):
        self.store, self.org_id = world
        self.monkeypatch = monkeypatch
        self.slack = SlackClient()
        self.log = EventLog(str(tmp_path / "events.jsonl"), store=self.store, org_id=self.org_id)
        self.actor_client = actor_client
        self.restart()

    def restart(self):
        self.flow = Flow(
            self.slack, "UBOT", "BBOT", self.log, store=self.store, org_id=self.org_id, actor_client=self.actor_client
        )

    def incident(self, summary, component="price-cache") -> str:
        cid = f"C{uuid.uuid4().hex[:8].upper()}"
        result = {
            "root_cause": {"summary": summary, "component": component, "trigger_component": component},
            "confidence": "high", "evidence": [], "ruled_out": [], "seen_before": {},
            "fix": {"action": "none", "target": "orders-sync", "params": {}, "reason": "n/a"},
        }

        def fake_turn(channel_id, turn, input_obj, on_line, container, timeout):
            if turn == "verify-findings":
                return findings_turn(self.flow, cid, input_obj)
            body = record_investigation_reads(self.flow, cid, result)
            return {"type": "cinipal_result", "ok": True, "session_id": "s", "result": body}

        self.monkeypatch.setattr(flow_mod, "run_turn", fake_turn)
        self.flow.run_incident(cid, "inc-0001-test")
        assert "error" not in self.types(cid)
        return cid

    def types(self, cid):
        return [e["type"] for e in self.log.get(cid)]

    def event(self, cid, type_):
        return next((e["data"] for e in self.log.get(cid) if e["type"] == type_), None)

    def message(self, cid, block_id):
        """The current state of the message that has this block."""
        for posted in self.slack.posted:
            msg = self.slack.current(posted["channel"], posted["ts"])
            if posted["channel"] == cid and any(b.get("block_id") == block_id for b in msg["blocks"]):
                return msg
        return None

    def issue_line(self, cid):
        blocks = self.message(cid, "cinipal_root_cause")["blocks"]
        lines = [b["text"]["text"] for b in blocks if b.get("block_id") == "cinipal_issue"]
        assert len(lines) <= 1
        return lines[0] if lines else None

    def click(self, cid, action_id, user="UALICE", with_message=True):
        msg = next(
            m for m in (self.slack.current(p["channel"], p["ts"]) for p in self.slack.posted)
            if m["channel"] == cid and action_id in str(m["blocks"])
        )
        buttons = [e for b in msg["blocks"] for e in [*b.get("elements", []), b.get("accessory") or {}]]
        value = next(b["value"] for b in buttons if b.get("action_id") == action_id)
        body = {
            "actions": [{"action_id": action_id, "value": value}], "user": {"id": user}, "channel": {"id": cid},
            "container": {"message_ts": msg["ts"], "channel_id": cid},
        }
        if with_message:
            body["message"] = {"ts": msg["ts"], "text": msg["text"], "blocks": msg["blocks"]}
        if action_id == "issue_unlink":
            self.flow.issues.on_unlink_click(body)
        else:
            self.flow.issues.on_proposal_click(body, action_id == "issue_approve")
        return body

    def links(self, cid):
        inv = self.flow.investigations[(cid, "")]
        return issues.list_links(self.store, self.org_id, investigation_id=inv)

    def all_issues(self):
        return issues.list_issues(self.store, self.org_id)


@pytest.fixture
def bench(world, tmp_path, monkeypatch):
    return Bench(world, tmp_path, monkeypatch)


# ---------- the match ----------


def _issue(summary, component="price-cache", status="open", created_at=1):
    return {"id": f"{summary}-{created_at}", "component": component, "status": status,
            "root_cause_summary": summary, "created_at": created_at}


def test_match_needs_same_component_and_similar_summary():
    match = issue_match.find_match("price-cache", CACHE_AGAIN, [_issue(CACHE)], 0.5)
    assert match and "same component price-cache" in match.reason and f"{match.score:.2f}" in match.reason
    assert issue_match.find_match("price-import", CACHE_AGAIN, [_issue(CACHE)], 0.5) is None
    assert issue_match.find_match("database", MIGRATION, [_issue(POOL, "database")], 0.5) is None


def test_match_threshold_is_inclusive():
    score = issue_match.similarity(CACHE, CACHE_AGAIN)
    assert 0.5 < score < 1
    assert issue_match.find_match("price-cache", CACHE_AGAIN, [_issue(CACHE)], score)
    assert issue_match.find_match("price-cache", CACHE_AGAIN, [_issue(CACHE)], score + 0.01) is None


def test_match_skips_resolved_and_prefers_best_then_oldest():
    assert issue_match.find_match("price-cache", CACHE, [_issue(CACHE, status="resolved")], 0.5) is None
    assert issue_match.find_match("price-cache", CACHE, [_issue(CACHE, status="fix_in_progress")], 0.5)
    exact_new, exact_old = _issue(CACHE, created_at=3), _issue(CACHE, created_at=2)
    best = issue_match.find_match("price-cache", CACHE, [exact_new, _issue(CACHE_AGAIN), exact_old], 0.5)
    assert best.issue is exact_old


def test_shared_effects_do_not_link_different_causes():
    """Two causes on one component can have the same effect on the shop."""
    effect = ", so prices are not refreshed and the shop serves stale prices."
    limited = "Supplier nordwind is rate limiting our sync with HTTP 429" + effect
    down = "Supplier nordwind has an outage and its API returns HTTP 503" + effect
    limited_again = "Supplier baltica is rate limiting the sync (HTTP 429)" + effect
    known = [_issue(limited, "supplier-sync")]
    assert issue_match.find_match("supplier-sync", down, known, issue_match.DEFAULT_THRESHOLD) is None
    assert issue_match.find_match("supplier-sync", limited_again, known, issue_match.DEFAULT_THRESHOLD)


def test_empty_summaries_never_match():
    assert issue_match.similarity("", "") == 0.0
    assert issue_match.similarity("12:01", "12:01") == 0.0


@pytest.mark.parametrize(("raw", "want"), [("", 0.55), ("0.8", 0.8), ("1", 1.0), ("0", 0.55), ("7", 0.55), ("x", 0.55)])
def test_threshold_from_env(monkeypatch, raw, want):
    monkeypatch.setenv("ISSUE_MATCH_THRESHOLD", raw)
    assert issue_match.threshold_from_env() == want


# ---------- the flow ----------


def test_no_match_proposes_and_only_approval_creates_the_issue(bench):
    cid = bench.incident(CACHE)
    assert bench.all_issues() == [] and bench.links(cid) == []
    assert bench.issue_line(cid) is None
    assert bench.types(cid).index("root_cause_posted") < bench.types(cid).index("issue_proposed")

    bench.click(cid, "issue_approve")
    [issue] = bench.all_issues()
    assert issue["org_id"] == bench.org_id and issue["status"] == "open" and issue["component"] == "price-cache"
    assert issue["title"] == "The nightly price import reset the price cache at 14:01:41"
    [link] = bench.links(cid)
    assert (link["org_id"], link["issue_id"], link["linked_by"]) == (bench.org_id, issue["id"], "person")
    assert bench.issue_line(cid) == f"*Issue*: {issue['title']}"
    decided = bench.message(cid, "cinipal_issue_proposal")
    assert "Issue created by <@UALICE>" in str(decided["blocks"]) and "issue_approve" not in str(decided["blocks"])
    prop = issues.get_proposal(bench.store, bench.org_id, bench.event(cid, "issue_proposed")["issue_proposal_id"])
    assert (prop["state"], prop["decided_by"], prop["issue_id"]) == ("approved", "UALICE", issue["id"])


def test_second_investigation_links_to_the_same_issue(bench):
    first = bench.incident(CACHE)
    bench.click(first, "issue_approve")
    second = bench.incident(CACHE_AGAIN)
    [issue] = bench.all_issues()
    [link] = bench.links(second)
    assert link["issue_id"] == issue["id"] and link["linked_by"] == "agent"
    assert "similarity" in link["match_reason"] and "price-cache" in link["match_reason"]
    assert bench.issue_line(second) == f"*Issue*: {issue['title']}"
    assert "issue_proposed" not in bench.types(second)


def test_two_pending_proposals_for_one_cause_make_one_issue(bench):
    first, second = bench.incident(CACHE), bench.incident(CACHE_AGAIN)
    bench.click(first, "issue_approve")
    bench.click(second, "issue_approve")
    [issue] = bench.all_issues()
    assert [link["issue_id"] for link in bench.links(first) + bench.links(second)] == [issue["id"]] * 2
    assert "Linked to the existing issue" in str(bench.message(second, "cinipal_issue_proposal")["blocks"])
    assert "issue_created" not in bench.types(second)


def test_different_cause_on_the_same_component_is_not_linked(bench):
    first = bench.incident(POOL, "database")
    bench.click(first, "issue_approve")
    second = bench.incident(MIGRATION, "database")
    assert bench.links(second) == [] and "issue_proposed" in bench.types(second)


def test_dismiss_creates_nothing_and_a_later_approve_is_ignored(bench):
    cid = bench.incident(CACHE)
    body = bench.click(cid, "issue_dismiss")
    bench.flow.issues.on_proposal_click(body, True)
    assert bench.all_issues() == [] and bench.links(cid) == []
    assert bench.event(cid, "issue_rejected")["user_id"] == "UALICE"


def test_proposal_buttons_work_after_a_restart(bench):
    cid = bench.incident(CACHE)
    bench.restart()
    bench.click(cid, "issue_approve")
    assert len(bench.all_issues()) == 1 and bench.issue_line(cid)


@pytest.mark.parametrize("with_message", [True, False])
def test_unlink_removes_the_link_and_records_who(bench, with_message):
    first = bench.incident(CACHE)
    bench.click(first, "issue_approve")
    cid = bench.incident(CACHE_AGAIN)
    before = [b for b in bench.message(cid, "cinipal_root_cause")["blocks"] if b.get("block_id") != "cinipal_issue"]
    bench.click(cid, "issue_unlink", user="UBOB", with_message=with_message)
    assert bench.links(cid) == [] and len(bench.links(first)) == 1 and len(bench.all_issues()) == 1
    assert bench.event(cid, "issue_unlinked")["user_id"] == "UBOB"
    assert bench.issue_line(cid) == "*Issue*: none (unlinked by <@UBOB>)"
    after = [b for b in bench.message(cid, "cinipal_root_cause")["blocks"] if b.get("block_id") != "cinipal_issue"]
    assert after == before
    rows = [e for e in store_audit.list_audit_events(bench.store, bench.org_id) if e["activity_type"] == "issue_unlinked"]
    assert [r["actor_id"] for r in rows] == ["UBOB"]


def test_bots_and_unlinked_users_cannot_decide(world, tmp_path, monkeypatch):
    class Actors:
        def resolve(self, user_id, **kwargs):
            return ActorResult(mapped=False, is_bot=False, reason="not_linked")

    bench = Bench(world, tmp_path, monkeypatch, actor_client=Actors())
    cid = bench.incident(CACHE)
    bench.click(cid, "issue_approve", user="UROBOT")
    bench.click(cid, "issue_approve")
    assert bench.all_issues() == [] and len(bench.slack.ephemerals) == 1


def test_a_failing_issue_step_does_not_fail_the_investigation(bench, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("store down")

    monkeypatch.setattr(issues, "list_unresolved_issues", boom)
    cid = bench.incident(CACHE)
    assert "issue_failed" in bench.types(cid) and "fix_proposed" in bench.types(cid)


def test_links_and_proposals_stay_inside_the_org(world):
    store, org_id = world
    other = create_org(store, f"m10-12-other-{uuid.uuid4()}")["org_id"]
    inv = investigations.create_investigation(store, org_id)
    foreign_inv = investigations.create_investigation(store, other)
    prop = issues.create_proposal(
        store, org_id, investigation_id=inv["id"], slack_channel_id="C1", root_cause_ts="",
        title="t", component="database", root_cause_summary=POOL,
    )
    assert issues.approve_proposal(store, other, prop["id"], decided_by="U", find_match=lambda p, c: None) is None
    issue = issues.approve_proposal(store, org_id, prop["id"], decided_by="U", find_match=lambda p, c: None)["issue"]
    assert issues.list_issues(store, other) == []
    with pytest.raises(ValueError):
        issues.link_investigation(
            store, org_id, issue["id"], foreign_inv["id"], match_reason="x", linked_by="agent"
        )
    assert issues.unlink_investigation(store, other, issue["id"], inv["id"]) is False


def test_migration_and_button_handlers_exist():
    mig = (ROOT / "db" / "migrations" / "1012_issues.sql").read_text(encoding="utf-8")
    for table in ("issues", "issue_links", "issue_proposals"):
        body = mig.split(f"CREATE TABLE IF NOT EXISTS {table} (")[1].split(";")[0]
        assert "org_id uuid NOT NULL" in body
    main_src = (ROOT / "connector" / "app" / "main.py").read_text(encoding="utf-8")
    for action_id in ("issue_approve", "issue_dismiss", "issue_unlink"):
        assert f'@app.action("{action_id}")' in main_src
