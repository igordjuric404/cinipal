"""M10-01: versioned knowledge documents, metadata, durable drafts, and session restore."""

import json
import re
from datetime import datetime, timezone
from unittest.mock import MagicMock

from app import kb
from app.eventlog import EventLog
from app.flow import Flow
from app.runbook import DraftStore
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, knowledge, migrate, sessions
from conftest import ROOT

NOW = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
META_KEYS = {"path", "content_type", "size_bytes", "sha256", "etag", "created_at", "updated_at"}


def write(base, rel, text):
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_knowledge_migration_tables_have_org_id_and_required_columns():
    sql = (ROOT / "db" / "migrations" / "1001_knowledge.sql").read_text(encoding="utf-8")
    for table in ("knowledge_documents", "knowledge_versions"):
        match = re.search(rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{table}\s*\((.*?)\n\);", sql, re.I | re.S)
        assert match, table
        body = match.group(1)
        assert re.search(r"\borg_id\s+uuid\s+NOT\s+NULL\b", body, re.I)
        assert "sha256 char(64)" in body
    assert "UNIQUE (org_id, path)" in sql
    files = [name for _, name, _ in migrate.list_migration_files(ROOT / "db" / "migrations")]
    assert "1001_knowledge.sql" in files


def test_seed_imports_volume_once_and_second_seed_adds_no_version(tmp_path):
    seed_dir = tmp_path / "seed"
    volume = tmp_path / "volume"
    write(seed_dir, "runbooks/stale-prices.md", "# Stale prices\nseed\n")
    write(seed_dir, "services/orders-sync.md", "# orders-sync\n")
    write(volume, "incidents/existing-note.md", "---\nrunbook: stale-prices\n---\n")

    store = MemoryStore()
    first = kb.seed(str(volume), str(seed_dir), store=store)
    assert "knowledge store" in first
    docs = knowledge.list_documents(store, DEFAULT_ORG_ID)
    assert {d["path"] for d in docs} == {
        "runbooks/stale-prices.md",
        "services/orders-sync.md",
        "incidents/existing-note.md",
    }
    assert len(store.db.knowledge_versions) == 3
    assert all(d["version"] == 1 for d in docs)

    second = kb.seed(str(volume), str(seed_dir), store=store)
    assert "0 documents created, 0 versions added" in second
    assert len(knowledge.list_documents(store, DEFAULT_ORG_ID)) == 3
    assert len(store.db.knowledge_versions) == 3


def test_metadata_has_req_knw_081_fields_and_sha_format(tmp_path):
    store = MemoryStore()
    body = "# Metadata\nhello\n"
    knowledge.put_document_version(store, DEFAULT_ORG_ID, path="runbooks/meta.md", body=body)

    meta = kb.metadata("runbooks/meta.md", str(tmp_path), store=store)
    assert set(meta) == META_KEYS
    assert meta["path"] == "runbooks/meta.md"
    assert meta["content_type"] == "text/markdown"
    assert meta["size_bytes"] == len(body.encode())
    assert re.fullmatch(r"[0-9a-f]{64}", meta["sha256"])
    assert meta["etag"] == f'"{meta["sha256"]}"'
    assert meta["created_at"] and meta["updated_at"]


def test_save_appends_one_current_version_keeps_old_bytes_and_projects_file(tmp_path):
    store = MemoryStore()
    out1 = kb.save_runbook("db-pool", "# Db pool", "step 1", NOW, str(tmp_path),
                           base=kb.NEW, store=store, created_by="U1")
    assert out1 == {"path": "runbooks/db-pool.md", "history": None}
    doc = knowledge.get_document(store, DEFAULT_ORG_ID, "runbooks/db-pool.md")
    assert doc["version"] == 1
    first_body = knowledge.get_document_body(store, DEFAULT_ORG_ID, "runbooks/db-pool.md", version=1)
    assert first_body == "# Db pool\nstep 1\n"
    assert (tmp_path / "runbooks/db-pool.md").read_text() == first_body

    base = kb.runbook_sha("db-pool", str(tmp_path), store=store)
    out2 = kb.save_runbook("db-pool", "# Db pool", "step 2", NOW, str(tmp_path),
                           base=base, store=store, created_by="U1")
    doc = knowledge.get_document(store, DEFAULT_ORG_ID, "runbooks/db-pool.md")
    assert doc["version"] == 2
    assert knowledge.get_document_body(store, DEFAULT_ORG_ID, "runbooks/db-pool.md", version=1) == first_body
    current = knowledge.get_document_body(store, DEFAULT_ORG_ID, "runbooks/db-pool.md")
    assert current == "# Db pool\nstep 2\n"
    assert (tmp_path / "runbooks/db-pool.md").read_text() == current
    history_body = knowledge.get_document_body(store, DEFAULT_ORG_ID, out2["history"])
    assert history_body == first_body
    assert (tmp_path / out2["history"]).read_text() == first_body


def test_stale_save_writes_no_new_version(tmp_path):
    store = MemoryStore()
    kb.save_runbook("db-pool", "# Db pool", "v1", NOW, str(tmp_path), base=kb.NEW, store=store)
    before = len(store.db.knowledge_versions)
    try:
        kb.save_runbook("db-pool", "# Db pool", "v2", NOW, str(tmp_path), base=kb.NEW, store=store)
        raise AssertionError("expected RunbookChanged")
    except kb.RunbookChanged:
        pass
    assert len(store.db.knowledge_versions) == before
    assert knowledge.get_document(store, DEFAULT_ORG_ID, "runbooks/db-pool.md")["version"] == 1


def test_runbook_draft_survives_a_fresh_store_client_and_can_be_claimed_once():
    shared = MemoryDatabase()
    draft = {
        "id": "rb-test123456",
        "state": "open",
        "channel": "C1",
        "channel_name": "inc-0001-test",
        "message_ts": "1700000000.000001",
        "runbook_id": "db-pool",
        "kind": "new",
        "base_sha": kb.NEW,
        "text": "# Draft\n",
    }
    DraftStore(MemoryStore(shared)).put(draft)

    restarted = DraftStore(MemoryStore(shared))
    assert restarted.get(draft["id"])["state"] == "open"
    assert restarted.claim(draft["id"], "saving")["state"] == "saving"
    assert DraftStore(MemoryStore(shared)).claim(draft["id"], "saving") is None
    doc = knowledge.get_document(MemoryStore(shared), DEFAULT_ORG_ID,
                                 "knowledge-proposals/runbooks/rb-test123456.json")
    assert doc is not None and doc["kind"] == "runbook" and doc["status"] == "publishing"


def test_restored_open_draft_can_be_approved_and_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "KB_DIR", str(tmp_path))
    shared = MemoryDatabase()
    client = MagicMock()
    draft = {
        "id": "rb-restart-save",
        "state": "open",
        "channel": "C-RESTART-DRAFT",
        "channel_name": "inc-0001-restart",
        "message_ts": "1700000000.000001",
        "runbook_id": "restart-save",
        "kind": "new",
        "base_sha": kb.NEW,
        "text": "# Restart save\nstep\n",
        "incident": {},
    }
    flow1 = Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=MemoryStore(shared)),
                 store=MemoryStore(shared))
    flow1.runbooks.store.put(draft)

    flow2 = Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=MemoryStore(shared)),
                 store=MemoryStore(shared))
    restored = flow2.runbooks.store.get(draft["id"])
    assert restored and restored["state"] == "open"
    claimed = flow2.runbooks.store.claim(draft["id"], "saving")
    flow2.runbooks.save(claimed, {"real_name": "Alice"}, "U-ALICE", claimed["text"], False, "test")

    saved = flow2.runbooks.store.get(draft["id"])
    assert saved["state"] == "saved"
    assert knowledge.get_document(MemoryStore(shared), DEFAULT_ORG_ID, "runbooks/restart-save.md") is not None
    assert (tmp_path / "runbooks/restart-save.md").read_text().startswith("<!-- approved_by: Alice")


