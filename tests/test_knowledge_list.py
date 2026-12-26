"""Unit tests for M11-13 paged knowledge file listing, metadata, and root enforcement over HTTP."""

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.knowledge_files import InMemoryKnowledgeFileStore  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 18, 0, 0, tzinfo=timezone.utc)


def _setup():
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "member@example.com", "pw", role="member")
    personal = generate_api_key("personal")
    mcp = generate_api_key("mcp")
    for kind, plain in (("personal", personal), ("mcp", mcp)):
        auth_store.add_api_key(
            ApiKey(
                id=str(uuid.uuid4()),
                org_id=ORG_ID,
                kind=kind,
                owner_user_id=user.id,
                prefix=key_prefix(plain),
                key_hash=hash_api_key(plain),
                created_by=user.id,
                created_at=NOW,
            )
        )
    kb_store = InMemoryKnowledgeFileStore()
    for i in range(60):
        kb_store.put_file(
            ORG_ID,
            f"user_generated/doc-{i:03d}.md",
            body=f"# Doc {i}\n".encode("utf-8"),
            content_type="text/markdown",
            now=NOW,
        )
    app = create_app(auth_store=auth_store, knowledge_store=kb_store, org_id=ORG_ID, clock=lambda: NOW)
    return TestClient(app), personal, mcp


def test_list_defaults_max_per_page_and_root_validation_over_http():
    client, personal, _mcp = _setup()
    hdr = {"Authorization": f"Bearer {personal}"}

    # Default page 1 returns 50 items out of 60.
    p1 = client.get("/api/v1/knowledge/files", headers=hdr)
    assert p1.status_code == 200
    assert len(p1.json()["files"]) == 50
    assert p1.json()["total"] == 60

    # Page 2 returns the remaining 10 items.
    p2 = client.get("/api/v1/knowledge/files?page=2&per_page=50", headers=hdr)
    assert p2.status_code == 200
    assert len(p2.json()["files"]) == 10

    # per_page=101 -> 400 invalid_argument.
    bad = client.get("/api/v1/knowledge/files?per_page=101", headers=hdr)
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_argument"

    # Metadata for valid path succeeds; disallowed root returns 400.
    ok_meta = client.get("/api/v1/knowledge/files/user_generated/doc-000.md", headers=hdr)
    assert ok_meta.status_code == 200
    assert ok_meta.json()["content_type"] == "text/markdown"

    bad_root = client.get("/api/v1/knowledge/files/memories/secret.md", headers=hdr)
    assert bad_root.status_code == 400
    assert bad_root.json()["error"]["code"] == "invalid_argument"
