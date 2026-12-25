"""Contract and HTTP self-tests for M09-15 vendor API mocks (no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from mocks.app import DEFAULT_TOKENS, VENDOR_PORTS, create_all_vendors_app, create_vendor_app
from mocks.spec_validator import (
    GRAPHQL_VENDORS,
    OPENAPI_VENDORS,
    VENDORS,
    load_graphql_schema,
    load_openapi_spec,
    source_doc_path,
    spec_path,
    validate_graphql_response,
    validate_response_body,
)

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Pinned spec metadata & documentation checks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("vendor", VENDORS)
def test_pinned_spec_and_source_doc_exist(vendor: str):
    sp = spec_path(vendor)
    doc = source_doc_path(vendor)
    assert sp.is_file(), f"missing spec file for {vendor}"
    assert doc.is_file(), f"missing SOURCE.md for {vendor}"
    text = doc.read_text(encoding="utf-8")
    assert "Source URL:" in text
    assert "Pinned Date:" in text
    assert "2026-12-25" in text


@pytest.mark.parametrize("vendor", OPENAPI_VENDORS)
def test_openapi_specs_have_pin_metadata_and_security(vendor: str):
    spec = load_openapi_spec(vendor)
    assert spec["openapi"].startswith("3.0")
    assert spec["info"]["x-source-url"].startswith("https://")
    assert spec["info"]["x-pinned-date"] == "2026-12-25"
    assert spec["components"]["securitySchemes"]
    assert spec["paths"]


def test_readme_documents_silent_spec_behaviours():
    readme = (ROOT / "mocks" / "README.md").read_text(encoding="utf-8")
    assert "Guessed behaviour where the vendor spec is silent" in readme
    for vendor in ("GitHub", "PagerDuty", "Datadog", "Sentry", "Opsgenie", "incident.io", "Linear"):
        assert vendor in readme


# ---------------------------------------------------------------------------
# 2. GitHub REST API mock
# ---------------------------------------------------------------------------


def test_github_auth_contract_pagination_rate_limit_and_writes():
    client = TestClient(create_vendor_app("github"))
    headers = {"Authorization": f"Bearer {DEFAULT_TOKENS['github']}"}

    # Auth failure
    r_unauth = client.get("/repos/cinipal/orders-sync")
    assert r_unauth.status_code == 401
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}", 401, r_unauth.json()) == []

    # Rate limit 429 + Retry-After
    r_429 = client.get("/repos/cinipal/orders-sync", headers={**headers, "X-Mock-Rate-Limit": "1"})
    assert r_429.status_code == 429
    assert int(r_429.headers["Retry-After"]) > 0
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}", 429, r_429.json()) == []

    # Demo-world repo + contents
    r_repo = client.get("/repos/cinipal/orders-sync", headers=headers)
    assert r_repo.status_code == 200
    assert r_repo.json()["name"] == "orders-sync"
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}", 200, r_repo.json()) == []

    r_content = client.get("/repos/cinipal/orders-sync/contents/runbooks/db-pool.md", headers=headers)
    assert r_content.status_code == 200
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}/contents/{path}", 200, r_content.json()) == []

    # Pagination on commits
    r_p1 = client.get("/repos/cinipal/orders-sync/commits?page=1&per_page=2", headers=headers)
    assert r_p1.status_code == 200
    assert len(r_p1.json()) == 2
    assert 'rel="next"' in r_p1.headers["Link"]
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}/commits", 200, r_p1.json()) == []

    r_p2 = client.get("/repos/cinipal/orders-sync/commits?page=2&per_page=2", headers=headers)
    assert r_p2.status_code == 200
    assert len(r_p2.json()) == 1

    # Request validation failure (422)
    r_bad = client.post("/repos/cinipal/orders-sync/pulls", headers=headers, json={"title": "missing head/base"})
    assert r_bad.status_code == 422
    assert validate_response_body("github", "post", "/repos/{owner}/{repo}/pulls", 422, r_bad.json()) == []

    # Stateful write-then-read: create PR + comment
    r_pr = client.post(
        "/repos/cinipal/orders-sync/pulls",
        headers=headers,
        json={"title": "Fix queue backlog", "head": "fix/queue", "base": "main", "body": "Mitigates OrderQueueBacklog"},
    )
    assert r_pr.status_code == 201
    assert validate_response_body("github", "post", "/repos/{owner}/{repo}/pulls", 201, r_pr.json()) == []
    pr_num = r_pr.json()["number"]

    r_list = client.get("/repos/cinipal/orders-sync/pulls", headers=headers)
    assert any(p["number"] == pr_num and p["title"] == "Fix queue backlog" for p in r_list.json())
    assert validate_response_body("github", "get", "/repos/{owner}/{repo}/pulls", 200, r_list.json()) == []

    r_cmt = client.post(
        f"/repos/cinipal/orders-sync/issues/{pr_num}/comments",
        headers=headers,
        json={"body": "Root cause confirmed on orders-sync"},
    )
    assert r_cmt.status_code == 201
    assert (
        validate_response_body(
            "github", "post", "/repos/{owner}/{repo}/issues/{issue_number}/comments", 201, r_cmt.json()
        )
        == []
    )
    r_cmts = client.get(f"/repos/cinipal/orders-sync/issues/{pr_num}/comments", headers=headers)
    assert len(r_cmts.json()) == 1
    assert (
        validate_response_body(
            "github", "get", "/repos/{owner}/{repo}/issues/{issue_number}/comments", 200, r_cmts.json()
        )
        == []
    )


# ---------------------------------------------------------------------------
# 3. PagerDuty REST API v2 mock
# ---------------------------------------------------------------------------


def test_pagerduty_auth_pagination_rate_limit_and_resolve_write():
    client = TestClient(create_vendor_app("pagerduty"))
    headers = {"Authorization": f"Token token={DEFAULT_TOKENS['pagerduty']}"}

    r_unauth = client.get("/incidents")
    assert r_unauth.status_code == 401
    assert validate_response_body("pagerduty", "get", "/incidents", 401, r_unauth.json()) == []

    r_429 = client.get("/incidents", headers={**headers, "X-Mock-Rate-Limit": "1"})
    assert r_429.status_code == 429
    assert int(r_429.headers["Retry-After"]) > 0
    assert validate_response_body("pagerduty", "get", "/incidents", 429, r_429.json()) == []

    # Pagination
    r_p1 = client.get("/incidents?offset=0&limit=2", headers=headers)
    assert r_p1.status_code == 200
    assert r_p1.json()["more"] is True
    assert len(r_p1.json()["incidents"]) == 2
    assert validate_response_body("pagerduty", "get", "/incidents", 200, r_p1.json()) == []

    # Invalid body -> 400
    r_bad = client.put("/incidents/PDINC001", headers=headers, json={"incident": {"type": "incident", "status": "bogus"}})
    assert r_bad.status_code == 400
    assert validate_response_body("pagerduty", "put", "/incidents/{id}", 400, r_bad.json()) == []

    # Stateful write-then-read: resolve PDINC001
    r_res = client.put(
        "/incidents/PDINC001",
        headers=headers,
        json={"incident": {"type": "incident_reference", "status": "resolved"}},
    )
    assert r_res.status_code == 200
    assert r_res.json()["incident"]["status"] == "resolved"
    assert validate_response_body("pagerduty", "put", "/incidents/{id}", 200, r_res.json()) == []

    r_get = client.get("/incidents/PDINC001", headers=headers)
    assert r_get.status_code == 200
    assert r_get.json()["incident"]["status"] == "resolved"
    assert validate_response_body("pagerduty", "get", "/incidents/{id}", 200, r_get.json()) == []

    # Services list
    r_svcs = client.get("/services", headers=headers)
    assert r_svcs.status_code == 200
    assert validate_response_body("pagerduty", "get", "/services", 200, r_svcs.json()) == []


# ---------------------------------------------------------------------------
# 4. Datadog API v1/v2 mock
# ---------------------------------------------------------------------------


def test_datadog_auth_logs_pagination_rate_limit_and_writes():
    client = TestClient(create_vendor_app("datadog"))
    headers = {
        "DD-API-KEY": DEFAULT_TOKENS["datadog_api"],
        "DD-APPLICATION-KEY": DEFAULT_TOKENS["datadog_app"],
    }

    r_unauth = client.get("/api/v1/monitor")
    assert r_unauth.status_code == 403
    assert validate_response_body("datadog", "get", "/api/v1/monitor", 403, r_unauth.json()) == []

    r_429 = client.get("/api/v1/monitor", headers={**headers, "X-Mock-Rate-Limit": "1"})
    assert r_429.status_code == 429
    assert int(r_429.headers["Retry-After"]) > 0
    assert validate_response_body("datadog", "get", "/api/v1/monitor", 429, r_429.json()) == []

    r_mons = client.get("/api/v1/monitor", headers=headers)
    assert r_mons.status_code == 200
    assert validate_response_body("datadog", "get", "/api/v1/monitor", 200, r_mons.json()) == []

    # Mute monitor -> read back muted=True
    r_mute = client.post("/api/v1/monitor/7001/mute", headers=headers)
    assert r_mute.status_code == 200
    assert r_mute.json()["muted"] is True
    assert validate_response_body("datadog", "post", "/api/v1/monitor/{monitor_id}/mute", 200, r_mute.json()) == []
    assert client.get("/api/v1/monitor/7001", headers=headers).json()["muted"] is True

    # Create event -> read back
    r_evt = client.post("/api/v1/events", headers=headers, json={"title": "Fix applied", "text": "Restarted pool"})
    assert r_evt.status_code == 202
    assert validate_response_body("datadog", "post", "/api/v1/events", 202, r_evt.json()) == []
    r_evts = client.get("/api/v1/events", headers=headers)
    assert any(e["title"] == "Fix applied" for e in r_evts.json()["events"])
    assert validate_response_body("datadog", "get", "/api/v1/events", 200, r_evts.json()) == []

    # Logs search pagination
    r_logs = client.post(
        "/api/v2/logs/events/search",
        headers=headers,
        json={"filter": {"query": "orders-sync"}, "page": {"limit": 1}},
    )
    assert r_logs.status_code == 200
    assert len(r_logs.json()["data"]) == 1
    assert r_logs.json()["meta"]["page"]["after"] == "1"
    assert validate_response_body("datadog", "post", "/api/v2/logs/events/search", 200, r_logs.json()) == []


# ---------------------------------------------------------------------------
# 5. Sentry REST API mock
# ---------------------------------------------------------------------------


def test_sentry_auth_cursor_pagination_and_resolve_write():
    client = TestClient(create_vendor_app("sentry"))
    headers = {"Authorization": f"Bearer {DEFAULT_TOKENS['sentry']}"}

    r_unauth = client.get("/api/0/projects/cinipal/orders-sync/issues/")
    assert r_unauth.status_code == 401
    assert (
        validate_response_body(
            "sentry", "get", "/api/0/projects/{organization_slug}/{project_slug}/issues/", 401, r_unauth.json()
        )
        == []
    )

    r_p1 = client.get("/api/0/projects/cinipal/orders-sync/issues/?limit=2", headers=headers)
    assert r_p1.status_code == 200
    assert len(r_p1.json()) == 2
    assert 'results="true"' in r_p1.headers["Link"]
    assert (
        validate_response_body(
            "sentry", "get", "/api/0/projects/{organization_slug}/{project_slug}/issues/", 200, r_p1.json()
        )
        == []
    )

    r_upd = client.put("/api/0/issues/4001/", headers=headers, json={"status": "resolved"})
    assert r_upd.status_code == 200
    assert validate_response_body("sentry", "put", "/api/0/issues/{issue_id}/", 200, r_upd.json()) == []
    assert client.get("/api/0/issues/4001/", headers=headers).json()["status"] == "resolved"

    r_evts = client.get("/api/0/issues/4001/events/", headers=headers)
    assert r_evts.status_code == 200
    assert validate_response_body("sentry", "get", "/api/0/issues/{issue_id}/events/", 200, r_evts.json()) == []


# ---------------------------------------------------------------------------
# 6. Opsgenie Alert API v2 mock
# ---------------------------------------------------------------------------


def test_opsgenie_auth_pagination_and_ack_close_writes():
    client = TestClient(create_vendor_app("opsgenie"))
    headers = {"Authorization": f"GenieKey {DEFAULT_TOKENS['opsgenie']}"}

    r_unauth = client.get("/v2/alerts")
    assert r_unauth.status_code == 401
    assert validate_response_body("opsgenie", "get", "/v2/alerts", 401, r_unauth.json()) == []

    r_list = client.get("/v2/alerts?offset=0&limit=2", headers=headers)
    assert r_list.status_code == 200
    assert r_list.json()["paging"]["next"] is not None
    assert validate_response_body("opsgenie", "get", "/v2/alerts", 200, r_list.json()) == []

    r_ack = client.post("/v2/alerts/og-alert-001/acknowledge", headers=headers, json={"note": "investigating"})
    assert r_ack.status_code == 202
    assert validate_response_body("opsgenie", "post", "/v2/alerts/{identifier}/acknowledge", 202, r_ack.json()) == []
    assert client.get("/v2/alerts/og-alert-001", headers=headers).json()["data"]["acknowledged"] is True

    r_close = client.post("/v2/alerts/orders-sync-stale-prices/close", headers=headers, json={"note": "recovered"})
    assert r_close.status_code == 202
    assert validate_response_body("opsgenie", "post", "/v2/alerts/{identifier}/close", 202, r_close.json()) == []
    assert client.get("/v2/alerts/og-alert-001", headers=headers).json()["data"]["status"] == "closed"


# ---------------------------------------------------------------------------
# 7. incident.io REST API v2 mock
# ---------------------------------------------------------------------------


def test_incidentio_auth_pagination_and_create_edit_writes():
    client = TestClient(create_vendor_app("incidentio"))
    headers = {"Authorization": f"Bearer {DEFAULT_TOKENS['incidentio']}"}

    r_unauth = client.get("/v2/incidents")
    assert r_unauth.status_code == 401
    assert validate_response_body("incidentio", "get", "/v2/incidents", 401, r_unauth.json()) == []

    r_p1 = client.get("/v2/incidents?page_size=1", headers=headers)
    assert r_p1.status_code == 200
    assert r_p1.json()["pagination_meta"]["after"] == "01JINC0001"
    assert validate_response_body("incidentio", "get", "/v2/incidents", 200, r_p1.json()) == []

    r_create = client.post(
        "/v2/incidents",
        headers=headers,
        json={"idempotency_key": "idem-1", "name": "OrderQueueBacklog spike", "severity": "major"},
    )
    assert r_create.status_code == 200
    assert validate_response_body("incidentio", "post", "/v2/incidents", 200, r_create.json()) == []
    inc_id = r_create.json()["incident"]["id"]

    r_edit = client.post(
        f"/v2/incidents/{inc_id}/actions/edit",
        headers=headers,
        json={"incident": {"status": "closed"}},
    )
    assert r_edit.status_code == 200
    assert validate_response_body("incidentio", "post", "/v2/incidents/{id}/actions/edit", 200, r_edit.json()) == []
    assert client.get(f"/v2/incidents/{inc_id}", headers=headers).json()["incident"]["status"] == "closed"


# ---------------------------------------------------------------------------
# 8. Linear GraphQL API mock
# ---------------------------------------------------------------------------


def test_linear_graphql_auth_schema_pagination_and_mutations():
    assert "type Query" in load_graphql_schema("linear")
    assert "linear" in GRAPHQL_VENDORS
    client = TestClient(create_vendor_app("linear"))
    headers = {"Authorization": DEFAULT_TOKENS["linear"]}

    r_unauth = client.post("/graphql", json={"query": "{ issues { nodes { id } } }"})
    assert r_unauth.status_code == 401
    assert r_unauth.json()["errors"][0]["extensions"]["code"] == "AUTHENTICATION_ERROR"

    r_429 = client.post(
        "/graphql",
        headers={**headers, "X-Mock-Rate-Limit": "1"},
        json={"query": "{ issues { nodes { id } } }"},
    )
    assert r_429.status_code == 429
    assert int(r_429.headers["Retry-After"]) > 0

    r_p1 = client.post(
        "/graphql",
        headers=headers,
        json={"query": "query ($first: Int) { issues(first: $first) { nodes { id title } pageInfo { hasNextPage endCursor } } }", "variables": {"first": 1}},
    )
    assert r_p1.status_code == 200
    assert validate_graphql_response("Query", "issues", r_p1.json()["data"]) == []
    assert r_p1.json()["data"]["issues"]["pageInfo"]["hasNextPage"] is True

    # Mutation: issueCreate -> commentCreate -> read back
    r_create = client.post(
        "/graphql",
        headers=headers,
        json={
            "query": "mutation ($input: IssueCreateInput!) { issueCreate(input: $input) { success issue { id identifier title } } }",
            "variables": {"input": {"teamId": "team-sre", "title": "Follow-up on orders-sync pool"}},
        },
    )
    assert r_create.status_code == 200
    assert validate_graphql_response("Mutation", "issueCreate", r_create.json()["data"]) == []
    new_id = r_create.json()["data"]["issueCreate"]["issue"]["id"]

    r_cmt = client.post(
        "/graphql",
        headers=headers,
        json={
            "query": "mutation ($input: CommentCreateInput!) { commentCreate(input: $input) { success comment { id body } } }",
            "variables": {"input": {"issueId": new_id, "body": "Confirmed fix in demo"}},
        },
    )
    assert r_cmt.status_code == 200
    assert validate_graphql_response("Mutation", "commentCreate", r_cmt.json()["data"]) == []

    r_get = client.post(
        "/graphql",
        headers=headers,
        json={"query": "query ($id: String!) { issue(id: $id) { id title comments { id body } } }", "variables": {"id": new_id}},
    )
    assert r_get.status_code == 200
    assert validate_graphql_response("Query", "issue", r_get.json()["data"]) == []
    assert len(r_get.json()["data"]["issue"]["comments"]) == 1


# ---------------------------------------------------------------------------
# 9. Combined router & compose wiring
# ---------------------------------------------------------------------------


def test_combined_app_mounts_all_vendors_and_reset_works():
    client = TestClient(create_all_vendors_app())
    r = client.get("/__mock/health")
    assert r.status_code == 200
    assert set(r.json()["vendors"]) == set(VENDORS)


def test_mocks_compose_uses_mocks_profile_loopback_ports_and_local_standins():
    compose = yaml.safe_load((ROOT / "mocks" / "compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    for vendor in VENDOR_PORTS:
        assert f"mock-{vendor}" in services
    for standin in ("mock-tempo", "mock-mimir", "mock-opensearch", "mock-elasticsearch", "mock-localstack"):
        assert standin in services
    for name, svc in services.items():
        assert "mocks" in svc.get("profiles", []), f"{name} missing mocks profile"
        for port in svc.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} port {port} must bind to 127.0.0.1"
