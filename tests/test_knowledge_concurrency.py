"""Unit tests for M11-14 concurrent replace race and persistent-conflict 409 after retry."""

import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.knowledge_files import ConcurrentWriteConflictError, InMemoryKnowledgeFileStore  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 20, 30, 0, tzinfo=timezone.utc)


def _client_for(store: InMemoryKnowledgeFileStore):
    auth_store = MemoryAuthStore()
    user = auth_store.create_local_user(ORG_ID, "race@example.com", "pw", role="member")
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
    app = create_app(auth_store=auth_store, knowledge_store=store, org_id=ORG_ID, clock=lambda: NOW)
    return TestClient(app), {"Authorization": f"Bearer {plain}"}


def test_two_concurrent_replaces_with_same_if_match_produce_one_200_and_one_412():
    store = InMemoryKnowledgeFileStore()
    client, hdr = _client_for(store)
    url = "/api/v1/knowledge/files/user_generated/shared.md"

    created = client.put(
        url,
        headers={**hdr, "Content-Type": "text/markdown", "If-None-Match": "*"},
        content=b"initial",
    )
    assert created.status_code == 201
    etag = created.headers["ETag"]

    barrier = threading.Barrier(2)
    statuses: list[int] = []

    def _worker(payload: bytes) -> None:
        barrier.wait()
        resp = client.put(
            url,
            headers={**hdr, "Content-Type": "text/markdown", "If-Match": etag},
            content=payload,
        )
        statuses.append(resp.status_code)

    t1 = threading.Thread(target=_worker, args=(b"writer-1",))
    t2 = threading.Thread(target=_worker, args=(b"writer-2",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert sorted(statuses) == [200, 412]


def test_persistent_conflict_retries_once_then_returns_409():
    attempts: list[int] = []

    def _always_conflict(_path: str, attempt: int) -> None:
        attempts.append(attempt)
        raise ConcurrentWriteConflictError("simulated row conflict")

    store = InMemoryKnowledgeFileStore(conflict_hook=_always_conflict)
    client, hdr = _client_for(store)
    resp = client.put(
        "/api/v1/knowledge/files/user_generated/contended.md",
        headers={**hdr, "Content-Type": "text/markdown", "If-None-Match": "*"},
        content=b"data",
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"
    assert attempts == [0, 1]
