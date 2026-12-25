"""M10-02: alert-linked runbooks, relevance search, and the agent search helper."""

import json
import os
import re
import subprocess
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from slack_sdk import WebClient

from app import kb
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, knowledge
from conftest import ROOT

ALERT_TEXT = ":rotating_light: *Alert firing: StalePrices*\nLabels: service=orders-sync\nValue: A=0.7\n"
OTHER_ALERT_TEXT = ":rotating_light: *Alert firing: OrderQueueBacklog*\nLabels: service=orders-sync\n"


def write(base, rel, text):
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_migration_has_alert_links_and_metadata_gin_index():
    sql = (ROOT / "db" / "migrations" / "1002_knowledge_retrieval.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS knowledge_alert_links" in sql
    assert "org_id uuid NOT NULL" in sql
    assert "alert_rule text NOT NULL" in sql
    assert "document_id uuid NOT NULL REFERENCES knowledge_documents(id)" in sql
    assert "PRIMARY KEY (org_id, alert_rule)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_knowledge_documents_search" in sql
    assert "USING GIN" in sql
    assert "to_tsvector" in sql
    assert "coalesce(summary, '')" in sql
    index_expression = next(line.strip() for line in sql.splitlines() if "to_tsvector" in line)
    assert "body" not in index_expression


def test_search_token_lives_in_kb_dotfile_and_is_not_imported(tmp_path, monkeypatch):
    monkeypatch.delenv("KNOWLEDGE_SEARCH_TOKEN", raising=False)
    token = kb.knowledge_search_token(str(tmp_path))
    assert len(token) >= 20
    assert (tmp_path / ".knowledge-search-token").read_text().strip() == token
    assert kb.knowledge_search_token(str(tmp_path)) == token

    store = MemoryStore()
    counts = kb.import_volume_documents(str(tmp_path), store)
    assert counts["files"] == 0
    assert knowledge.list_documents(store, DEFAULT_ORG_ID) == []


def test_seed_upserts_updates_and_removes_alert_links(tmp_path):
    seed_dir = tmp_path / "seed"
    volume = tmp_path / "volume"
    volume.mkdir()
    runbook_v1 = "---\nalerts: [StalePrices]\n---\n# Runbook\nThe cache reset pattern.\n"
    path = write(seed_dir, "runbooks/stale-prices.md", runbook_v1)

    store = MemoryStore()
    kb.seed(str(volume), str(seed_dir), store=store)
    link = knowledge.alert_link(store, DEFAULT_ORG_ID, "StalePrices")
    assert link is not None
    linked = knowledge.linked_document_for_alert(store, DEFAULT_ORG_ID, "StalePrices")
    assert linked["path"] == "runbooks/stale-prices.md"
    assert linked["text"] == runbook_v1

    runbook_v2 = runbook_v1.replace("[StalePrices]", "[OrdersSyncErrors]")
    path.write_text(runbook_v2)
    kb.seed(str(volume), str(seed_dir), store=store)
    assert knowledge.alert_link(store, DEFAULT_ORG_ID, "StalePrices") is None
    assert knowledge.linked_document_for_alert(store, DEFAULT_ORG_ID, "OrdersSyncErrors")["text"] == runbook_v2

    runbook_v3 = "# Runbook\nThe cache reset pattern.\n"
    path.write_text(runbook_v3)
    kb.seed(str(volume), str(seed_dir), store=store)
    assert knowledge.alert_link(store, DEFAULT_ORG_ID, "OrdersSyncErrors") is None
    assert not store.db.knowledge_alert_links


def make_flow(store, alert_text):
    client = MagicMock()
    count = {"posts": 0}

    def post_message(**_kwargs):
        count["posts"] += 1
        return {"ts": f"1700000000.{count['posts']:06d}"}

    client.chat_postMessage.side_effect = post_message
    client.conversations_history.return_value = {"messages": [{"user": "USTANDIN", "text": alert_text, "ts": "1"}]}
    events = EventLog("/tmp/unused.jsonl", store=store)
    return Flow(client, "UBOT", "BBOT", events, store=store)


def investigate_result():
    return {
        "ok": True,
        "result": {
            "root_cause": {"summary": "test cause", "component": "orders-api", "trigger_component": "orders-api"},
            "confidence": "low",
            "evidence": [],
            "ruled_out": [],
            "fix": {"action": "none", "target": "?", "reason": "test"},
            "seen_before": {"source": "none"},
        },
    }


def test_seeded_demo_kb_finds_service_card_and_runbook_by_alert(tmp_path):
    store = MemoryStore()
    kb.seed(str(tmp_path), str(ROOT / "kb"), store=store)
    hits = knowledge.search_documents(store, DEFAULT_ORG_ID, "StalePrices", limit=5)
    paths = {hit["path"] for hit in hits}
    assert "runbooks/stale-prices.md" in paths
    assert "services/orders-sync.md" in paths
    assert knowledge.linked_document_for_alert(store, DEFAULT_ORG_ID, "StalePrices")["path"] == "runbooks/stale-prices.md"


def test_run_incident_input_contains_full_linked_runbook_even_when_search_would_rank_elsewhere():
    store = MemoryStore()
    body = "# Runbook\nThe exact cache reset steps and rebuild_price_cache guidance.\n"
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="runbooks/stale-prices.md", body=body,
        title="A runbook whose metadata does not mention the query", summary="unrelated words",
    )
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="services/staleprices.md", body="# card\n",
        title="StalePrices StalePrices", summary="StalePrices",
    )
    knowledge.sync_alert_links(store, DEFAULT_ORG_ID, "runbooks/stale-prices.md", ["StalePrices"])

    flow = make_flow(store, ALERT_TEXT)
    inputs = []
    flow.agent_turn = lambda cid, turn, status_ts, input_obj, **kwargs: (
        inputs.append(input_obj), investigate_result()
    )[1]
    flow.run_incident("C-LINKED", "inc-0001-staleprices")

    assert inputs and inputs[0]["alert_text"] == ALERT_TEXT
    linked = inputs[0]["linked_runbook"]
    assert linked["alert_rule"] == "StalePrices"
    assert linked["path"] == "runbooks/stale-prices.md"
    assert linked["text"] == body
    event = next(ev for ev in flow.events.get("C-LINKED") if ev["type"] == "investigate_input")
    assert event["data"]["linked_runbook_text"] == body


