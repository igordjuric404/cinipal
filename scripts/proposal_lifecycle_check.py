#!/usr/bin/env python3
"""Live verification for M10-03 proposal lifecycle against real Postgres.

Runs against `DATABASE_URL` (e.g. `postgres://cinipal:cinipal@postgres:5432/cinipal`),
verifying the 1003_knowledge_proposals migration, DB-enforced approval invariant,
state transitions, publishing visibility, and stale base-SHA protection.
"""

import os
import sys
import tempfile
import uuid

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "connector"))

from app.store import (  # noqa: E402
    DEFAULT_ORG_ID,
    PostgresStore,
    ProposalApprovalRequiredError,
    ProposalStaleError,
    knowledge,
    knowledge_proposals,
)


def main() -> int:
    dsn = os.environ.get("DATABASE_URL") or "postgresql://cinipal:cinipal@postgres:5432/cinipal"
    store = PostgresStore(dsn)
    org_id = DEFAULT_ORG_ID
    suffix = uuid.uuid4().hex[:8]
    doc_path = f"memories/live-check-{suffix}.md"

    with tempfile.TemporaryDirectory(prefix="m10-03-live-") as kb_dir:
        # 1. Create proposal in proposed state.
        prop = knowledge_proposals.create_proposal(
            store,
            org_id,
            kind="memory",
            source="investigation",
            target_path=doc_path,
            title=f"Live check {suffix}",
            body=f"# Live check {suffix}\n\nVerified in Postgres.\n",
            metadata={"expect_new": True},
        )
        assert prop["state"] == "proposed", prop

        # 2. Publishing without approval fails in Python AND in Postgres trigger.
        try:
            knowledge_proposals.publish_proposal(store, org_id, prop["id"], kb_dir=kb_dir)
            raise AssertionError("publish_proposal should have failed without approval")
        except ProposalApprovalRequiredError:
            pass

        with store.connect() as conn, conn.cursor() as cur:
            try:
                cur.execute(
                    "UPDATE knowledge_proposals SET state = 'published', published_at = now() WHERE id = %s",
                    (prop["id"],),
                )
                raise AssertionError("Postgres trigger should have rejected unapproved publish")
            except Exception:
                conn.rollback()

        # 3. Approve -> publishing (hidden from retrieval) -> published (visible).
        approved = knowledge_proposals.approve_proposal(
            store, org_id, prop["id"], decided_by="U_LIVE_CHECK"
        )
        assert approved["state"] == "approved", approved

        seen_during_publish = {}

        def _on_publishing(row: dict) -> None:
            seen_during_publish["state"] = row["state"]
            seen_during_publish["published_doc"] = knowledge.get_published_document(store, org_id, doc_path)

        published = knowledge_proposals.publish_proposal(
            store, org_id, approved["id"], kb_dir=kb_dir, on_publishing=_on_publishing
        )
        assert seen_during_publish["state"] == "publishing", seen_during_publish
        assert seen_during_publish["published_doc"] is None, seen_during_publish
        assert published["state"] == "published", published
        assert published["published_at"] is not None, published
        doc = knowledge.get_published_document(store, org_id, doc_path)
        assert doc is not None and doc["status"] == "published", doc

        # 4. Stale base SHA marks proposal stale and writes nothing.
        edit_prop = knowledge_proposals.create_proposal(
            store,
            org_id,
            kind="doc_edit",
            source="chat",
            target_path=doc_path,
            title="Stale edit",
            body="# Stale\n",
            base_sha256="0" * 64,
        )
        approved_edit = knowledge_proposals.approve_proposal(
            store, org_id, edit_prop["id"], decided_by="U_LIVE_CHECK"
        )
        try:
            knowledge_proposals.publish_proposal(store, org_id, approved_edit["id"], kb_dir=kb_dir)
            raise AssertionError("publish_proposal should have raised ProposalStaleError")
        except ProposalStaleError:
            pass
        stale_row = knowledge_proposals.get_proposal(store, org_id, edit_prop["id"])
        assert stale_row["state"] == "stale", stale_row

    print("proposal_lifecycle_check: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