def test_legacy_runbook_drafts_json_is_imported_once(tmp_path):
    shared = MemoryDatabase()
    legacy = tmp_path / "runbook-drafts.json"
    draft = {"id": "rb-legacy123", "state": "open", "runbook_id": "db-pool", "text": "legacy"}
    legacy.write_text(json.dumps({"rb-legacy123": draft}))

    first = DraftStore(MemoryStore(shared), legacy_path=str(legacy))
    assert first.legacy_imported == 1
    assert first.get("rb-legacy123")["text"] == "legacy"
    assert not legacy.exists()
    assert list(tmp_path.glob("runbook-drafts.json*")) == []  # the raw file leaves the data directory (D21)

    second = DraftStore(MemoryStore(shared), legacy_path=str(legacy))
    assert second.legacy_imported == 0
    assert second.get("rb-legacy123")["state"] == "open"


def test_agent_session_id_survives_flow_restart():
    shared = MemoryDatabase()
    store1 = MemoryStore(shared)
    inv = investigations.get_or_create_by_slack_thread(store1, DEFAULT_ORG_ID, "C-SESSION", "")
    sessions.create_session(store1, DEFAULT_ORG_ID, inv["id"], agent_session_id="agent-session-1", status="running")

    client = MagicMock()
    flow = Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=MemoryStore(shared)),
                store=MemoryStore(shared))
    assert flow.sessions["C-SESSION"] == "agent-session-1"