def test_run_incident_without_link_passes_no_runbook_text():
    store = MemoryStore()
    flow = make_flow(store, OTHER_ALERT_TEXT)
    inputs = []
    flow.agent_turn = lambda cid, turn, status_ts, input_obj, **kwargs: (
        inputs.append(input_obj), investigate_result()
    )[1]
    flow.run_incident("C-UNLINKED", "inc-0002-orderqueuebacklog")

    assert inputs and "linked_runbook" not in inputs[0]
    event = next(ev for ev in flow.events.get("C-UNLINKED") if ev["type"] == "investigate_input")
    assert event["data"]["alert_rule"] == "OrderQueueBacklog"
    assert event["data"]["linked_runbook_text"] == ""


def test_extract_summary_prefers_front_matter_summary():
    body = "---\nsummary: a short retrieval summary\n---\n# Heading\nbody line\n"
    assert knowledge.extract_summary(body) == "a short retrieval summary"


def test_search_terms_keep_alert_names_and_split_path_punctuation():
    assert knowledge._query_terms("StalePrices db-pool services/orders-sync.md") == [
        "staleprices", "db", "pool", "services", "orders", "sync", "md",
    ]


def test_memory_search_ranks_metadata_ignores_body_and_caps_results():
    store = MemoryStore()
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="services/orders-sync.md", body="# card\n",
        title="orders alert rules", summary="orders alert metrics and fix actions",
    )
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="incidents/old.md", body="# note\n",
        title="orders note", summary="alert note",
    )
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="docs/body-only.md", body="orders alert in the body only\n",
        title="unrelated", summary="nothing matching",
    )
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="runbooks/db-pool.md", body="# no matching words\n",
        title="db-pool.md", summary="nothing matching",
    )

    hits = knowledge.search_documents(store, DEFAULT_ORG_ID, "orders alert", limit=5)
    assert [hit["path"] for hit in hits] == ["services/orders-sync.md", "incidents/old.md"]
    assert knowledge.search_documents(store, DEFAULT_ORG_ID, "db pool", limit=5)[0]["path"] == "runbooks/db-pool.md"
    assert all(set(hit) == {"path", "title", "snippet"} for hit in hits)
    assert all(len(hit["snippet"]) <= knowledge.SNIPPET_MAX_CHARS for hit in hits)

    one = knowledge.search_documents(store, DEFAULT_ORG_ID, "orders alert", limit=1)
    assert len(one) == 1
    assert one[0]["path"] == "services/orders-sync.md"


