"""Unit tests for M11-14 knowledge files HTTP semantics: ETag, If-None-Match, If-Match, DELETE, 304 download."""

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
NOW = datetime(2026, 12, 26, 20, 0, 0, tzinfo=timezone.utc)


def _setup(kb_store: InMemoryKnowledgeFileStore | None = None):
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "editor@example.com", "pw", role="member")
    plain = generate_api_key("personal")
    auth_store.add_api_key(
        ApiKey(
            id=str(uuid.uuid4()),
            org_id=ORG_ID,
            kind="personal",
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=NOW,
        )
    )
    store = kb_store or InMemoryKnowledgeFileStore()
    app = create_app(auth_store=auth_store, knowledge_store=store, org_id=ORG_ID, clock=lambda: NOW)
    return TestClient(app), store, {"Authorization": f"Bearer {plain}"}


def test_create_replace_preconditions_download_headers_304_and_delete():
    client, _store, hdr = _setup()
    path = "user_generated/runbook-note.md"
    url = f"/api/v1/knowledge/files/{path}"

    # PUT without If-None-Match on new path -> 412 and writes nothing.
    r0 = client.put(url, headers={**hdr, "Content-Type": "text/markdown"}, content=b"# v1\n")
    assert r0.status_code == 412
    assert client.get(url, headers=hdr).status_code == 404

    # Create with If-None-Match: * -> 201 with Location and strong quoted ETag.
    r1 = client.put(
        url,
        headers={**hdr, "Content-Type": "text/markdown", "If-None-Match": "*"},
        content=b"# v1\n",
    )
    assert r1.status_code == 201
    assert r1.headers["Location"] == url
    etag1 = r1.headers["ETag"]
    assert etag1.startswith('"') and etag1.endswith('"')

    # PUT with If-None-Match: * on existing path -> 412.
    assert (
        client.put(
            url,
            headers={**hdr, "Content-Type": "text/markdown", "If-None-Match": "*"},
            content=b"# dup\n",
        ).status_code
        == 412
    )

    # Wrong If-Match -> 412.
    assert (
        client.put(
            url,
            headers={**hdr, "Content-Type": "text/markdown", "If-Match": '"wrong"'},
            content=b"# v2\n",
        ).status_code
        == 412
    )

    # Correct If-Match -> 200 with new ETag.
    r2 = client.put(
        url,
        headers={**hdr, "Content-Type": "text/markdown", "If-Match": etag1},
        content=b"# v2 updated\n",
    )
    assert r2.status_code == 200
    etag2 = r2.headers["ETag"]
    assert etag2 != etag1

    # Download with matching If-None-Match -> 304 empty body.
    dl_304 = client.get(f"{url}/content", headers={**hdr, "If-None-Match": etag2})
    assert dl_304.status_code == 304
    assert dl_304.content == b""

    # Download without If-None-Match -> 200 with all 5 required headers.
    dl = client.get(f"{url}/content", headers=hdr)
    assert dl.status_code == 200
    assert dl.content == b"# v2 updated\n"
    assert dl.headers["Content-Disposition"] == 'attachment; filename="runbook-note.md"'
    assert dl.headers["Content-Length"] == str(len(b"# v2 updated\n"))
    assert dl.headers["ETag"] == etag2
    assert dl.headers["Cache-Control"] == "private, no-cache, must-revalidate"
    assert dl.headers["X-Content-Type-Options"] == "nosniff"

    # DELETE -> 204, second DELETE -> 404, file is no longer listed.
    assert client.delete(url, headers=hdr).status_code == 204
    assert client.delete(url, headers=hdr).status_code == 404
    assert client.get("/api/v1/knowledge/files", headers=hdr).json()["files"] == []
