import base64

import httpx
import pytest
from app.skill_git_import import import_directory, import_github_directory
from app.skills import SkillInvalid, SkillStore
from app.store import MemoryStore, knowledge
from control.connectors.github_readonly import GitHubReadOnlyConnector

SKILL = b"---\nname: example\ndescription: When an alert fires.\n---\n\n1. Inspect logs.\n"


def test_import_with_github_connector():
    contents = {
        "demo": [
            {"path": "demo/ops", "type": "dir"},
            {"path": "demo/notes.md", "type": "file"},
            {"path": "demo/map.png", "type": "file"},
        ],
        "demo/ops": [{"path": "demo/ops/SKILL.md", "type": "file"}],
        "demo/ops/SKILL.md": SKILL,
        "demo/notes.md": b"# Notes\n",
    }

    def get(request):
        assert request.method == "GET"
        path = request.url.path
        value = contents[path.removeprefix("/repos/acme/repo/contents/")]
        if isinstance(value, bytes):
            value = {"encoding": "base64", "content": base64.b64encode(value).decode()}
        return httpx.Response(200, json=value)

    github = GitHubReadOnlyConnector(
        {"auth_mode": "pat", "secret_ref": "token", "environment": "test",
         "scope": {"mode": "repositories", "repositories": ["acme/repo"]}},
        secret_provider=lambda _: "synthetic", transport=httpx.MockTransport(get),
    )
    skills = SkillStore(MemoryStore())
    result = import_github_directory(skills, github, "acme/repo", "demo")
    assert [row["name"] for row in result["skills"]] == ["example"]
    assert skills.body("example") == "1. Inspect logs.\n"
    assert [(row["path"], row["kind"]) for row in result["runbooks"]] == [("runbooks/notes.md", "runbook")]
    assert knowledge.get_published_document_body(skills.store, skills.org_id, "runbooks/notes.md") == "# Notes\n"
    assert result["skipped"] == ["demo/map.png"]


def test_empty_directory():
    assert import_directory(SkillStore(MemoryStore()), "", list_directory=lambda _: [],
                            read_file=lambda _: pytest.fail("unexpected file read")) == {
        "skills": [], "runbooks": [], "skipped": [],
    }


@pytest.mark.parametrize("path", ["demo/../x.md", "/demo/x.md", "outside/x.md", "demo/back\\slash.md"])
def test_reject_unsafe_entries_before_reading(path):
    with pytest.raises(SkillInvalid):
        import_directory(
            SkillStore(MemoryStore()), "demo", list_directory=lambda _: [{"path": path, "type": "file"}],
            read_file=lambda _: pytest.fail("unexpected file read"),
        )


def test_reject_unsafe_requested_directory():
    with pytest.raises(SkillInvalid):
        import_directory(
            SkillStore(MemoryStore()), "../demo", list_directory=lambda _: pytest.fail("unexpected listing"),
            read_file=lambda _: pytest.fail("unexpected file read"),
        )