def test_snippet_is_capped_and_never_uses_body():
    store = MemoryStore()
    secret = "BODY-SECRET-THAT-MUST-NOT-RETURN"
    long_summary = "needle " + "x" * 400
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="runbooks/long.md", body=secret,
        title="long", summary=long_summary,
    )
    hits = knowledge.search_documents(store, DEFAULT_ORG_ID, "needle", limit=5)
    assert len(hits) == 1
    assert len(hits[0]["snippet"]) <= knowledge.SNIPPET_MAX_CHARS
    assert secret not in json.dumps(hits)


def run_helper(args, env):
    return subprocess.run(
        [str(ROOT / "agent" / "bin" / "cinipal-knowledge"), *args],
        text=True,
        capture_output=True,
        env=env,
        timeout=10,
    )


def test_knowledge_helper_output_shape_limit_and_no_full_text(tmp_path):
    secret = "FULL-TEXT-SECRET"
    fake = tmp_path / "fake-index.json"
    fake.write_text(json.dumps({"results": [
        {"path": "runbooks/a.md", "title": "A", "snippet": "alpha", "body": secret},
        {"path": "runbooks/b.md", "title": "B", "snippet": "z" * 300, "body": secret},
        {"path": "runbooks/c.md", "title": "C", "snippet": "gamma", "body": secret},
    ]}))
    env = dict(os.environ)
    env["CINIPAL_KNOWLEDGE_FAKE_INDEX"] = str(fake)

    proc = run_helper(["search", "cache", "--limit", "2"], env)
    assert proc.returncode == 0, proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert len(lines) == 2
    rows = [json.loads(line) for line in lines]
    assert all(set(row) == {"path", "title", "snippet"} for row in rows)
    assert rows[0]["path"] == "runbooks/a.md"
    assert len(rows[1]["snippet"]) == 240
    assert secret not in proc.stdout


def test_knowledge_helper_rejects_bad_arguments(tmp_path):
    env = dict(os.environ)
    env["CINIPAL_KNOWLEDGE_FAKE_INDEX"] = str(tmp_path / "missing.json")
    assert run_helper([], env).returncode == 2
    assert run_helper(["search"], env).returncode == 2
    assert run_helper(["search", "x", "--limit", "0"], env).returncode == 2
    assert run_helper(["search", "x", "--limit", "21"], env).returncode == 2
    assert run_helper(["lookup", "x"], env).returncode == 2


def test_prompt_teaches_search_before_reading():
    prompt = (ROOT / "agent" / "prompt-investigate.md").read_text()
    assert "cinipal-knowledge search '<query>' [--limit 5]" in prompt
    assert "linked_runbook" in prompt
    assert "never full text" in prompt
    assert re.search(r"Read with the\s+Read tool only the files the searches return", prompt)
    entry = (ROOT / "agent" / "bin" / "cinipal-agent").read_text()
    dockerfile = (ROOT / "agent" / "Dockerfile").read_text()
    assert "Bash(cinipal-knowledge *)" in entry
    assert "agent/bin/cinipal-knowledge" in dockerfile


def test_internal_search_endpoint_requires_token_and_returns_snippets(monkeypatch):
    from app.main import build

    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setenv("KNOWLEDGE_SEARCH_TOKEN", "unit-search-token")
    monkeypatch.setattr(WebClient, "auth_test", lambda self, token=None: {"ok": True, "user_id": "UBOT"})
    store = MemoryStore()
    knowledge.put_document_version(
        store, DEFAULT_ORG_ID, path="runbooks/stale-prices.md", body="# body secret\n",
        title="StalePrices runbook", summary="stale price cache reset",
    )
    _handler, api, _judge = build({"user_id": "UBOT", "bot_id": "BBOT"}, store=store)
    client = TestClient(api)

    assert client.get("/internal/knowledge/search", params={"q": "stale"}).status_code == 401
    response = client.get(
        "/internal/knowledge/search",
        params={"q": "stale", "limit": 5},
        headers={"Authorization": "Bearer unit-search-token"},
    )
    assert response.status_code == 200
    rows = response.json()["results"]
    assert rows == [{
        "path": "runbooks/stale-prices.md",
        "title": "StalePrices runbook",
        "snippet": "stale price cache reset",
    }]
    assert "body secret" not in response.text
