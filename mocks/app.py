"""Spec-driven vendor API mock servers (M09-15).

Each vendor app enforces documented authentication headers, validates request
bodies against the pinned OpenAPI/GraphQL spec under `mocks/specs/<vendor>/`,
returns documented error shapes, supports pagination and `429` + `Retry-After`,
and persists stateful writes in memory so subsequent reads observe them.
"""

from __future__ import annotations

import os
import re
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .demo_world import (
    DEMO_TS,
    DEMO_TS_EPOCH,
    seed_datadog,
    seed_github,
    seed_incidentio,
    seed_linear,
    seed_opsgenie,
    seed_pagerduty,
    seed_sentry,
)
from .spec_validator import validate_request_body

VENDOR_PORTS: dict[str, int] = {
    "github": 18081,
    "pagerduty": 18082,
    "datadog": 18083,
    "sentry": 18084,
    "opsgenie": 18085,
    "incidentio": 18086,
    "linear": 18087,
}

DEFAULT_TOKENS: dict[str, str] = {
    "github": "ghp_mock_cinipal_token",
    "pagerduty": "pd_mock_cinipal_key",
    "datadog_api": "dd_mock_api_key",
    "datadog_app": "dd_mock_app_key",
    "sentry": "sntrys_mock_cinipal_token",
    "opsgenie": "og_mock_cinipal_key",
    "incidentio": "inc_mock_cinipal_token",
    "linear": "lin_api_mock_cinipal",
}


def _expected_token(key: str) -> str:
    env_name = f"MOCK_{key.upper()}_TOKEN"
    return os.environ.get(env_name) or DEFAULT_TOKENS[key]


def _rate_limit_headers(remaining: int = 59) -> dict[str, str]:
    return {
        "X-RateLimit-Limit": "60",
        "X-RateLimit-Remaining": str(max(0, remaining)),
    }


def _is_rate_limited(request: Request) -> bool:
    return request.headers.get("x-mock-rate-limit") in ("1", "true", "yes")


def _json_response(
    body: Any,
    status_code: int = 200,
    extra_headers: dict[str, str] | None = None,
) -> JSONResponse:
    headers = _rate_limit_headers()
    if extra_headers:
        headers.update(extra_headers)
    return JSONResponse(content=body, status_code=status_code, headers=headers)


async def _read_json(request: Request) -> tuple[Any, bool]:
    raw = await request.body()
    if not raw:
        return None, True
    try:
        return await request.json(), True
    except Exception:
        return None, False


# ---------------------------------------------------------------------------
# 1. GitHub REST API
# ---------------------------------------------------------------------------


