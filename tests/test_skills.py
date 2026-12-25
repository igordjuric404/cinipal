"""M10-06: SKILL.md format rules, the skill store and its internal routes."""

import os
import threading
import uuid

import pytest
from app import skills
from app.skills import FILE_MAX_BYTES, SkillConflict, SkillInvalid, SkillStore, SkillTooLarge
from app.skills_api import skills_router
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, knowledge, migrate
from fastapi import FastAPI
from fastapi.testclient import TestClient

KEY = "synthetic-skills-key"
AUTH = {"Authorization": f"Bearer {KEY}"}


def md(name="checkout-triage", description="When checkout fails.", extra="", body="1. Read the logs.\n") -> bytes:
    return f"---\nname: {name}\ndescription: {description}\n{extra}---\n\n{body}".encode()


@pytest.fixture(params=["memory", "postgres"])
def store(request):
    if request.param == "memory":
        return SkillStore(MemoryStore())
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    pg = PostgresStore(url)
    return SkillStore(pg, create_org(pg, f"m10-06-{uuid.uuid4()}")["org_id"])


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setenv("SKILLS_API_KEY", KEY)
    api = FastAPI()
    api.include_router(skills_router(store))
    return TestClient(api, headers=AUTH)


@pytest.mark.parametrize("name", ["a", "a-b-c", "a1", "ab1-2", "a" * 64])
def test_valid_names(name):
    assert skills.validate_name(name) == name


@pytest.mark.parametrize("name", ["", "-a", "a-", "a--b", "A", "a_b", "a" * 65, "a\n", "a/b", "é", None, 7])
def test_invalid_names(name):
    with pytest.raises(SkillInvalid):
        skills.validate_name(name)


def test_description_limit():
    assert len(skills.parse(md(description="d" * 1024)).description) == 1024
    for bad in ("d" * 1025, '""', '"  "', "[a, b]", '"a\\0b"', '"\\ud800"'):
        with pytest.raises(SkillInvalid):
            skills.parse(md(description=bad))


def test_front_matter_lists_quotes_and_optional_fields_are_kept():
    data = md(description='"Use when: checkout fails, or it\'s slow"',
              extra="license: MIT\ncompatibility: [linux, macos]\nmetadata:\n  owners:\n    - payments\n")
    parsed = skills.parse(data)
    assert parsed.description == "Use when: checkout fails, or it's slow"
    assert parsed.body == "1. Read the logs.\n"
    assert parsed.text == data.decode()


def test_front_matter_accepts_bom_crlf_and_rules_in_the_body():
    data = b"\xef\xbb\xbf" + md(body="one\n---\ntwo\n").replace(b"\n", b"\r\n")
    assert skills.parse(data).body == "one\r\n---\r\ntwo\r\n"


@pytest.mark.parametrize("data", [
    b"", b"# No front matter\n", b"---\nname: a\ndescription: b\n", b"---\n---\nbody", b"---\n- a\n---\n",
    b"---\nname: a\n---\n", b"---\ndescription: b\n---\n", b"---\nname: [a\ndescription: b\n---\n",
    b"---\nname: a\nname: b\ndescription: c\n---\n", b"---\nname: a\ndescription: b\nmetadata: 2026-99-99\n---\n",
    b"---\nname: a\ndescription: b\nmetadata: !!python/object/apply:os.getcwd []\n---\n",
    b"---\nname: a\ndescription: &d b\nmetadata: *d\n---\n", b"---\nname: a\ndescription: \xff\n---\n",
    b"---\nname: a\ndescription: b\n---\nnul \x00", b"---\nname: a\ndescription: b\nx: " + b"[" * 5000 + b"\n---\n",
    b"---\nname: a\ndescription: b\nx: " + b"y" * 70000 + b"\n---\n",
])
def test_invalid_front_matter(data):
    with pytest.raises(SkillInvalid):
        skills.parse(data)


def test_size_limit():
    head = md(body="")
    assert skills.parse(head + b"x" * (FILE_MAX_BYTES - len(head)))
    with pytest.raises(SkillTooLarge):
        skills.parse(head + b"x" * (FILE_MAX_BYTES + 1 - len(head)))


def test_save_is_published_at_once_and_versioned(store):
    data = md(extra="license: MIT\n")
    row = store.create(data)
    assert (row["status"], row["path"]) == ("published", "skills/checkout-triage/SKILL.md")
    assert store.body("checkout-triage") == "1. Read the logs.\n"
    store.create(md("a", "First."))
    assert store.discovery() == [("a", "First."), ("checkout-triage", "When checkout fails.")]
    assert store.body("missing") is None
    doc = knowledge.get_document(store.store, store.org_id, row["path"])
    assert (doc["kind"], doc["version"]) == ("skill", 1)
    assert knowledge.get_document_body(store.store, store.org_id, row["path"]) == data.decode()


