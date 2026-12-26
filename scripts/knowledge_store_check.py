"""Real-Postgres knowledge-store check for M10-01 (not a locked test).

Run with the stack up:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/knowledge_store_check.py

The check uses unique synthetic ids, writes no Slack messages and starts no agent. It restarts
the connector container once, then verifies that an open runbook draft, a pending fix proposal
and the agent session id are still usable in a fresh process.
"""

import os
import subprocess
import sys
import time
import uuid

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
CONNECTOR_IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")
PROJECT = os.environ.get("COMPOSE_PROJECT_NAME", "cinipal")


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def docker(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def run_in_connector(code: str, db_url: str, extra_env: dict[str, str]) -> None:
    cmd = ["docker", "run", "--rm", "-i", "--network", NETWORK, "-e", f"DATABASE_URL={db_url}"]
    for key, value in extra_env.items():
        cmd.extend(["-e", f"{key}={value}"])
    cmd.extend([CONNECTOR_IMAGE, "python", "-"])
    proc = subprocess.run(cmd, input=code, text=True, capture_output=True)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.returncode != 0:
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        raise RuntimeError(f"connector check process exited with {proc.returncode}")


PHASE_1 = r"""
import os
import pathlib
import re
import tempfile
from datetime import datetime, timezone

import psycopg

from app import kb
from app.runbook import DraftStore
from app.store import DEFAULT_ORG_ID, PostgresStore, investigations, knowledge, migrate, proposals, sessions

url = os.environ["DATABASE_URL"]
tag = os.environ["CHECK_TAG"]
cid = os.environ["CHECK_CHANNEL"]
draft_id = os.environ["CHECK_DRAFT_ID"]
proposal_id = os.environ["CHECK_PROPOSAL_ID"]
agent_session = os.environ["CHECK_AGENT_SESSION"]

migrate.apply_migrations(url)
assert migrate.apply_migrations(url) == []
with psycopg.connect(url) as conn:
    for table in ("knowledge_documents", "knowledge_versions"):
        col = conn.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s AND column_name = 'org_id'",
            (table,),
        ).fetchone()
        assert col == ("uuid", "NO"), f"{table} org_id mismatch: {col}"
print("OK knowledge tables exist with org_id uuid NOT NULL")

store = PostgresStore(url)
rid = f"kcheck-{tag}"
rel = f"runbooks/{rid}.md"
with tempfile.TemporaryDirectory(prefix="knowledge-check-") as td:
    root = pathlib.Path(td)
    seed_dir = root / "seed"
    volume = root / "volume"
    (seed_dir / "runbooks").mkdir(parents=True)
    volume.mkdir()
    (seed_dir / "runbooks" / f"{rid}.md").write_text("# Check\nv1\n", encoding="utf-8")

    kb.seed(str(volume), str(seed_dir), store=store)
    doc = knowledge.get_document(store, DEFAULT_ORG_ID, rel)
    assert doc and doc["version"] == 1
    versions_before = len(knowledge.list_documents(store, DEFAULT_ORG_ID, prefix=f"runbooks/{rid}"))
    kb.seed(str(volume), str(seed_dir), store=store)
    doc_after = knowledge.get_document(store, DEFAULT_ORG_ID, rel)
    assert doc_after["version"] == 1
    assert len(knowledge.list_documents(store, DEFAULT_ORG_ID, prefix=f"runbooks/{rid}")) == versions_before
    print("OK seed import is idempotent")

    meta = kb.metadata(rel, store=store)
    assert meta["path"] == rel and meta["content_type"] == "text/markdown"
    assert re.fullmatch(r"[0-9a-f]{64}", meta["sha256"])
    assert meta["etag"] == f'"{meta["sha256"]}"'
    assert meta["size_bytes"] == len("# Check\nv1\n".encode())
    assert meta["created_at"] and meta["updated_at"]
    print("OK metadata fields and SHA format verified")

    kb.save_runbook(rid, "# Check", "v2", datetime.now(timezone.utc), str(volume),
                    base=kb.runbook_sha(rid, str(volume), store=store), store=store, created_by="knowledge-check")
    assert knowledge.get_document(store, DEFAULT_ORG_ID, rel)["version"] == 2
    assert knowledge.get_document_body(store, DEFAULT_ORG_ID, rel, version=1) == "# Check\nv1\n"
    current = knowledge.get_document_body(store, DEFAULT_ORG_ID, rel)
    assert current == "# Check\nv2\n"
    assert (volume / "runbooks" / f"{rid}.md").read_text(encoding="utf-8") == current
    print("OK save appends one version, keeps old bytes and projects the file")

    legacy = root / "runbook-drafts.json"
    legacy.write_text('{"' + draft_id + '-legacy": {"id": "' + draft_id + '-legacy", "state": "open", "runbook_id": "'
                      + rid + '", "text": "legacy"}}', encoding="utf-8")
    imported = DraftStore(store, legacy_path=str(legacy))
    assert imported.legacy_imported == 1 and imported.get(draft_id + "-legacy")["state"] == "open"
    print("OK legacy runbook-drafts.json import keeps an open draft")

DraftStore(store).put({
    "id": draft_id,
    "state": "open",
    "channel": cid,
    "channel_name": "inc-kcheck-" + tag,
    "message_ts": "1700000100.000100",
    "runbook_id": rid,
    "kind": "update",
    "base_sha": kb.runbook_sha(rid, store=store),
    "text": "# Draft\n",
    "created_at": datetime.now(timezone.utc).isoformat(),
})
inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, cid, "")
sessions.create_session(store, DEFAULT_ORG_ID, inv["id"], agent_session_id=agent_session, status="running")
proposals.create_proposal(
    store,
    DEFAULT_ORG_ID,
    proposal_id=proposal_id,
    investigation_id=inv["id"],
    slack_channel_id=cid,
    slack_ts="1700000101.000100",
    action="rebuild_price_cache",
    target="orders-sync",
    params={},
    reason="knowledge_store_check restart test",
    state="pending",
)
print("OK open draft, pending proposal and agent session written before restart")
"""

PHASE_2 = r"""
import os
from unittest.mock import MagicMock

from app.eventlog import EventLog
from app.flow import Flow
from app.runbook import DraftStore
from app.store import DEFAULT_ORG_ID, PostgresStore, proposals, sessions, investigations

url = os.environ["DATABASE_URL"]
cid = os.environ["CHECK_CHANNEL"]
draft_id = os.environ["CHECK_DRAFT_ID"]
proposal_id = os.environ["CHECK_PROPOSAL_ID"]
agent_session = os.environ["CHECK_AGENT_SESSION"]
store = PostgresStore(url)

drafts = DraftStore(store)
draft = drafts.get(draft_id)
assert draft and draft["state"] == "open", f"draft missing or not open after restart: {draft}"
claimed = drafts.claim(draft_id, "saving")
assert claimed and claimed["state"] == "saving"

client = MagicMock()
client.users_info.return_value = {"user": {"is_bot": False, "real_name": "Knowledge Check"}}
flow = Flow(client, "UBOT", "BBOT", EventLog("/tmp/unused.jsonl", store=store), store=store)
flow.runbooks.save(claimed, {"real_name": "Knowledge Check"}, "U-KCHECK", claimed["text"], False, "test-hook")
saved_draft = drafts.get(draft_id)
assert saved_draft and saved_draft["state"] == "saved", f"draft was not saved: {saved_draft}"
print("OK open runbook draft survived the connector restart and approval saved it")

assert proposals.get_proposal(store, DEFAULT_ORG_ID, proposal_id)["state"] == "pending"
assert flow.sessions[cid] == agent_session
inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, cid, "")
latest = sessions.get_latest_session(store, DEFAULT_ORG_ID, inv["id"])
assert latest["agent_session_id"] == agent_session
print("OK agent session id survived unchanged; the volume name remains cinipal-agent-state-" + cid)

executed = []
flow.execute = lambda channel, proposal, pid, user: executed.append((channel, pid, user, proposal["plan"]["path"]))
flow.on_click({"actions": [{"value": proposal_id}], "user": {"id": "U-KCHECK"},
               "_cinipal_click_source": "test-hook"}, approve=True)
assert executed == [(cid, proposal_id, "U-KCHECK", "rebuild-price-cache")], executed
persisted = proposals.get_proposal(store, DEFAULT_ORG_ID, proposal_id)
assert persisted["state"] == "approved" and persisted["decided_by"] == "U-KCHECK"
print("OK pending fix proposal survived the connector restart and Approve still ran")
"""


def connector_ids() -> list[str]:
    out = docker(
        "ps", "-q",
        "--filter", f"label=com.docker.compose.project={PROJECT}",
        "--filter", "label=com.docker.compose.service=connector",
        "--filter", "label=com.docker.compose.oneoff=False",
    ).stdout.split()
    return out


def wait_connector_healthy(container_id: str, timeout: float = 120) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = docker("inspect", "--format", "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}", container_id)
        state = res.stdout.strip()
        if state in ("healthy", "running"):
            return True
        time.sleep(2)
    return False


def main() -> int:
    db_url = database_url()
    tag = uuid.uuid4().hex[:10]
    env = {
        "CHECK_TAG": tag,
        "CHECK_CHANNEL": f"C-KCHECK-{tag}",
        "CHECK_DRAFT_ID": f"rb-kcheck-{tag}",
        "CHECK_PROPOSAL_ID": f"prop-kcheck-{tag}",
        "CHECK_AGENT_SESSION": f"agent-session-{tag}",
    }
    try:
        run_in_connector(PHASE_1, db_url, env)
    except Exception as e:
        print(f"FAIL phase 1: {e}", file=sys.stderr)
        return 1

    ids = connector_ids()
    if not ids:
        print("ENV NOT READY: no running connector container to restart", file=sys.stderr)
        return 2
    result = docker("restart", ids[0], timeout=180)
    if result.returncode != 0 or not wait_connector_healthy(ids[0]):
        print(f"FAIL connector restart: {result.stderr.strip()}", file=sys.stderr)
        return 1
    print("OK connector container restarted")

    try:
        run_in_connector(PHASE_2, db_url, env)
    except Exception as e:
        print(f"FAIL phase 2: {e}", file=sys.stderr)
        return 1
    print("KNOWLEDGE STORE CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
