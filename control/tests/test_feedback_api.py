"""M07-10: POST /api/v1/investigations/{id}/feedback validation and storage."""

from uuid import uuid4

from fastapi.testclient import TestClient

from app.store import feedback as store_feedback
from app.store import investigations, proposals
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore


def _world(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, store, DEFAULT_ORG_ID)
    assert check_route_permissions(app) == []
    member = store.create_local_user(
        DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
    )
    token = app.state.sessions.start(member, auth_method="local")
    client = TestClient(app, base_url=settings.public_url, follow_redirects=False)
    client.cookies.set("cinipal_session", token)
    client.cookies.set("cinipal_csrf", "csrf-tok")
    return store, member, client


def _post(client, investigation_id: str, body: dict):
    return client.post(
        f"/api/v1/investigations/{investigation_id}/feedback",
        json=body,
        headers={"X-CSRF-Token": "csrf-tok"},
    )


def test_feedback_api_rejects_unknown_investigation_and_invalid_vote(tmp_path):
    store, member, client = _world(tmp_path)
    inv = investigations.create_investigation(store.db, DEFAULT_ORG_ID, owner_id=member.id, status="open")

    missing = _post(client, str(uuid4()), {"vote": "up"})
    assert missing.status_code == 404

    bad = _post(client, inv["id"], {"vote": "sideways"})
    assert bad.status_code == 422

    missing_vote = _post(client, inv["id"], {"comment": "no vote"})
    assert missing_vote.status_code == 422


def test_feedback_api_stores_vote_without_changing_investigation_status(tmp_path):
    store, member, client = _world(tmp_path)
    inv = investigations.create_investigation(store.db, DEFAULT_ORG_ID, owner_id=member.id, status="open")
    proposals_before = dict(store.db.db.proposals)

    up = _post(client, inv["id"], {"vote": "up"})
    assert up.status_code == 200
    assert up.json()["vote"] == "up"
    assert up.json()["value"] == "up"

    token = "xoxb-synthetic-feedback-token"
    down = _post(client, inv["id"], {"vote": "down", "comment": f"Wrong cause {token}"})
    assert down.status_code == 200
    body = down.json()
    assert body["vote"] == "down"
    assert token not in (body["comment"] or "")
    assert "[redacted]" in (body["comment"] or "")

    rows = store_feedback.list_feedback(store.db, DEFAULT_ORG_ID, inv["id"])
    assert len(rows) == 1
    assert rows[0]["direction"] == "down"
    events = store_feedback.list_feedback_events(store.db, DEFAULT_ORG_ID, inv["id"])
    assert events[-1]["previous_vote"] == "up"

    after = investigations.get_investigation(store.db, DEFAULT_ORG_ID, inv["id"])
    assert after is not None
    assert after["status"] == "open"
    assert store.db.db.proposals == proposals_before
    assert proposals.list_proposals(store.db, DEFAULT_ORG_ID) == []