def test_second_skill_with_the_same_name_changes_nothing(store):
    store.create(md())
    with pytest.raises(SkillConflict):
        store.create(md(description="Other.", body="other"))
    assert store.body("checkout-triage") == "1. Read the logs.\n"
    assert knowledge.get_document(store.store, store.org_id, "skills/checkout-triage/SKILL.md")["version"] == 1


def test_existing_document_at_the_path_is_not_overwritten(store):
    path = "skills/checkout-triage/SKILL.md"
    knowledge.put_document_version(store.store, store.org_id, path=path, body="seeded", kind="skill")
    with pytest.raises(SkillConflict):
        store.create(md())
    assert store.discovery() == []
    assert knowledge.get_document_body(store.store, store.org_id, path) == "seeded"


def test_concurrent_saves_of_one_name_have_one_winner(store):
    barrier, results = threading.Barrier(6), []

    def save(i):
        barrier.wait()
        try:
            store.create(md(body=f"body {i}"))
            results.append("saved")
        except SkillConflict:
            results.append("conflict")

    threads = [threading.Thread(target=save, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["conflict"] * 5 + ["saved"]


def test_supporting_files(store):
    with pytest.raises(SkillConflict):
        store.add_file("checkout-triage", "scripts/run.sh", b"echo")
    skill = store.create(md())
    saved = store.add_file("checkout-triage", "assets/logo.png", b"\x00\xff")
    assert (saved["path"], saved["created"]) == ("skills/checkout-triage/assets/logo.png", True)
    assert store.add_file("checkout-triage", "assets/logo.png", b"\x01")["created"] is False
    assert skills.repo.get_file(store.store, store.org_id, skill["id"], "assets/logo.png") == b"\x01"
    assert store.body("checkout-triage") == "1. Read the logs.\n"
    with pytest.raises(SkillTooLarge):
        store.add_file("checkout-triage", "big", b"x" * (FILE_MAX_BYTES + 1))


@pytest.mark.parametrize("path", ["", "/etc/x", "../x", "a/../b", "a//b", "a/", ".", "a\\b", "a\x00", "skill.md",
                                  "x" * 256, "/".join(["d" * 200] * 5)])
def test_bad_supporting_paths(store, path):
    store.create(md())
    with pytest.raises(SkillInvalid):
        store.add_file("checkout-triage", path, b"x")


def test_skills_are_separate_per_org():
    memory = MemoryStore()
    one, two = SkillStore(memory, DEFAULT_ORG_ID), SkillStore(memory, str(uuid.uuid4()))
    one.create(md())
    assert two.discovery() == [] and two.body("checkout-triage") is None
    two.create(md())


def test_routes(client):
    def code(res):
        return res.status_code, res.json()["error"]["code"]

    assert code(client.put("/skills/checkout-triage/references/a.md", content=b"x")) == (409, "conflict")
    res = client.post("/skills", content=md(), headers={"Content-Disposition": 'attachment; filename="notes.md"'})
    assert (res.status_code, res.json()["path"]) == (201, "skills/checkout-triage/SKILL.md")
    assert code(client.post("/skills", content=md())) == (409, "conflict")
    assert code(client.put("/skills/other/SKILL.md", content=md())) == (400, "invalid_argument")
    assert code(client.post("/skills", content=b"no front matter")) == (400, "invalid_argument")
    assert code(client.post("/skills", content=b"x" * (FILE_MAX_BYTES + 1))) == (413, "payload_too_large")
    assert client.put("/skills/checkout-triage/references/a.md", content=b"x").status_code == 200
    assert client.put("/skills/b/SKILL.md", content=md("b", "B.")).status_code == 201
    assert client.get("/skills").json()["skills"][0] == {"name": "b", "description": "B."}
    assert client.get("/skills/checkout-triage").json()["body"] == "1. Read the logs.\n"
    assert code(client.get("/skills/missing")) == (404, "not_found")


def test_routes_need_the_key(client, monkeypatch):
    for auth in ("", "Bearer wrong", KEY):
        assert client.post("/skills", content=md(), headers={"Authorization": auth}).status_code == 401
    monkeypatch.delenv("SKILLS_API_KEY")
    assert client.get("/skills").status_code == 404
