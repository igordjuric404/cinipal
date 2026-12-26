"""Unit tests for M11-07 standalone chats visibility, share token, and idempotent escalation."""

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.chats import InMemoryChatRepository  # noqa: E402
from api.investigations import InMemoryInvestigationRepository  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 21, 0, 0, tzinfo=timezone.utc)


def _setup():
    auth_store = MemoryAuthStore()
    u1 = auth_store.create_local_user(ORG_ID, "alice@example.com", "pw", role="member")
    u2 = auth_store.create_local_user(ORG_ID, "bob@example.com", "pw", role="member")
    k1 = generate_api_key("personal")
    k2 = generate_api_key("personal")
    for u, plain in ((u1, k1), (u2, k2)):
        auth_store.add_api_key(
            ApiKey(
                id=str(uuid.uuid4()),
                org_id=ORG_ID,
                kind="personal",
                owner_user_id=u.id,
                prefix=key_prefix(plain),
                key_hash=hash_api_key(plain),
                created_by=u.id,
                created_at=NOW,
            )
        )
    inv_repo = InMemoryInvestigationRepository(public_url="https://app.cinipal.test")
    chat_repo = InMemoryChatRepository()
    app = create_app(
        auth_store=auth_store,
        investigation_repo=inv_repo,
        chat_repo=chat_repo,
        org_id=ORG_ID,
        clock=lambda: NOW,
    )
    return TestClient(app), inv_repo, {"Authorization": f"Bearer {k1}"}, {"Authorization": f"Bearer {k2}"}


def test_me_vs_org_visibility_share_token_and_idempotent_escalate():
    client, inv_repo, alice_hdr, bob_hdr = _setup()

    # Me-chat: visible to Alice, 404 to Bob, has no share token.
    me_chat = client.post(
        "/api/v1/chats",
        headers=alice_hdr,
        json={"owner_type": "me", "title": "Private scratchpad", "origin": "web"},
    ).json()
    assert me_chat["share_token"] is None
    assert client.get(f"/api/v1/chats/{me_chat['id']}", headers=alice_hdr).status_code == 200
    assert client.get(f"/api/v1/chats/{me_chat['id']}", headers=bob_hdr).status_code == 404

    # Organization chat: visible to every org member and openable via share_token.
    org_chat = client.post(
        "/api/v1/chats",
        headers=alice_hdr,
        json={"owner_type": "organization", "title": "Checkout latency Q&A", "origin": "slack"},
    ).json()
    assert org_chat["share_token"]
    assert client.get(f"/api/v1/chats/{org_chat['id']}", headers=bob_hdr).status_code == 200
    shared = client.get(f"/api/v1/chats/shared/{org_chat['share_token']}", headers=bob_hdr)
    assert shared.status_code == 200
    assert shared.json()["id"] == org_chat["id"]

    # Unknown / non-org share token -> 404.
    assert client.get("/api/v1/chats/shared/not-a-valid-token", headers=bob_hdr).status_code == 404

    # Escalate creates 1 investigation; repeating returns the same investigation id without a second job.
    e1 = client.post(f"/api/v1/chats/{org_chat['id']}/escalate", headers=alice_hdr)
    assert e1.status_code == 200
    inv_id = e1.json()["investigation_id"]
    assert e1.json()["deduped"] is False
    assert len(inv_repo.enqueued_jobs) == 1

    e2 = client.post(f"/api/v1/chats/{org_chat['id']}/escalate", headers=bob_hdr)
    assert e2.status_code == 200
    assert e2.json()["investigation_id"] == inv_id
    assert e2.json()["deduped"] is True
    assert len(inv_repo.enqueued_jobs) == 1
