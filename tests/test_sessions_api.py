"""Unit tests for M11-04 Sessions REST API: idempotency, follow-ups, cap, ownership, and persistence."""

import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app import create_app  # noqa: E402
from api.sessions import WINDOW_CONFLICT_MESSAGE, SessionRepository  # noqa: E402
from control.auth import generate_api_key, hash_api_key, key_prefix  # noqa: E402
from control.store import ApiKey, MemoryAuthStore  # noqa: E402

ORG_ID = "00000000-0000-0000-0000-000000000001"
NOW = datetime(2026, 12, 26, 17, 0, 0, tzinfo=timezone.utc)


def _setup(tmp_path: Path | None = None):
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
    turns: list[dict] = []
    storage = tmp_path / "sessions.json" if tmp_path else None
    repo = SessionRepository(storage_path=storage)
    app = create_app(
        auth_store=auth_store,
        session_repo=repo,
        session_agent_runner=turns.append,
        org_id=ORG_ID,
        clock=lambda: NOW,
    )
    return TestClient(app), repo, turns, k1, k2


def test_validation_idempotency_and_messages_visibility(tmp_path: Path):
    client, _repo, turns, k1, _k2 = _setup(tmp_path)
    hdr = {"Authorization": f"Bearer {k1}"}

    # Missing input or idempotency_key -> 400.
    assert client.post("/api/v1/sessions", headers=hdr, json={"idempotency_key": "k1"}).status_code == 400
    assert client.post("/api/v1/sessions", headers=hdr, json={"input": "check latency"}).status_code == 400
    # 129-char idempotency_key -> 400.
    assert (
        client.post(
            "/api/v1/sessions",
            headers=hdr,
            json={"input": "check", "idempotency_key": "x" * 129},
        ).status_code
        == 400
    )

    # New key -> 201, starts 1 turn, no 'messages' in POST response.
    body = {"input": "Why is checkout slow?", "idempotency_key": "idem-1", "thinking_mode": "deep"}
    r1 = client.post("/api/v1/sessions", headers=hdr, json=body)
    assert r1.status_code == 201
    s1 = r1.json()
    assert "messages" not in s1
    assert len(turns) == 1

    # Repeating same key & body -> 200 with same session id, no second turn started.
    r2 = client.post("/api/v1/sessions", headers=hdr, json=body)
    assert r2.status_code == 200
    assert r2.json()["id"] == s1["id"]
    assert "messages" not in r2.json()
    assert len(turns) == 1

    # List never includes messages; single GET includes messages.
    listed = client.get("/api/v1/sessions", headers=hdr).json()["items"]
    assert len(listed) == 1
    assert "messages" not in listed[0]

    single = client.get(f"/api/v1/sessions/{s1['id']}", headers=hdr).json()
    assert len(single["messages"]) == 1
    assert single["messages"][0]["content"] == "Why is checkout slow?"

    # Rows survive a process restart (new repository reading the same storage file).
    restarted = SessionRepository(storage_path=tmp_path / "sessions.json")
    assert restarted.get_session(ORG_ID, s1["id"])["id"] == s1["id"]


def test_concurrency_cap_15_counting_followups_and_recovery():
    client, repo, _turns, k1, _k2 = _setup()
    hdr = {"Authorization": f"Bearer {k1}"}

    session_ids: list[str] = []
    for i in range(14):
        r = client.post(
            "/api/v1/sessions",
            headers=hdr,
            json={"input": f"inc {i}", "idempotency_key": f"cap-{i}"},
        )
        assert r.status_code == 201
        session_ids.append(r.json()["id"])

    # Make the 15th active session a follow-up in flight.
    s15 = client.post(
        "/api/v1/sessions",
        headers=hdr,
        json={"input": "base", "idempotency_key": "cap-14"},
    ).json()["id"]
    repo.mark_idle(ORG_ID, s15)
    fu = client.post(
        "/api/v1/sessions",
        headers=hdr,
        json={"input": "follow up", "idempotency_key": "cap-14-fu", "follow_up_session_id": s15},
    )
    assert fu.status_code == 201
    assert fu.json()["status"] == "follow_up_running"

    # 16th running request -> 429 resource_exhausted with retry_after=30 and Retry-After: 30 header.
    r16 = client.post(
        "/api/v1/sessions",
        headers=hdr,
        json={"input": "too many", "idempotency_key": "cap-16"},
    )
    assert r16.status_code == 429
    assert r16.json()["error"]["code"] == "resource_exhausted"
    assert r16.json()["error"]["retry_after"] == 30
    assert r16.headers["Retry-After"] == "30"

    # Once one finishes, the next request succeeds.
    repo.mark_idle(ORG_ID, session_ids[0])
    ok = client.post(
        "/api/v1/sessions",
        headers=hdr,
        json={"input": "now fits", "idempotency_key": "cap-17"},
    )
    assert ok.status_code == 201


def test_followup_ownership_403_window_409_and_agent_session_reuse():
    client, repo, turns, k1, k2 = _setup()
    hdr1 = {"Authorization": f"Bearer {k1}"}
    hdr2 = {"Authorization": f"Bearer {k2}"}

    created = client.post(
        "/api/v1/sessions",
        headers=hdr1,
        json={
            "input": "check pricing",
            "idempotency_key": "own-1",
            "time": {"start": "2026-12-26T16:00:00Z", "end": "2026-12-26T17:00:00Z"},
        },
    ).json()
    sid = created["id"]
    repo.mark_idle(ORG_ID, sid)

    # Another key -> 403 permission_denied.
    other = client.post(
        "/api/v1/sessions",
        headers=hdr2,
        json={"input": "hijack", "idempotency_key": "own-2", "follow_up_session_id": sid},
    )
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "permission_denied"

    # Different time window -> 409 conflict and no turn started.
    turns_before = len(turns)
    diff_window = client.post(
        "/api/v1/sessions",
        headers=hdr1,
        json={
            "input": "expand window",
            "idempotency_key": "own-3",
            "follow_up_session_id": sid,
            "time": {"start": "2026-12-26T15:00:00Z", "end": "2026-12-26T17:00:00Z"},
        },
    )
    assert diff_window.status_code == 409
    assert WINDOW_CONFLICT_MESSAGE in diff_window.json()["error"]["message"]
    assert len(turns) == turns_before

    # Same owner & compatible window -> resumes the exact same agent_session_id.
    resumed = client.post(
        "/api/v1/sessions",
        headers=hdr1,
        json={"input": "dig deeper", "idempotency_key": "own-4", "follow_up_session_id": sid},
    )
    assert resumed.status_code == 201
    assert resumed.json()["agent_session_id"] == created["agent_session_id"]
    assert turns[-1]["agent_session_id"] == created["agent_session_id"]
