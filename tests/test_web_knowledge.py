"""M10-16: Knowledge Bank web views, memory decide/download, and feedback filter."""

from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from app.store import investigations, knowledge_proposals
from app.store import feedback as store_feedback
from control.app import create_app
from control.authz import check_route_permissions
from control.knowledge_bank import decide_memory, download_memory, list_feedback, list_memories, list_wiki_documents
from control.passwords import hash_password
from control.security import SESSION_COOKIE
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore

FACT = "The price cache refreshes on Mondays."


class World:
    def __init__(self, tmp_path) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID)
        assert check_route_permissions(self.app) == []
        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
        )
        self.kb = self.store.db

    def client_as(self, user) -> TestClient:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        client.cookies.set(SESSION_COOKIE, self.app.state.sessions.start(user, auth_method="local"))
        assert client.get("/auth/providers").status_code == 200
        return client

    def propose_memory(self, title: str = "Price cache schedule", slug: str = "price-cache-schedule") -> tuple[dict, dict]:
        inv = investigations.create_investigation(self.kb, DEFAULT_ORG_ID, slack_channel_id="C-WEB")
        prop = knowledge_proposals.create_proposal(
            self.kb,
            DEFAULT_ORG_ID,
            kind="memory",
            source="investigation",
            target_path=f"memories/{slug}.md",
            body=FACT,
            title=title,
            investigation_id=inv["id"],
            metadata={"session_url": f"/investigations/{inv['id']}"},
        )
        return inv, prop


def test_wiki_lists_kb_documents_read_only(tmp_path):
    world = World(tmp_path)
    rows = list_wiki_documents(world.kb, DEFAULT_ORG_ID)
    assert any(row["path"] == "services/orders-sync.md" for row in rows)
    client = world.client_as(world.member)
    listed = client.get("/api/v1/knowledge/pages")
    assert listed.status_code == 200
    paths = [item["path"] for item in listed.json()["items"]]
    assert "runbooks/stale-prices.md" in paths
    alias = client.get("/api/v1/knowledge/wiki")
    assert alias.status_code == 200
    detail = client.get("/api/v1/knowledge/pages/services/orders-sync.md")
    assert detail.status_code == 200
    assert detail.json()["read_only"] is True
    assert "orders-sync" in detail.json()["content"]


def test_memory_decide_download_and_related_investigation(tmp_path):
    world = World(tmp_path)
    inv, prop = world.propose_memory()
    client = world.client_as(world.member)

    listed = client.get("/api/v1/knowledge/memories")
    assert listed.status_code == 200
    row = listed.json()["items"][0]
    assert row["id"] == prop["id"]
    assert row["status"] == "pending"
    assert row["related_investigation"] is None

    download = client.get(f"/api/v1/knowledge/memories/{prop['id']}/download")
    assert download.status_code == 200
    assert download.content.decode("utf-8") == FACT
    assert "price-cache-schedule.md" in download.headers["content-disposition"]
    filename, body = download_memory(world.kb, DEFAULT_ORG_ID, prop["id"])
    assert filename == "price-cache-schedule.md"
    assert body == FACT

    approved = client.post(
        f"/api/v1/knowledge/memories/{prop['id']}/approve",
        headers={"X-CSRF-Token": client.cookies.get("cinipal_csrf", "")},
    )
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "approved"
    assert body["related_investigation"]["href"] == f"/investigations/{inv['id']}"
    stored = knowledge_proposals.get_proposal(world.kb, DEFAULT_ORG_ID, prop["id"])
    assert stored["state"] == "published"
    assert stored["decided_by"] == world.member.id

    _, other = world.propose_memory("Second fact", slug="second-fact")
    rejected = decide_memory(
        world.kb, DEFAULT_ORG_ID, other["id"], "reject",
        actor_id=world.member.id, actor_role="member",
    )
    assert rejected["status"] == "rejected"
    assert knowledge_proposals.get_proposal(world.kb, DEFAULT_ORG_ID, other["id"])["state"] == "rejected"
    memories = list_memories(world.kb, DEFAULT_ORG_ID)
    assert {item["status"] for item in memories} == {"approved", "rejected"}


def test_user_without_member_role_gets_403_on_decide(tmp_path):
    world = World(tmp_path)
    _, prop = world.propose_memory()
    outsider = world.store.get_user_by_email(DEFAULT_ORG_ID, "member@example.test")
    world.store.users[outsider.id] = replace(outsider, role="none")
    client = world.client_as(world.store.users[outsider.id])
    csrf = client.cookies.get("cinipal_csrf", "")
    denied = client.post(
        f"/api/v1/knowledge/memories/{prop['id']}/approve",
        headers={"X-CSRF-Token": csrf},
    )
    assert denied.status_code == 403
    stored = knowledge_proposals.get_proposal(world.kb, DEFAULT_ORG_ID, prop["id"])
    assert stored["state"] == "proposed"


def test_feedback_view_filters_by_direction(tmp_path):
    world = World(tmp_path)
    inv = investigations.create_investigation(world.kb, DEFAULT_ORG_ID, slack_channel_id="C-FB")
    store_feedback.record_feedback(
        world.kb, DEFAULT_ORG_ID, investigation_id=inv["id"], direction="up",
        user_id="U1", source="web",
    )
    store_feedback.record_feedback(
        world.kb, DEFAULT_ORG_ID, investigation_id=inv["id"], direction="down",
        user_id="U2", description="wrong cause", source="web",
    )
    rows = list_feedback(world.kb, DEFAULT_ORG_ID, direction="down")
    assert [row["direction"] for row in rows] == ["down"]
    assert rows[0]["description"] == "wrong cause"
    assert rows[0]["investigation_href"] == f"/investigations/{inv['id']}"

    admin = world.client_as(world.admin)
    listed = admin.get("/api/v1/analytics/feedback")
    assert listed.status_code == 200
    assert {item["direction"] for item in listed.json()["items"]} == {"up", "down"}
    filtered = admin.get("/api/v1/analytics/feedback?direction=up")
    assert [item["direction"] for item in filtered.json()["items"]] == ["up"]
    bad = admin.get("/api/v1/analytics/feedback?direction=sideways")
    assert bad.status_code == 400

    member = world.client_as(world.member)
    assert member.get("/api/v1/analytics/feedback").status_code == 403


def test_uploads_and_skills_list_store_rows(tmp_path):
    world = World(tmp_path)
    client = world.client_as(world.member)
    uploads = client.get("/api/v1/knowledge/uploads")
    skills = client.get("/api/v1/knowledge/skills")
    assert uploads.status_code == 200
    assert skills.status_code == 200
    assert "items" in uploads.json()
    assert any(skill["slug"] == "postmortem" for skill in skills.json()["skills"])
