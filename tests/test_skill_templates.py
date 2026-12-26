import pytest
from app.skills import SkillInvalid, SkillStore
from app.skills_api import skills_router
from app.store import MemoryStore
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_each_template_publishes_without_edits():
    skills = SkillStore(MemoryStore())
    templates = {row["name"]: row["description"] for row in skills.list_templates()}
    assert templates.keys() >= {"deployment-monitoring", "triage-flow", "postmortem-generation"}
    for name, description in templates.items():
        assert description.startswith("When ")
        saved = skills.create_from_template(name)
        assert saved["status"] == "published"
        assert saved["warnings"] == []


@pytest.mark.parametrize("name", ["absent", "../triage-flow"])
def test_template_must_exist_and_have_a_safe_name(name):
    with pytest.raises(SkillInvalid):
        SkillStore(MemoryStore()).create_from_template(name)


def test_template_routes_require_the_skills_key(monkeypatch):
    monkeypatch.setenv("SKILLS_API_KEY", "synthetic-key")
    app = FastAPI()
    app.include_router(skills_router(SkillStore(MemoryStore())))
    client = TestClient(app)
    assert client.post("/skill-templates/triage-flow").status_code == 401
    auth = {"Authorization": "Bearer synthetic-key"}
    listed = client.get("/skill-templates", headers=auth)
    assert listed.status_code == 200
    assert "triage-flow" in {item["name"] for item in listed.json()["templates"]}
    created = client.post("/skill-templates/triage-flow", headers=auth)
    assert created.status_code == 201
    assert created.json()["warnings"] == []


@pytest.mark.parametrize(("body", "warnings"), [
    ("", []),
    ("## Procedure\n\n## Procedure 2\n", ["Keep one top-level procedure per skill."]),
    ("## Fragile operation\n\nRoll back the release.\n",
     ["Use prescriptive numbered steps for fragile operations."]),
    ("## Procedure\n\n1. Verify the rollback target.\n### Procedure details\n", []),
    ("## Procedure\n\n```md\n## Procedure\n## Rollback\n```\n", []),
])
def test_authoring_warnings_do_not_block_save(body, warnings):
    skills = SkillStore(MemoryStore())
    row = skills.create(f"---\nname: example\ndescription: When an alert fires.\n---\n\n{body}".encode())
    assert row["status"] == "published"
    assert row["warnings"] == warnings
