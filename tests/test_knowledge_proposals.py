"""Unit tests for M10-03 knowledge proposal lifecycle, review, diff, and publish."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "connector"))

from app import kb  # noqa: E402
from app import knowledge_proposals as kp_flow  # noqa: E402
from app import runbook  # noqa: E402
from app.actor import ActorResult  # noqa: E402
from app.eventlog import EventLog  # noqa: E402
from app.flow import Flow  # noqa: E402
from app.store import (  # noqa: E402
    DEFAULT_ORG_ID,
    InvalidProposalTransitionError,
    MemoryStore,
    ProposalApprovalRequiredError,
    ProposalStaleError,
    investigations,
    knowledge,
    knowledge_proposals,
    sessions,
)


class _FakeSlackClient:
    def __init__(self):
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.ephemerals: list[dict] = []
        self.modals: list[dict] = []
        self._seq = 0

    def _next_ts(self) -> str:
        self._seq += 1
        return f"1700000000.{self._seq:06d}"

    def chat_postMessage(self, **kwargs):
        ts = self._next_ts()
        self.posted.append({"ts": ts, **kwargs})
        return {"ok": True, "ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True, "ts": kwargs.get("ts")}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}

    def views_open(self, **kwargs):
        self.modals.append(kwargs)
        return {"ok": True}

    def users_info(self, user: str):
        return {
            "ok": True,
            "user": {
                "id": user,
                "name": f"user-{user}",
                "real_name": f"User {user}",
                "is_bot": False,
                "profile": {"display_name": f"User {user}"},
            },
        }


def _make_flow(tmp_kb: Path, store: MemoryStore | None = None, actor_client=None) -> tuple[Flow, _FakeSlackClient]:
    store = store or MemoryStore()
    client = _FakeSlackClient()
    events = EventLog(store=store, org_id=DEFAULT_ORG_ID)
    flow = Flow(
        client=client,
        bot_user_id="U_BOT",
        bot_id="B_BOT",
        events=events,
        store=store,
        org_id=DEFAULT_ORG_ID,
        actor_client=actor_client,
    )
    return flow, client


class TestKnowledgeProposalStore(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.org_id = DEFAULT_ORG_ID

    def test_cannot_publish_without_human_approval(self):
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="doc_edit",
            source="chat",
            target_path="services/orders-sync.md",
            title="Document retry limit",
            body="# Orders Sync\n\nRetry limit is 3.\n",
        )
        self.assertEqual(prop["state"], "proposed")
        self.assertIsNone(prop["decided_by"])
        self.assertIsNone(prop["decided_at"])

        with self.assertRaises(ProposalApprovalRequiredError):
            knowledge_proposals.publish_proposal(self.store, self.org_id, prop["id"])

        with self.assertRaises(ProposalApprovalRequiredError):
            knowledge_proposals.begin_publish(self.store, self.org_id, prop["id"])

        # Proposal stayed proposed and nothing was written to knowledge_documents.
        after = knowledge_proposals.get_proposal(self.store, self.org_id, prop["id"])
        self.assertEqual(after["state"], "proposed")
        self.assertIsNone(knowledge.get_published_document(self.store, self.org_id, "services/orders-sync.md"))

    def test_approve_requires_non_empty_decider(self):
        inv = investigations.create_investigation(self.store, self.org_id)
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="memory",
            source="investigation",
            target_path="memories/cache-ttl.md",
            title="Cache TTL",
            body="# Cache TTL\n\nPrice cache TTL is 120s.\n",
            investigation_id=inv["id"],
        )
        with self.assertRaises(ProposalApprovalRequiredError):
            knowledge_proposals.approve_proposal(self.store, self.org_id, prop["id"], decided_by="   ")

    def test_full_lifecycle_and_publishing_visibility(self):
        # Proposal for a brand-new memory document.
        inv = investigations.create_investigation(self.store, self.org_id)
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="memory",
            source="investigation",
            target_path="memories/pool-sizing.md",
            title="Worker pool sizing",
            body="# Worker pool sizing\n\nPool default size is 16.\n",
            investigation_id=inv["id"],
            metadata={"expect_new": True},
        )
        approved = knowledge_proposals.approve_proposal(
            self.store, self.org_id, prop["id"], decided_by="U_ALICE"
        )
        self.assertEqual(approved["state"], "approved")
        self.assertEqual(approved["decided_by"], "U_ALICE")
        self.assertIsNotNone(approved["decided_at"])

        observed_during_publishing = {}

        def _check_while_publishing(publishing_row: dict) -> None:
            observed_during_publishing["state"] = publishing_row["state"]
            observed_during_publishing["published_doc"] = knowledge.get_published_document(
                self.store, self.org_id, "memories/pool-sizing.md"
            )
            observed_during_publishing["published_body"] = knowledge.get_published_document_body(
                self.store, self.org_id, "memories/pool-sizing.md"
            )
            observed_during_publishing["raw_doc"] = knowledge.get_document(
                self.store, self.org_id, "memories/pool-sizing.md"
            )

        published = knowledge_proposals.publish_proposal(
            self.store,
            self.org_id,
            approved["id"],
            on_publishing=_check_while_publishing,
        )
        # During publishing: placeholder row exists with status='publishing',
        # but published-only retrieval returns None.
        self.assertEqual(observed_during_publishing["state"], "publishing")
        self.assertIsNone(observed_during_publishing["published_doc"])
        self.assertIsNone(observed_during_publishing["published_body"])
        self.assertIsNotNone(observed_during_publishing["raw_doc"])
        self.assertEqual(observed_during_publishing["raw_doc"]["status"], "publishing")

        # After publishing completes: proposal is published and retrieval returns the new body.
        self.assertEqual(published["state"], "published")
        self.assertIsNotNone(published["published_at"])
        doc = knowledge.get_published_document(self.store, self.org_id, "memories/pool-sizing.md")
        self.assertIsNotNone(doc)
        self.assertEqual(doc["status"], "published")
        self.assertIn("Pool default size is 16.", knowledge.get_published_document_body(
            self.store, self.org_id, "memories/pool-sizing.md"
        ))

    def test_stale_base_sha_blocks_publish_and_writes_nothing(self):
        first = knowledge.put_document_version(
            self.store,
            self.org_id,
            path="services/orders-sync.md",
            body="# Orders Sync\n\nv1\n",
            kind="doc",
            title="Orders Sync",
            status="published",
        )
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="doc_edit",
            source="chat",
            target_path="services/orders-sync.md",
            title="Add note",
            body="# Orders Sync\n\nv1\nAdded note.\n",
            base_sha256=first["document"]["sha256"],
        )
        # Concurrent edit changes the document before approval/publish.
        knowledge.put_document_version(
            self.store,
            self.org_id,
            path="services/orders-sync.md",
            body="# Orders Sync\n\nv2 concurrent edit\n",
            kind="doc",
            title="Orders Sync",
            status="published",
        )
        approved = knowledge_proposals.approve_proposal(
            self.store, self.org_id, prop["id"], decided_by="U_BOB"
        )
        with self.assertRaises(ProposalStaleError):
            knowledge_proposals.publish_proposal(self.store, self.org_id, approved["id"])

        after = knowledge_proposals.get_proposal(self.store, self.org_id, prop["id"])
        self.assertEqual(after["state"], "stale")
        # Document still holds v2, not the stale proposal body.
        self.assertIn(
            "v2 concurrent edit",
            knowledge.get_published_document_body(self.store, self.org_id, "services/orders-sync.md"),
        )

    def test_publish_failure_rolls_back_to_approved_and_cleans_placeholder(self):
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="doc_edit",
            source="chat",
            target_path="guidance/rollback-test.md",
            title="Rollback test",
            body="# Rollback\n\nBody.\n",
            metadata={"expect_new": True},
        )
        approved = knowledge_proposals.approve_proposal(
            self.store, self.org_id, prop["id"], decided_by="U_ALICE"
        )

        def _boom(_publishing: dict) -> dict:
            raise RuntimeError("disk full")

        with self.assertRaises(RuntimeError):
            knowledge_proposals.publish_proposal(
                self.store, self.org_id, approved["id"], write_fn=_boom
            )

        after = knowledge_proposals.get_proposal(self.store, self.org_id, prop["id"])
        self.assertEqual(after["state"], "approved")
        self.assertIsNone(knowledge.get_document(self.store, self.org_id, "guidance/rollback-test.md"))

    def test_terminal_states_reject_further_transitions(self):
        prop = knowledge_proposals.create_proposal(
            self.store,
            self.org_id,
            kind="doc_edit",
            source="chat",
            target_path="guidance/reject-me.md",
            title="Reject me",
            body="# Reject\n",
        )
        rejected = knowledge_proposals.reject_proposal(
            self.store, self.org_id, prop["id"], decided_by="U_CAROL"
        )
        self.assertEqual(rejected["state"], "rejected")
        self.assertEqual(rejected["decided_by"], "U_CAROL")
        with self.assertRaises(InvalidProposalTransitionError):
            knowledge_proposals.approve_proposal(self.store, self.org_id, prop["id"], decided_by="U_CAROL")

    def test_unified_diff_and_slack_truncation(self):
        old = "\n".join(f"line {i}" for i in range(1, 200)) + "\n"
        new = "\n".join(f"line {i} <updated> & changed" for i in range(1, 200)) + "\n"
        diff = knowledge_proposals.compute_unified_diff(old, new, path="runbooks/stale-prices.md")
        self.assertIn("--- a/runbooks/stale-prices.md", diff)
        self.assertIn("+++ b/runbooks/stale-prices.md", diff)
        self.assertIn("@@", diff)

        rendered, truncated = kp_flow.format_diff_for_slack(diff)
        self.assertTrue(truncated)
        self.assertLessEqual(len(rendered), kp_flow.MAX_DIFF_SECTION)
        self.assertIn("Show full text", rendered)
        self.assertIn("&lt;updated&gt;", rendered)
        self.assertIn("&amp;", rendered)


class TestKnowledgeProposalFlow(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory(prefix="cinipal-kb-proposals-")
        self.tmp = Path(self._tmpdir.name)
        self._kb_patch = mock.patch.object(kb, "KB_DIR", str(self.tmp))
        self._kb_patch.start()
        self.store = MemoryStore()

    def tearDown(self):
        self._kb_patch.stop()
        self._tmpdir.cleanup()

    def test_thread_correction_and_generalisation_require_separate_approvals(self):
        flow, client = _make_flow(self.tmp, store=self.store)
        cid, root_ts = "C_INC1", "10.1"
        inv_id = flow.ensure_investigation(cid, "")
        sessions.create_session(self.store, DEFAULT_ORG_ID, inv_id, agent_session_id="original-session")
        flow.events.add(cid, "root_cause_posted", {"message_ts": root_ts}, investigation_id=inv_id)
        flow.channel_name = mock.Mock(return_value="inc-correction")
        flow.start = lambda target, *args: target(*args)
        path = "skills/payment-routing/SKILL.md"
        skill = (
            "---\nname: payment-routing\ndescription: When the payment latency alert fires during a rollout.\n"
            "metadata:\n  team: payments\n---\n\n## Procedure\n\n1. Check payments-api rather than checkout.\n"
        )
        proposal = {"kind": "doc_edit", "path": path, "title": "Correct the suspected service",
                    "body": skill, "correction": True}

        def ask(channel, turn, make_input, *_args, **kwargs):
            self.assertEqual((channel, turn, kwargs["investigation_id"]), (cid, "ask", inv_id))
            input_ = make_input()
            self.assertTrue(input_["correction_only"])
            self.assertTrue(input_["in_investigation_thread"])
            self.assertEqual(input_["session_id"], "original-session")
            return {"ok": True, "result": {"proposal": proposal}}

        flow.run_agent = mock.Mock(side_effect=ask)
        flow.on_investigation_reply({
            "channel": cid, "thread_ts": root_ts, "ts": "10.2", "user": "U_ALICE",
            "text": "The service is payments-api, not checkout.",
        })
        flow.run_agent.assert_called_once()
        first, = knowledge_proposals.list_proposals(self.store, DEFAULT_ORG_ID)
        click = {"actions": [{"value": first["id"]}], "user": {"id": "U_ALICE"}, "channel": {"id": cid}}
        self.assertEqual(first["state"], "proposed")
        self.assertEqual(client.posted[-1]["thread_ts"], root_ts)
        self.assertIn("This is one correction. Review before it applies to other alerts.",
                      client.posted[-1]["text"])
        self.assertNotIn("knowledge_proposal_generalise", repr(client.posted[-1]["blocks"]))
        with self.assertRaises(ProposalApprovalRequiredError):
            knowledge_proposals.publish_proposal(self.store, DEFAULT_ORG_ID, first["id"])
        self.assertIsNone(flow.skills.body("payment-routing"))
        flow.knowledge_proposals.on_click(click, "generalise")
        self.assertEqual(client.modals, [])

        flow.knowledge_proposals.on_click(click, "approve")
        self.assertIn("knowledge_proposal_generalise", repr(client.updated[-1]["blocks"]))
        self.assertIn("payments-api", flow.skills.body("payment-routing"))
        flow.knowledge_proposals.on_click(click, "generalise")
        modal = client.modals[-1]["view"]
        key = kp_flow.TRIGGER_INPUT
        broad = "When a payment service alerts on latency or errors."

        def submit(description):
            flow.knowledge_proposals.on_generalise(mock.Mock(), click, {
                "private_metadata": modal["private_metadata"],
                "state": {"values": {key: {key: {"value": description}}}},
            })

        submit("")
        self.assertEqual(len(knowledge_proposals.list_proposals(self.store, DEFAULT_ORG_ID)), 1)
        submit(broad)
        first, second = knowledge_proposals.list_proposals(self.store, DEFAULT_ORG_ID)
        self.assertEqual((first["state"], second["state"]), ("published", "proposed"))
        self.assertEqual((second["target_path"], second["document_id"]), (path, first["document_id"]))
        self.assertEqual(second["metadata"]["generalises"], first["id"])
        self.assertNotIn("knowledge_proposal_generalise", repr(client.posted[-1]["blocks"]))
        self.assertNotEqual(flow.skills.discovery(), [("payment-routing", broad)])
        flow.knowledge_proposals.on_click({**click, "actions": [{"value": second["id"]}]}, "approve")
        self.assertEqual(flow.skills.discovery(), [("payment-routing", broad)])
        self.assertEqual(knowledge.get_document_version(self.store, DEFAULT_ORG_ID, path=path, version=1)["body"],
                         skill)
        version = knowledge.get_document_version(self.store, DEFAULT_ORG_ID, path=path, version=2)
        self.assertIn("team: payments", version["body"])
        self.assertIn("Check payments-api", version["body"])

    def test_thread_routing_ignores_unrelated_replies_and_no_correction_result(self):
        flow, client = _make_flow(self.tmp, store=self.store)
        cid = "C_INC1"
        inv_id = flow.ensure_investigation(cid, "")
        sessions.create_session(self.store, DEFAULT_ORG_ID, inv_id, agent_session_id="original-session")
        flow.events.add(cid, "root_cause_posted", {"message_ts": "10.1"}, investigation_id=inv_id)
        flow.channel_name = mock.Mock(return_value="inc-correction")
        flow.start = lambda target, *args: target(*args)
        flow.run_agent = mock.Mock(return_value={"ok": True, "result": {"answer": "", "evidence": []}})
        event = {"channel": cid, "thread_ts": "20.1", "ts": "20.2", "user": "U_ALICE", "text": "Thanks"}
        flow.on_investigation_reply(event)
        flow.on_investigation_reply({**event, "thread_ts": "10.1", "bot_id": "B_OTHER"})
        flow.on_investigation_reply({**event, "thread_ts": "10.1", "text": "<@U_BOT> Thanks"})
        flow.run_agent.assert_not_called()
        flow.on_investigation_reply({**event, "thread_ts": "10.1"})
        flow.run_agent.assert_called_once()
        self.assertEqual(knowledge_proposals.list_proposals(self.store, DEFAULT_ORG_ID), [])
        self.assertTrue(client.posted)
        self.assertEqual(client.posted[0]["thread_ts"], "10.1")

    def test_chat_doc_edit_proposal_review_and_publish(self):
        knowledge.put_document_version(
            self.store,
            DEFAULT_ORG_ID,
            path="services/orders-sync.md",
            body="# Orders Sync\n\nOld text.\n",
            kind="doc",
            title="Orders Sync",
            status="published",
        )
        flow, client = _make_flow(self.tmp, store=self.store)

        prop = flow.knowledge_proposals.propose_from_chat(
            "C_INC1",
            "1700000000.000100",
            "inv-1",
            {
                "kind": "doc_edit",
                "path": "services/orders-sync.md",
                "title": "Add timeout note",
                "body": "# Orders Sync\n\nOld text.\nTimeout is 30s.\n",
            },
            asked_by="U_ALICE",
        )
        self.assertIsNotNone(prop)
        self.assertEqual(prop["state"], "proposed")
        self.assertEqual(prop["source"], "chat")
        self.assertIn("+Timeout is 30s.", prop["diff"])
        # Nothing written to KB volume before approval.
        self.assertFalse((self.tmp / "services" / "orders-sync.md").exists())
        self.assertEqual(len(client.posted), 1)
        blocks = client.posted[0]["blocks"]
        block_ids = [b.get("block_id") for b in blocks]
        self.assertIn("knowledge_proposal_diff", block_ids)
        self.assertIn("knowledge_proposal_actions", block_ids)

        # Clicking "Show full text" opens a modal without approving.
        flow.knowledge_proposals.on_click(
            {
                "actions": [{"value": prop["id"]}],
                "user": {"id": "U_ALICE"},
                "channel": {"id": "C_INC1"},
                "trigger_id": "TRIG_1",
            },
            "full_text",
        )
        self.assertEqual(len(client.modals), 1)
        self.assertEqual(
            knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, prop["id"])["state"],
            "proposed",
        )

        # Clicking Approve publishes the edit and updates the Slack message.
        flow.knowledge_proposals.on_click(
            {
                "actions": [{"value": prop["id"]}],
                "user": {"id": "U_ALICE"},
                "channel": {"id": "C_INC1"},
                "container": {"message_ts": client.posted[0]["ts"]},
            },
            "approve",
        )
        after = knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, prop["id"])
        self.assertEqual(after["state"], "published")
        self.assertEqual(after["decided_by"], "U_ALICE")
        self.assertIsNotNone(after["published_at"])
        self.assertTrue((self.tmp / "services" / "orders-sync.md").is_file())
        self.assertIn("Timeout is 30s.", (self.tmp / "services" / "orders-sync.md").read_text())

    def test_memory_candidates_create_proposed_rows_not_written_until_approved(self):
        flow, client = _make_flow(self.tmp, store=self.store)
        inv = investigations.create_investigation(self.store, DEFAULT_ORG_ID, slack_channel_id="C_INC2")
        created = flow.knowledge_proposals.propose_memories_from_investigation(
            "C_INC2",
            inv["id"],
            [
                {
                    "title": "Payment webhook key rotation",
                    "body": "Key rotation happens on Mondays at 02:00 UTC.",
                    "evidence_refs": ["ev-1"],
                }
            ],
        )
        self.assertEqual(len(created), 1)
        prop = created[0]
        self.assertEqual(prop["kind"], "memory")
        self.assertEqual(prop["source"], "investigation")
        self.assertEqual(prop["state"], "proposed")
        self.assertIsNone(knowledge.get_published_document(self.store, DEFAULT_ORG_ID, prop["target_path"]))

        # Web approve enforces member/admin role.
        with self.assertRaises(PermissionError):
            flow.knowledge_proposals.approve_and_publish_web(
                prop["id"], actor_id="U_VIEWER", actor_role="viewer"
            )

        published = flow.knowledge_proposals.approve_and_publish_web(
            prop["id"], actor_id="U_ADMIN", actor_role="admin"
        )
        self.assertEqual(published["state"], "published")
        self.assertIsNotNone(knowledge.get_published_document(self.store, DEFAULT_ORG_ID, prop["target_path"]))

    def test_non_member_slack_click_is_refused(self):
        class _ViewerActorClient:
            def resolve(self, slack_user_id: str, *, slack_team_id: str = "", is_bot: bool = False, email=None) -> ActorResult:
                return ActorResult(
                    mapped=True,
                    user_id="p-viewer",
                    role="viewer",
                    is_bot=is_bot,
                )

        flow, client = _make_flow(self.tmp, store=self.store, actor_client=_ViewerActorClient())
        prop = flow.knowledge_proposals.propose_from_chat(
            "C_INC3",
            "1700000000.000200",
            "inv-3",
            {
                "kind": "guidance_edit",
                "path": "guidance/oncall.md",
                "title": "Add escalation note",
                "body": "# Escalation\n\nPage secondary after 15m.\n",
            },
            asked_by="U_ALICE",
        )
        flow.knowledge_proposals.on_click(
            {
                "actions": [{"value": prop["id"]}],
                "user": {"id": "U_VIEWER"},
                "channel": {"id": "C_INC3"},
                "container": {"message_ts": client.posted[0]["ts"]},
            },
            "approve",
        )
        self.assertEqual(
            knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, prop["id"])["state"],
            "proposed",
        )
        self.assertEqual(len(client.ephemerals), 1)

    def test_runbook_draft_uses_knowledge_proposal_lifecycle(self):
        flow, client = _make_flow(self.tmp, store=self.store)
        draft = {
            "id": "rb-lifecycle01",
            "channel": "C_INC4",
            "channel_name": "inc-0004-staleprices",
            "message_ts": "1700000000.000300",
            "state": "open",
            "investigation_id": "inv-4",
            "runbook_id": "cache-flush",
            "kind": "new",
            "base_sha": kb.NEW,
            "what_changed": "Initial runbook draft",
            "text": "# Cache Flush\n\nRun rebuild_price_cache.\n",
            "cut": False,
            "created_at": runbook.now_iso(),
            "incident": {"summary": "stale prices"},
        }
        flow.runbooks.store.put(draft)

        # Proposal row created in proposed state.
        prop = knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, "rb-lifecycle01")
        self.assertIsNotNone(prop)
        self.assertEqual(prop["kind"], "runbook_draft")
        self.assertEqual(prop["state"], "proposed")

        # Approving runbook transitions proposal -> approved -> publishing -> published.
        flow.runbooks.save(draft, {"name": "alice", "real_name": "Alice"}, "U_ALICE", draft["text"], False, "slack")
        prop_after = knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, "rb-lifecycle01")
        self.assertEqual(prop_after["state"], "published")
        self.assertEqual(prop_after["decided_by"], "U_ALICE")
        self.assertIsNotNone(prop_after["published_at"])
        self.assertTrue((self.tmp / "runbooks" / "cache-flush.md").is_file())

    def test_runbook_discard_transitions_proposal_to_rejected(self):
        flow, _ = _make_flow(self.tmp, store=self.store)
        draft = {
            "id": "rb-discard01",
            "channel": "C_INC5",
            "channel_name": "inc-0005-staleprices",
            "message_ts": "1700000000.000400",
            "state": "open",
            "runbook_id": "discard-me",
            "kind": "new",
            "base_sha": kb.NEW,
            "what_changed": "Discardable draft",
            "text": "# Discard Me\n",
            "cut": False,
            "created_at": runbook.now_iso(),
            "incident": {},
        }
        flow.runbooks.store.put(draft)
        flow.runbooks.discard(draft, "U_BOB", "slack")
        prop = knowledge_proposals.get_proposal(self.store, DEFAULT_ORG_ID, "rb-discard01")
        self.assertEqual(prop["state"], "rejected")
        self.assertEqual(prop["decided_by"], "U_BOB")

    def test_migration_1003_contains_required_invariants(self):
        sql = Path(os.path.join(REPO, "db", "migrations", "1003_knowledge_proposals.sql")).read_text()
        self.assertIn("CREATE TABLE IF NOT EXISTS knowledge_proposals", sql)
        self.assertIn("org_id uuid NOT NULL REFERENCES orgs(id)", sql)
        self.assertIn("knowledge_proposals_approval_required", sql)
        self.assertIn("knowledge_proposals_published_at_required", sql)
        self.assertIn("enforce_knowledge_proposal_transition", sql)
        self.assertIn("BEFORE INSERT OR UPDATE ON knowledge_proposals", sql)


if __name__ == "__main__":
    unittest.main()
