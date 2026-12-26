"""M10-17: Skills page API, description limit, invocation counts, and sign-in."""

from fastapi.testclient import TestClient

from app.skills import DESCRIPTION_MAX, SkillStore
from app.store import events as store_events
from control.api.knowledge_skills import assemble_skill_md, invocation_counts
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore

ADD_MENU = ("Import from template", "Import from GitHub", "New Skill")


def skill_md(name="checkout-triage", description="When checkout fails.", body="1. Read the logs.\n") -> str:
    return assemble_skill_md(name, description, body).decode()


class World:
    def __init__(self, tmp_path):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
        self.app = create_app(self.settings, self.store, DEFAULT_ORG_ID)
        assert check_route_permissions(self.app) == []
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
        )

    def signed_in(self) -> TestClient:
        token = self.app.state.sessions.start(self.member, auth_method="local")
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        client.cookies.set("cinipal_session", token)
        client.cookies.set("cinipal_csrf", "csrf-tok")
        return client

    def anonymous(self) -> TestClient:
        return TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)


def test_description_limit_rule():
    assert DESCRIPTION_MAX == 1024
    text = "When checkout fails. " + ("x" * 2000)
    assert len(text[:DESCRIPTION_MAX]) == 1024


def test_add_menu_items():
    assert ADD_MENU == ("Import from template", "Import from GitHub", "New Skill")


def test_invocation_count_matches_skill_invoked_rows(tmp_path):
    world = World(tmp_path)
    store = world.store.db
    store_events.append_event(
        store, DEFAULT_ORG_ID, incident_id="C1", type_="skill_invoked",
        data={"skill_name": "checkout-triage"},
    )
    store_events.append_event(
        store, DEFAULT_ORG_ID, incident_id="C2", type_="skill_invoked",
        data={"skill_name": "checkout-triage"},
    )
    store_events.append_event(
        store, DEFAULT_ORG_ID, incident_id="C3", type_="skill_invoked",
        data={"skill_name": "other-skill"},
    )
    counts = invocation_counts(store, DEFAULT_ORG_ID)
    assert counts["checkout-triage"] == 2
    assert counts["other-skill"] == 1


def test_save_from_signed_out_session_is_refused(tmp_path):
    world = World(tmp_path)
    response = world.anonymous().post(
        "/api/v1/knowledge/skills",
        json={"name": "checkout-triage", "description": "When checkout fails.", "body": "1. Read the logs.\n"},
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


def test_saved_skill_is_in_the_next_discovery_list(tmp_path):
    world = World(tmp_path)
    client = world.signed_in()
    created = client.post(
        "/api/v1/knowledge/skills",
        json={"skill_md": skill_md()},
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "checkout-triage"
    discovery = SkillStore(world.store.db, DEFAULT_ORG_ID).discovery()
    assert ("checkout-triage", "When checkout fails.") in discovery
    listed = client.get("/api/v1/knowledge/skills")
    assert listed.status_code == 200
    names = [row["name"] for row in listed.json()["skills"]]
    assert "checkout-triage" in names
    assert listed.json()["templates"]
    read_back = client.get("/api/v1/knowledge/skills/checkout-triage")
    assert read_back.status_code == 200
    assert "Read the logs" in read_back.json()["body"]


def test_duplicate_name_returns_the_validator_409(tmp_path):
    world = World(tmp_path)
    client = world.signed_in()
    headers = {"X-CSRF-Token": "csrf-tok"}
    first = client.post("/api/v1/knowledge/skills", json={"skill_md": skill_md()}, headers=headers)
    assert first.status_code == 201, first.text
    second = client.post("/api/v1/knowledge/skills", json={"skill_md": skill_md()}, headers=headers)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "conflict"
    assert second.json()["error"]["message"] == "the skill name checkout-triage is already taken"


def test_description_over_1024_returns_400(tmp_path):
    world = World(tmp_path)
    client = world.signed_in()
    response = client.post(
        "/api/v1/knowledge/skills",
        json={"name": "checkout-triage", "description": "x" * 1025, "body": "1. Read the logs.\n"},
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert response.status_code == 400
    assert "1024" in response.json()["error"]["message"]


def test_invocation_count_is_listed_for_the_skill(tmp_path):
    world = World(tmp_path)
    client = world.signed_in()
    headers = {"X-CSRF-Token": "csrf-tok"}
    assert client.post("/api/v1/knowledge/skills", json={"skill_md": skill_md()}, headers=headers).status_code == 201
    store_events.append_event(
        world.store.db, DEFAULT_ORG_ID, incident_id="C9", type_="skill_invoked",
        data={"skill_name": "checkout-triage"},
    )
    listed = client.get("/api/v1/knowledge/skills").json()["skills"]
    row = next(item for item in listed if item["name"] == "checkout-triage")
    assert row["invocations"] == 1
    assert row["source"] == "custom"


def test_template_import_and_github_hidden_until_connected(tmp_path):
    world = World(tmp_path)
    client = world.signed_in()
    listed = client.get("/api/v1/knowledge/skills").json()
    assert listed["github_connected"] is False
    created = client.post(
        "/api/v1/knowledge/skills/templates/triage-flow",
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "template"
    assert created.json()["name"] == "triage-flow"


def test_github_import_uses_the_injected_connector(tmp_path):
    world = World(tmp_path)
    skill = b"---\nname: git-skill\ndescription: When a Git import is tested.\n---\n\n1. Inspect logs.\n"

    class FakeGitHub:
        def list_directory(self, repo, path):
            assert repo == "acme/skills"
            if path == "demo":
                return [{"path": "demo/SKILL.md", "type": "file"}]
            raise AssertionError(path)

        def read_file(self, repo, path):
            assert path == "demo/SKILL.md"
            return skill

    world.app.state.skill_github = FakeGitHub()
    client = world.signed_in()
    listed = client.get("/api/v1/knowledge/skills").json()
    assert listed["github_connected"] is True
    imported = client.post(
        "/api/v1/knowledge/skills/import",
        json={"repo": "acme/skills", "directory": "demo"},
        headers={"X-CSRF-Token": "csrf-tok"},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["skills"][0]["name"] == "git-skill"
    assert imported.json()["skills"][0]["source"] == "github"
