"""M04-09: knowledge route gate, summary-versus-raw split, retention decisions and statement text."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store import knowledge as store_knowledge
from app.store import retention as store_retention
from control.api.retention import retention_statement
from control.app import create_app
from control.settings import Settings
from control.authz import check_route_permissions, require
from control.jobs.retention import raw_evidence_due, session_state_expired
from control.security import SESSION_COOKIE
from control.store import MemoryAuthStore

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2030, 1, 10, 12, 0, tzinfo=timezone.utc)
KNOWLEDGE_PREFIXES = ("/api/v1/knowledge", "/knowledge")


@pytest.fixture
def web(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, store, DEFAULT_ORG_ID)
    return app, store


def client_as(app, store, role):
    client = TestClient(app)
    if role:
        user = store.create_local_user(DEFAULT_ORG_ID, f"{role}@example.com", "unused", role=role)
        client.cookies.set(SESSION_COOKIE, app.state.sessions.start(user, auth_method="local"))
    return client


def knowledge_routes(app):
    from fastapi.routing import iter_route_contexts

    return [r for r in iter_route_contexts(app.routes) if (r.path or "").startswith(KNOWLEDGE_PREFIXES)]


def add_route(app, path, methods, *dependencies):
    """Add a route ahead of the web app's catch-all."""
    app.router.add_api_route(path, lambda: {}, methods=methods, dependencies=[Depends(d) for d in dependencies])
    app.router.routes.insert(0, app.router.routes.pop())


def test_every_route_of_the_app_declares_its_permission(web):
    app, _ = web
    assert check_route_permissions(app) == []


@pytest.mark.parametrize("path", ["/api/v1/knowledge/files", "/knowledge/bank"])
def test_route_table_fails_on_an_ungated_knowledge_route(web, path):
    app, _ = web
    add_route(app, path, ["GET"])
    assert any(path in error for error in check_route_permissions(app))


def test_route_table_fails_on_a_knowledge_write_without_knowledge_write(web):
    app, _ = web
    add_route(app, "/api/v1/knowledge/files", ["POST"], require("knowledge.read"))
    assert any("knowledge.write" in error for error in check_route_permissions(app))
    app.router.routes.pop(0)
    add_route(app, "/api/v1/knowledge/files", ["POST"], require("knowledge.write"), require("knowledge.read"))
    assert check_route_permissions(app) == []


def test_knowledge_routes_answer_401_and_403(web):
    """Covers every knowledge route the app has, and a gated one while M10 has added none."""
    app, store = web
    add_route(app, "/api/v1/knowledge/probe", ["GET"], require("knowledge.read"))
    outsider = client_as(app, store, None)
    no_role = client_as(app, store, "member")
    user = store.get_user_by_email(DEFAULT_ORG_ID, "member@example.com")
    for route in knowledge_routes(app):
        for method in route.methods:
            assert outsider.request(method, route.path).status_code == 401, route.path
    store.users[user.id] = replace(user, role="none")
    for route in knowledge_routes(app):
        for method in route.methods:
            assert no_role.request(method, route.path).status_code == 403, route.path


def test_knowledge_query_of_one_org_never_returns_another_orgs_files():
    store = MemoryStore()
    org_b = "00000000-0000-4000-8000-0000000000bb"
    for org, path in ((DEFAULT_ORG_ID, "runbooks/a.md"), (org_b, "runbooks/b.md")):
        store_knowledge.put_document_version(store, org, path=path, body="secret of " + path)
    assert [d["path"] for d in store_knowledge.list_documents(store, DEFAULT_ORG_ID)] == ["runbooks/a.md"]
    assert store_knowledge.get_document(store, DEFAULT_ORG_ID, "runbooks/b.md") is None


def test_raw_evidence_is_due_24_hours_after_close():
    assert not raw_evidence_due({"closed_at": None}, NOW)
    assert not raw_evidence_due({"closed_at": NOW - timedelta(hours=24) + timedelta(seconds=1)}, NOW)
    assert raw_evidence_due({"closed_at": NOW - timedelta(hours=24)}, NOW)


def test_session_state_expires_only_past_the_days_boundary():
    assert not session_state_expired(NOW - timedelta(days=7), NOW, 7)
    assert session_state_expired(NOW - timedelta(days=7, seconds=1), NOW, 7)


def test_split_keeps_citations_and_root_cause_in_the_summary():
    data = {"result": {
        "root_cause": {"summary": "bad config"},
        "evidence": [
            {"id": "ev-1", "kind": "log", "query": "{app=\"x\"}", "excerpt": "RAW LINE", "ts": "t"},
            {"id": "ev-2", "kind": "metric", "query": "up", "value": 3, "ts": "t"},
        ],
    }}
    summary, raw = store_retention.split_payload(data)
    assert raw == data
    assert summary == {"result": {
        "root_cause": {"summary": "bad config"},
        "evidence": [
            {"id": "ev-1", "kind": "log", "query": "{app=\"x\"}", "ts": "t"},
            {"id": "ev-2", "kind": "metric", "query": "up", "ts": "t"},
        ],
    }}
    assert store_retention.split_payload(summary) == (summary, None)


def test_statement_names_what_is_kept_for_how_long_and_what_is_learned():
    statement = retention_statement()
    for term in ("24 hours", "30 days", "7 days", "citation summaries", "root causes", "memories", "wiki",
                 "tuning data", "learned_knowledge_retention", "default is keep", "expire_after_days",
                 "session_state_retention_days"):
        assert term in statement, term


def test_contract_template_and_web_mock_carry_the_statement():
    statement = retention_statement()
    contract = (ROOT / "docs/product/contract-template.md").read_text(encoding="utf-8").replace("`", "")
    assert statement in contract
    mock = (ROOT / "control/web/src/mocks/handlers/settings.ts").read_text(encoding="utf-8")
    assert statement.replace("\n", "\\n") in mock


def test_settings_api_shows_the_statement_and_the_orgs_settings(web):
    app, store = web
    assert TestClient(app).get("/api/v1/settings/retention").status_code == 401
    body = client_as(app, store, "member").get("/api/v1/settings/retention").json()
    assert body == {
        "statement": retention_statement(),
        "session_state_retention_days": 7,
        "learned_knowledge_retention": "keep",
    }