def _build_github_app() -> FastAPI:
    app = FastAPI(title="GitHub REST API Mock")
    state: dict[str, Any] = seed_github()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"message": "API rate limit exceeded", "documentation_url": "https://docs.github.com/rest"},
                status_code=429,
                extra_headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        token = _expected_token("github")
        if auth not in (f"Bearer {token}", f"token {token}"):
            return _json_response(
                {"message": "Bad credentials", "documentation_url": "https://docs.github.com/rest"},
                status_code=401,
            )
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "github"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_github())
        return {"ok": True}

    @app.get("/repos/{owner}/{repo}")
    def get_repo(owner: str, repo: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        full = f"{owner}/{repo}"
        item = state["repos"].get(full)
        if not item:
            return _json_response(
                {"message": "Not Found", "documentation_url": "https://docs.github.com/rest"},
                status_code=404,
            )
        return _json_response(item)

    @app.get("/repos/{owner}/{repo}/commits")
    def list_commits(owner: str, repo: str, request: Request, page: int = 1, per_page: int = 30):
        err = _check_auth(request)
        if err:
            return err
        full = f"{owner}/{repo}"
        items = state["commits"].get(full, [])
        start = max(0, (page - 1) * per_page)
        sliced = items[start : start + per_page]
        headers: dict[str, str] = {}
        if start + per_page < len(items):
            base_url = str(request.url).split("?")[0]
            headers["Link"] = f'<{base_url}?page={page + 1}&per_page={per_page}>; rel="next"'
        return _json_response(sliced, extra_headers=headers)

    @app.get("/repos/{owner}/{repo}/contents/{path:path}")
    def get_content(owner: str, repo: str, path: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        entry = state["contents"].get((f"{owner}/{repo}", path))
        if not entry:
            return _json_response(
                {"message": "Not Found", "documentation_url": "https://docs.github.com/rest"},
                status_code=404,
            )
        return _json_response(entry)

    @app.get("/repos/{owner}/{repo}/pulls")
    def list_pulls(owner: str, repo: str, request: Request, page: int = 1, per_page: int = 30):
        err = _check_auth(request)
        if err:
            return err
        items = state["pulls"].get(f"{owner}/{repo}", [])
        start = max(0, (page - 1) * per_page)
        sliced = items[start : start + per_page]
        headers: dict[str, str] = {}
        if start + per_page < len(items):
            base_url = str(request.url).split("?")[0]
            headers["Link"] = f'<{base_url}?page={page + 1}&per_page={per_page}>; rel="next"'
        return _json_response(sliced, extra_headers=headers)

    @app.post("/repos/{owner}/{repo}/pulls")
    async def create_pull(owner: str, repo: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = ["invalid JSON"] if not ok else validate_request_body("github", "post", "/repos/{owner}/{repo}/pulls", body)
        if errs:
            return _json_response(
                {
                    "message": "Validation Failed",
                    "documentation_url": "https://docs.github.com/rest/pulls/pulls#create-a-pull-request",
                    "errors": [{"message": e} for e in errs],
                },
                status_code=422,
            )
        full = f"{owner}/{repo}"
        pulls = state["pulls"].setdefault(full, [])
        number = len(pulls) + 1
        state["next_id"] += 1
        pr = {
            "id": state["next_id"],
            "number": number,
            "state": "open",
            "title": body["title"],
            "body": body.get("body"),
            "html_url": f"https://github.com/{full}/pull/{number}",
            "head": {"ref": body["head"]},
            "base": {"ref": body["base"]},
        }
        pulls.append(pr)
        return _json_response(pr, status_code=201)

    @app.get("/repos/{owner}/{repo}/issues/{issue_number}/comments")
    def list_comments(owner: str, repo: str, issue_number: int, request: Request):
        err = _check_auth(request)
        if err:
            return err
        return _json_response(state["comments"].get((f"{owner}/{repo}", issue_number), []))

    @app.post("/repos/{owner}/{repo}/issues/{issue_number}/comments")
    async def create_comment(owner: str, repo: str, issue_number: int, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = (
            ["invalid JSON"]
            if not ok
            else validate_request_body(
                "github", "post", "/repos/{owner}/{repo}/issues/{issue_number}/comments", body
            )
        )
        if errs:
            return _json_response(
                {
                    "message": "Validation Failed",
                    "documentation_url": "https://docs.github.com/rest/issues/comments",
                    "errors": [{"message": e} for e in errs],
                },
                status_code=422,
            )
        full = f"{owner}/{repo}"
        comments = state["comments"].setdefault((full, issue_number), [])
        state["next_id"] += 1
        comment = {
            "id": state["next_id"],
            "body": body["body"],
            "created_at": DEMO_TS,
            "html_url": f"https://github.com/{full}/issues/{issue_number}#issuecomment-{state['next_id']}",
        }
        comments.append(comment)
        return _json_response(comment, status_code=201)

    return app


# ---------------------------------------------------------------------------
# 2. PagerDuty REST API v2
# ---------------------------------------------------------------------------


def _build_pagerduty_app() -> FastAPI:
    app = FastAPI(title="PagerDuty REST API v2 Mock")
    state: dict[str, Any] = seed_pagerduty()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"error": {"message": "Too Many Requests", "code": 429}},
                status_code=429,
                extra_headers={"Retry-After": "30", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        if auth != f"Token token={_expected_token('pagerduty')}":
            return _json_response(
                {"error": {"message": "You are not authorized to access this resource", "code": 2006}},
                status_code=401,
            )
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "pagerduty"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_pagerduty())
        return {"ok": True}

    @app.get("/incidents")
    def list_incidents(request: Request, offset: int = 0, limit: int = 25):
        err = _check_auth(request)
        if err:
            return err
        items = state["incidents"]
        sliced = items[offset : offset + limit]
        return _json_response(
            {
                "incidents": sliced,
                "limit": limit,
                "offset": offset,
                "more": offset + limit < len(items),
                "total": len(items),
            }
        )

    @app.get("/incidents/{incident_id}")
    def get_incident(incident_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        for inc in state["incidents"]:
            if inc["id"] == incident_id:
                return _json_response({"incident": inc})
        return _json_response({"error": {"message": "Incident Not Found", "code": 2100}}, status_code=404)

    @app.put("/incidents/{incident_id}")
    async def update_incident(incident_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = ["invalid JSON"] if not ok else validate_request_body("pagerduty", "put", "/incidents/{id}", body)
        if errs:
            return _json_response(
                {"error": {"message": "Invalid Input Provided", "code": 2001, "errors": errs}},
                status_code=400,
            )
        for inc in state["incidents"]:
            if inc["id"] == incident_id:
                update = body["incident"]
                if update.get("status"):
                    inc["status"] = update["status"]
                if "escalation_level" in update:
                    inc["escalation_level"] = update["escalation_level"]
                if "assignments" in update:
                    inc["assignments"] = update["assignments"]
                    inc["reassigned"] = True
                if update.get("resolution"):
                    inc["resolution"] = update["resolution"]
                return _json_response({"incident": inc})
        return _json_response({"error": {"message": "Incident Not Found", "code": 2100}}, status_code=404)

    @app.get("/services")
    def list_services(request: Request, offset: int = 0, limit: int = 25):
        err = _check_auth(request)
        if err:
            return err
        items = state["services"]
        sliced = items[offset : offset + limit]
        return _json_response(
            {
                "services": sliced,
                "limit": limit,
                "offset": offset,
                "more": offset + limit < len(items),
            }
        )

    @app.get("/oncalls")
    def list_oncalls(request: Request):
        err = _check_auth(request)
        if err:
            return err
        return _json_response({"oncalls": list(state.get("oncalls") or [])})

    return app


# ---------------------------------------------------------------------------
# 3. Datadog API v1/v2
# ---------------------------------------------------------------------------


def _build_datadog_app() -> FastAPI:
    app = FastAPI(title="Datadog API v1/v2 Mock")
    state: dict[str, Any] = seed_datadog()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"errors": ["Rate limit of 60 requests in 60 seconds reached"]},
                status_code=429,
                extra_headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )
        api_key = request.headers.get("dd-api-key", "")
        app_key = request.headers.get("dd-application-key", "")
        if api_key != _expected_token("datadog_api") or app_key != _expected_token("datadog_app"):
            return _json_response({"errors": ["Forbidden"]}, status_code=403)
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "datadog"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_datadog())
        return {"ok": True}

    @app.get("/api/v1/monitor")
    def list_monitors(request: Request, page: int = 0, page_size: int = 50):
        err = _check_auth(request)
        if err:
            return err
        items = state["monitors"]
        start = max(0, page * page_size)
        return _json_response(items[start : start + page_size])

    @app.get("/api/v1/monitor/{monitor_id}")
    def get_monitor(monitor_id: int, request: Request):
        err = _check_auth(request)
        if err:
            return err
        for mon in state["monitors"]:
            if mon["id"] == monitor_id:
                return _json_response(mon)
        return _json_response({"errors": ["Monitor not found"]}, status_code=404)

    @app.post("/api/v1/monitor/{monitor_id}/mute")
    def mute_monitor(monitor_id: int, request: Request):
        err = _check_auth(request)
        if err:
            return err
        for mon in state["monitors"]:
            if mon["id"] == monitor_id:
                mon["muted"] = True
                return _json_response(mon)
        return _json_response({"errors": ["Monitor not found"]}, status_code=404)

    @app.get("/api/v1/events")
    def list_events(request: Request):
        err = _check_auth(request)
        if err:
            return err
        return _json_response({"events": state["events"]})

    @app.post("/api/v1/events")
    async def create_event(request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = ["invalid JSON"] if not ok else validate_request_body("datadog", "post", "/api/v1/events", body)
        if errs:
            return _json_response({"errors": errs}, status_code=400)
        evt = {
            "id": state["next_event_id"],
            "title": body["title"],
            "text": body["text"],
            "date_happened": DEMO_TS_EPOCH,
            "tags": body.get("tags", []),
        }
        state["next_event_id"] += 1
        state["events"].append(evt)
        return _json_response({"status": "ok", "event": evt}, status_code=202)

    @app.post("/api/v2/logs/events/search")
    async def search_logs(request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        if not ok or body is None:
            return _json_response({"errors": ["invalid JSON body"]}, status_code=400)
        errs = validate_request_body("datadog", "post", "/api/v2/logs/events/search", body)
        if errs:
            return _json_response({"errors": errs}, status_code=400)
        query = (body.get("filter") or {}).get("query", "").lower()
        page_cfg = body.get("page") or {}
        limit = int(page_cfg.get("limit", 10))
        offset = int(page_cfg.get("cursor", "0") or "0")
        matched = [
            log
            for log in state["logs"]
            if not query
            or query in log["attributes"]["service"].lower()
            or query in log["attributes"]["message"].lower()
        ]
        sliced = matched[offset : offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(matched) else None
        return _json_response({"data": sliced, "meta": {"page": {"after": next_cursor}}})

    return app


# ---------------------------------------------------------------------------
# 4. Sentry REST API
# ---------------------------------------------------------------------------


def _build_sentry_app() -> FastAPI:
    app = FastAPI(title="Sentry REST API Mock")
    state: dict[str, Any] = seed_sentry()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"detail": "Request was throttled."},
                status_code=429,
                extra_headers={"Retry-After": "45", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {_expected_token('sentry')}":
            return _json_response({"detail": "Invalid token"}, status_code=401)
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "sentry"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_sentry())
        return {"ok": True}

    @app.get("/api/0/projects/{organization_slug}/{project_slug}/issues/")
    def list_project_issues(
        organization_slug: str,
        project_slug: str,
        request: Request,
        cursor: str | None = None,
        limit: int = 25,
    ):
        err = _check_auth(request)
        if err:
            return err
        offset = int(cursor.split(":")[0]) if cursor and ":" in cursor else 0
        items = state["issues"]
        sliced = items[offset : offset + limit]
        has_next = offset + limit < len(items)
        next_cur = f"{offset + limit}:{limit}:0"
        base_url = str(request.url).split("?")[0]
        link = f'<{base_url}?cursor={next_cur}&limit={limit}>; rel="next"; results="{"true" if has_next else "false"}"; cursor="{next_cur}"'
        return _json_response(sliced, extra_headers={"Link": link})

    @app.get("/api/0/issues/{issue_id}/")
    def get_issue(issue_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        for issue in state["issues"]:
            if issue["id"] == issue_id:
                return _json_response(issue)
        return _json_response({"detail": "The requested resource does not exist"}, status_code=404)

    @app.put("/api/0/issues/{issue_id}/")
    async def update_issue(issue_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = ["invalid JSON"] if not ok else validate_request_body("sentry", "put", "/api/0/issues/{issue_id}/", body)
        if errs:
            return _json_response({"detail": "; ".join(errs)}, status_code=400)
        for issue in state["issues"]:
            if issue["id"] == issue_id:
                issue["status"] = body["status"]
                return _json_response(issue)
        return _json_response({"detail": "The requested resource does not exist"}, status_code=404)

    @app.get("/api/0/issues/{issue_id}/events/")
    def list_issue_events(issue_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        if issue_id not in state["events"]:
            return _json_response({"detail": "The requested resource does not exist"}, status_code=404)
        return _json_response(state["events"][issue_id])

    return app


# ---------------------------------------------------------------------------
# 5. Opsgenie Alert API v2
# ---------------------------------------------------------------------------


def _build_opsgenie_app() -> FastAPI:
    app = FastAPI(title="Opsgenie Alert API v2 Mock")
    state: dict[str, Any] = seed_opsgenie()

    def _req_id() -> str:
        return str(uuid.uuid4())

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"message": "Too many requests", "took": 0.001, "requestId": _req_id()},
                status_code=429,
                extra_headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        if auth != f"GenieKey {_expected_token('opsgenie')}":
            return _json_response(
                {"message": "Could not authenticate", "took": 0.001, "requestId": _req_id()},
                status_code=401,
            )
        return None

    def _find_alert(identifier: str) -> dict[str, Any] | None:
        for alert in state["alerts"]:
            if alert["id"] == identifier or alert["alias"] == identifier:
                return alert
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "opsgenie"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_opsgenie())
        return {"ok": True}

    @app.get("/v2/alerts")
    def list_alerts(request: Request, offset: int = 0, limit: int = 20):
        err = _check_auth(request)
        if err:
            return err
        items = state["alerts"]
        sliced = items[offset : offset + limit]
        base_url = str(request.url).split("?")[0]
        next_url = f"{base_url}?offset={offset + limit}&limit={limit}" if offset + limit < len(items) else None
        return _json_response(
            {
                "data": sliced,
                "paging": {"next": next_url},
                "took": 0.002,
                "requestId": _req_id(),
            }
        )

    @app.get("/v2/alerts/{identifier}")
    def get_alert(identifier: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        alert = _find_alert(identifier)
        if not alert:
            return _json_response(
                {"message": "Alert does not exist", "took": 0.001, "requestId": _req_id()},
                status_code=404,
            )
        return _json_response({"data": alert, "took": 0.001, "requestId": _req_id()})

    @app.post("/v2/alerts/{identifier}/acknowledge")
    async def ack_alert(identifier: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        if not ok:
            return _json_response(
                {"message": "Invalid JSON", "took": 0.001, "requestId": _req_id()},
                status_code=400,
            )
        errs = validate_request_body("opsgenie", "post", "/v2/alerts/{identifier}/acknowledge", body)
        if errs:
            return _json_response(
                {"message": "; ".join(errs), "took": 0.001, "requestId": _req_id()},
                status_code=400,
            )
        alert = _find_alert(identifier)
        if not alert:
            return _json_response(
                {"message": "Alert does not exist", "took": 0.001, "requestId": _req_id()},
                status_code=404,
            )
        alert["acknowledged"] = True
        return _json_response(
            {"result": "Request will be processed", "took": 0.001, "requestId": _req_id()},
            status_code=202,
        )

    @app.post("/v2/alerts/{identifier}/close")
    async def close_alert(identifier: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        if not ok:
            return _json_response(
                {"message": "Invalid JSON", "took": 0.001, "requestId": _req_id()},
                status_code=400,
            )
        errs = validate_request_body("opsgenie", "post", "/v2/alerts/{identifier}/close", body)
        if errs:
            return _json_response(
                {"message": "; ".join(errs), "took": 0.001, "requestId": _req_id()},
                status_code=400,
            )
        alert = _find_alert(identifier)
        if not alert:
            return _json_response(
                {"message": "Alert does not exist", "took": 0.001, "requestId": _req_id()},
                status_code=404,
            )
        alert["status"] = "closed"
        return _json_response(
            {"result": "Request will be processed", "took": 0.001, "requestId": _req_id()},
            status_code=202,
        )

    return app


# ---------------------------------------------------------------------------
# 6. incident.io REST API v2
# ---------------------------------------------------------------------------


def _build_incidentio_app() -> FastAPI:
    app = FastAPI(title="incident.io REST API v2 Mock")
    state: dict[str, Any] = seed_incidentio()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"type": "rate_limit_error", "status": 429, "message": "Rate limit exceeded"},
                status_code=429,
                extra_headers={"Retry-After": "30", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {_expected_token('incidentio')}":
            return _json_response(
                {"type": "authentication_error", "status": 401, "message": "Invalid API key"},
                status_code=401,
            )
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "incidentio"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_incidentio())
        return {"ok": True}

    @app.get("/v2/incidents")
    def list_incidents(request: Request, page_size: int = 25, after: str | None = None):
        err = _check_auth(request)
        if err:
            return err
        items = state["incidents"]
        start = 0
        if after:
            for idx, inc in enumerate(items):
                if inc["id"] == after:
                    start = idx + 1
                    break
        sliced = items[start : start + page_size]
        next_after = sliced[-1]["id"] if start + page_size < len(items) and sliced else None
        return _json_response(
            {
                "incidents": sliced,
                "pagination_meta": {
                    "after": next_after,
                    "page_size": page_size,
                    "total_record_count": len(items),
                },
            }
        )

    @app.get("/v2/incidents/{incident_id}")
    def get_incident(incident_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        for inc in state["incidents"]:
            if inc["id"] == incident_id:
                return _json_response({"incident": inc})
        return _json_response(
            {"type": "not_found", "status": 404, "message": "Incident not found"},
            status_code=404,
        )

    @app.post("/v2/incidents")
    async def create_incident(request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = ["invalid JSON"] if not ok else validate_request_body("incidentio", "post", "/v2/incidents", body)
        if errs:
            return _json_response(
                {"type": "validation_error", "status": 422, "message": "; ".join(errs)},
                status_code=422,
            )
        idem = body["idempotency_key"]
        if idem in state["idempotency"]:
            return _json_response({"incident": state["idempotency"][idem]})
        num = state["next_num"]
        state["next_num"] += 1
        inc = {
            "id": f"01JINC{num:04d}",
            "reference": f"INC-{num}",
            "name": body["name"],
            "summary": body.get("summary"),
            "status": "triage",
            "severity": body["severity"],
            "created_at": DEMO_TS,
        }
        state["incidents"].append(inc)
        state["idempotency"][idem] = inc
        return _json_response({"incident": inc})

    @app.post("/v2/incidents/{incident_id}/actions/edit")
    async def edit_incident(incident_id: str, request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        errs = (
            ["invalid JSON"]
            if not ok
            else validate_request_body("incidentio", "post", "/v2/incidents/{id}/actions/edit", body)
        )
        if errs:
            return _json_response(
                {"type": "validation_error", "status": 422, "message": "; ".join(errs)},
                status_code=422,
            )
        for inc in state["incidents"]:
            if inc["id"] == incident_id:
                patch = body["incident"]
                for field in ("name", "summary", "status"):
                    if field in patch:
                        inc[field] = patch[field]
                return _json_response({"incident": inc})
        return _json_response(
            {"type": "not_found", "status": 404, "message": "Incident not found"},
            status_code=404,
        )

    return app


# ---------------------------------------------------------------------------
# 7. Linear GraphQL API
# ---------------------------------------------------------------------------


def _build_linear_app() -> FastAPI:
    app = FastAPI(title="Linear GraphQL API Mock")
    state: dict[str, Any] = seed_linear()

    def _check_auth(request: Request) -> JSONResponse | None:
        if _is_rate_limited(request):
            return _json_response(
                {"errors": [{"message": "Rate limit exceeded", "extensions": {"code": "RATELIMITED"}}]},
                status_code=429,
                extra_headers={"Retry-After": "60", "X-RateLimit-Remaining": "0"},
            )
        auth = request.headers.get("authorization", "")
        token = _expected_token("linear")
        if auth not in (token, f"Bearer {token}"):
            return _json_response(
                {
                    "errors": [
                        {"message": "Authentication required", "extensions": {"code": "AUTHENTICATION_ERROR"}}
                    ]
                },
                status_code=401,
            )
        return None

    @app.get("/__mock/health")
    def health():
        return {"ok": True, "vendor": "linear"}

    @app.post("/__mock/reset")
    def reset():
        state.clear()
        state.update(seed_linear())
        return {"ok": True}

    @app.post("/graphql")
    async def graphql(request: Request):
        err = _check_auth(request)
        if err:
            return err
        body, ok = await _read_json(request)
        if not ok or not isinstance(body, dict) or not isinstance(body.get("query"), str):
            return _json_response(
                {"errors": [{"message": "GraphQL query string required", "extensions": {"code": "BAD_USER_INPUT"}}]},
                status_code=400,
            )
        query: str = body["query"]
        variables: dict[str, Any] = body.get("variables") or {}

        # Mutations
        if re.search(r"\bissueCreate\b", query):
            inp = variables.get("input") or {}
            if not isinstance(inp, dict) or not inp.get("teamId") or not inp.get("title"):
                return _json_response(
                    {"errors": [{"message": "IssueCreateInput requires teamId and title", "extensions": {"code": "BAD_USER_INPUT"}}]},
                    status_code=400,
                )
            num = state["next_num"]
            state["next_num"] += 1
            issue = {
                "id": f"lin-iss-{num}",
                "identifier": f"SRE-{num}",
                "title": str(inp["title"]),
                "description": inp.get("description"),
                "priority": int(inp.get("priority", 2)),
                "state": "Todo",
                "teamId": str(inp["teamId"]),
                "createdAt": DEMO_TS,
                "comments": [],
            }
            state["issues"].append(issue)
            return _json_response({"data": {"issueCreate": {"success": True, "issue": issue}}})

        if re.search(r"\bcommentCreate\b", query):
            inp = variables.get("input") or {}
            if not isinstance(inp, dict) or not inp.get("issueId") or not inp.get("body"):
                return _json_response(
                    {"errors": [{"message": "CommentCreateInput requires issueId and body", "extensions": {"code": "BAD_USER_INPUT"}}]},
                    status_code=400,
                )
            for issue in state["issues"]:
                if issue["id"] == inp["issueId"]:
                    cid = state["next_comment"]
                    state["next_comment"] += 1
                    comment = {"id": f"lin-cmt-{cid}", "body": str(inp["body"]), "createdAt": DEMO_TS}
                    issue["comments"].append(comment)
                    return _json_response({"data": {"commentCreate": {"success": True, "comment": comment}}})
            return _json_response(
                {"errors": [{"message": "Issue not found", "extensions": {"code": "NOT_FOUND"}}]},
                status_code=200,
            )

        # Queries
        if re.search(r"\bissues\b", query):
            first = int(variables.get("first", 50))
            after = variables.get("after")
            offset = 0
            if isinstance(after, str) and after.startswith("cursor:"):
                offset = int(after.split(":", 1)[1])
            items = state["issues"]
            sliced = items[offset : offset + first]
            has_next = offset + first < len(items)
            end_cursor = f"cursor:{offset + len(sliced)}" if sliced else None
            return _json_response(
                {
                    "data": {
                        "issues": {
                            "nodes": sliced,
                            "pageInfo": {"hasNextPage": has_next, "endCursor": end_cursor},
                        }
                    }
                }
            )

        if re.search(r"\bissue\s*\(", query):
            issue_id = variables.get("id")
            if not issue_id:
                m = re.search(r'issue\s*\(\s*id\s*:\s*"([^"]+)"', query)
                issue_id = m.group(1) if m else None
            found = next((i for i in state["issues"] if i["id"] == issue_id), None)
            return _json_response({"data": {"issue": found}})

        if re.search(r"\bteams\b", query):
            return _json_response({"data": {"teams": {"nodes": state["teams"]}}})

        return _json_response(
            {"errors": [{"message": "Unknown GraphQL operation", "extensions": {"code": "GRAPHQL_VALIDATION_FAILED"}}]},
            status_code=400,
        )

    return app


_BUILDERS = {
    "github": _build_github_app,
    "pagerduty": _build_pagerduty_app,
    "datadog": _build_datadog_app,
    "sentry": _build_sentry_app,
    "opsgenie": _build_opsgenie_app,
    "incidentio": _build_incidentio_app,
    "linear": _build_linear_app,
}


def create_vendor_app(vendor: str) -> FastAPI:
    if vendor not in _BUILDERS:
        raise ValueError(f"unknown vendor {vendor!r}; expected one of {sorted(_BUILDERS)}")
    return _BUILDERS[vendor]()


def create_all_vendors_app() -> FastAPI:
    root = FastAPI(title="Cinipal Vendor API Mocks")

    @root.get("/__mock/health")
    def health():
        return {"ok": True, "vendors": sorted(_BUILDERS)}

    for name in _BUILDERS:
        root.mount(f"/{name}", create_vendor_app(name))
    return root
