"""App factory of the control-plane service: sign-in routes plus the built web app."""

import asyncio
import contextlib
import logging
import time
from collections.abc import Sequence
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from psycopg import Error as DatabaseError
from starlette.concurrency import run_in_threadpool
from starlette.routing import Match

from api.errors import ApiError, ErrorCode, error_response, register_error_handlers
from app.policy import policy_store_for_store
from tools.mcp_oauth import PendingFlows
from tools.overrides import overrides_for_store
from tools.registry import registry_for_store

from .api import actions, alert_connections, alert_filters, analytics, approval_authz, approvals, auth, connections, github_identity, keys, mcp, slack_actor, users
from .api import knowledge as knowledge_api
from .api import knowledge_files as knowledge_files_api
from .api import events as events_api
from .api import evidence as evidence_api
from .api import investigations as investigations_api
from .api import milestones as milestones_api
from .api import feedback as feedback_api
from .api import instructions as instructions_api
from .api import knowledge_skills as knowledge_skills_api
from .api import limits as limits_api
from .api import service_accounts
from .api import sessions as sessions_api
from .api import tools as tools_api
from .api import retention as retention_api
from .api import usage as usage_api
from .api import postmortems as postmortems_api
from .api import usage_settings as usage_settings_api
from .audit import is_v1_api_path, record_api_request
from .auth import (
    ServiceAccountAuth,
    allowed_methods_for_request,
    enforce_request_auth,
    is_public_api_path,
    is_service_account_path,
)
from .ingest import alerts as alerts_ingest
from .ingest import channels as channels_ingest
from .ingest.store import AlertStore, MemoryAlertStore, PostgresAlertStore
from .oidc import OidcClient
from .ratelimit import MemoryRateLimiter, PostgresRateLimiter, RateLimiter
from .security import add_security_headers
from .sessions import Clock, SessionService, utc_now
from .settings import Settings
from .store import AuthStore

log = logging.getLogger("cinipal.control")
REFRESH_EVERY_S = 30
# Unknown paths here are API errors, never the web app's index page.
API_PREFIXES = ("api", "admin", "auth", "assets", "connections", "hooks", "mcp", "service-accounts", ".well-known")


async def _refresh_loop(sessions: SessionService) -> None:
    while True:
        await asyncio.sleep(REFRESH_EVERY_S)
        try:
            await asyncio.to_thread(sessions.refresh_due)
        except Exception:
            log.exception("background refresh failed")


def _default_rate_limiter(store: AuthStore, *, limit: int, window_seconds: int) -> RateLimiter:
    db = getattr(store, "db", None)
    if db is not None and not getattr(db, "is_memory", True):
        return PostgresRateLimiter(db, limit=limit, window_seconds=window_seconds)
    return MemoryRateLimiter(limit=limit, window_seconds=window_seconds)


def _default_alert_store(store: AuthStore) -> AlertStore:
    db = getattr(store, "db", None)
    if db is not None and not getattr(db, "is_memory", True):
        return PostgresAlertStore(db)
    return MemoryAlertStore()


def create_app(settings: Settings, store: AuthStore, org_id: str, *, oidc: OidcClient | None = None,
               clock: Clock = utc_now, rate_limiter: RateLimiter | None = None,
               events_rate_limiter: RateLimiter | None = None,
               routers: Sequence[APIRouter] = (), limit_store=None, audit_store=None,
               secret_store=None, connection_store=None, connection_service=None,
               connection_test_query=None, connection_job_operation=None,
               alert_store: AlertStore | None = None, on_alert_ingested=None,
               tool_registry=None, policy_store=None,
               slack_client=None, github_oauth=None) -> FastAPI:
    oidc = oidc or OidcClient(settings)
    sessions = SessionService(settings, store, oidc, clock)
    rate_limiter = rate_limiter or MemoryRateLimiter()
    events_rate_limiter = events_rate_limiter or _default_rate_limiter(
        store,
        limit=events_api.EVENTS_RATE_LIMIT,
        window_seconds=events_api.EVENTS_RATE_WINDOW_SECONDS,
    )

    mcp_server = mcp.build_streamable_server(settings)
    mcp_http = mcp_server.streamable_http_app()

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        async with mcp_server.session_manager.run():
            task = asyncio.create_task(_refresh_loop(sessions))
            try:
                yield
            finally:
                task.cancel()

    app = FastAPI(title="cinipal-control", openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    mcp_http.state = app.state
    app.state.settings = settings
    app.state.store = store
    app.state.service_account_auth = ServiceAccountAuth(store.service_accounts, org_id, settings.service_account_key_pepper)
    app.state.org_id = org_id
    app.state.oidc = oidc
    app.state.sessions = sessions
    app.state.rate_limiter = rate_limiter
    app.state.events_rate_limiter = events_rate_limiter
    app.state.limit_store = limit_store if limit_store is not None else getattr(store, "db", None)
    app.state.audit_store = audit_store if audit_store is not None else getattr(store, "db", None)
    app.state.secret_store = secret_store
    audit = app.state.audit_store
    app.state.tool_registry = tool_registry or (registry_for_store(audit) if audit is not None else None)
    app.state.policy_store = policy_store or (policy_store_for_store(audit) if audit is not None else None)
    app.state.tool_overrides = overrides_for_store(audit) if audit is not None else None
    app.state.connection_store = connection_store
    if connection_service is not None and getattr(connection_service, "audit_store", None) is None:
        connection_service.audit_store = app.state.audit_store
    app.state.connection_service = connection_service
    app.state.mcp_oauth_flows = PendingFlows()
    app.state.github_oauth = github_oauth
    app.state.github_oauth_states = {}
    app.state.connection_test_query = connection_test_query
    app.state.connection_job_operation = connection_job_operation
    app.state.alert_store = alert_store if alert_store is not None else _default_alert_store(store)
    app.state.on_alert_ingested = on_alert_ingested
    app.state.slack_client = slack_client
    register_error_handlers(app)
    webhook_inflight: dict[str, int] = {}
    webhook_total = 0

    @app.middleware("http")
    async def protect(request: Request, call_next):
        nonlocal webhook_total
        if (
            request.url.path.startswith((alerts_ingest.HOOKS_ALERTS_PREFIX, channels_ingest.HOOKS_CHANNELS_PREFIX))
        ):
            key = request.url.path.rsplit("/", 1)[-1]
            active = webhook_inflight.get(key, 0)
            if webhook_total >= 32 or active >= 4:
                response = error_response(429, ErrorCode.resource_exhausted, "Webhook intake is busy.", retry_after=3)
            else:
                webhook_total += 1
                webhook_inflight[key] = active + 1
                try:
                    response = await call_next(request)
                finally:
                    webhook_total -= 1
                    remaining = webhook_inflight[key] - 1
                    if remaining:
                        webhook_inflight[key] = remaining
                    else:
                        webhook_inflight.pop(key)
        elif (
            request.url.path.startswith(slack_actor.INTERNAL_SLACK_PREFIX)
            or request.url.path.startswith(approval_authz.INTERNAL_APPROVALS_PREFIX)
            or request.url.path == connections.INTERNAL_HEALTH_PATH
        ):
            response = await call_next(request)
        else:
            rejected = await run_in_threadpool(enforce_request_auth, request, settings, store, org_id, sessions)
            if rejected is None:
                principal = getattr(request.state, "principal", None)
                if principal is not None and principal.token_id and is_public_api_path(request.url.path):
                    decision = rate_limiter.check(org_id, principal.token_id, sessions.clock())
                    if not decision.allowed:
                        rejected = error_response(
                            429,
                            ErrorCode.resource_exhausted,
                            "Rate limit exceeded. Try again later.",
                            retry_after=decision.retry_after,
                        )
            response = rejected if rejected is not None else await call_next(request)
        if response.status_code == 405:
            allowed = allowed_methods_for_request(request.app, request.scope)
            if allowed:
                response.headers["Allow"] = ", ".join(allowed)
        add_security_headers(response, settings)
        if (
            request.url.path in ("/mcp", "/settings/usage")
            or is_service_account_path(request.url.path)
            or request.url.path.startswith(("/auth/", "/api/", "/admin/", "/connections/", "/hooks/", "/mcp/"))
        ):
            response.headers["Cache-Control"] = "no-store"
        return response

    # Registered after `protect` so it wraps outermost and records every /api/v1 request,
    # including 401/403/429 responses returned by `protect`.
    @app.middleware("http")
    async def audit_api_requests(request: Request, call_next):
        if not is_v1_api_path(request.url.path):
            return await call_next(request)
        started = time.monotonic()
        response = await call_next(request)
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        try:
            await run_in_threadpool(record_api_request, request.app.state, request, response, duration_ms=duration_ms)
        except DatabaseError as exc:
            # The handler may already have committed. Return its response and alert on the audit failure.
            log.error("Request audit write failed (SQLSTATE %s)", exc.sqlstate)
        return response

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    app.include_router(auth.router)
    app.include_router(github_identity.router)
    app.include_router(approvals.router)
    app.include_router(connections.router)
    app.include_router(connections.router, prefix="/api/v1")
    app.include_router(connections.internal_router)
    app.include_router(connections.oauth_callback_router)
    app.include_router(keys.router)
    app.include_router(service_accounts.router)
    app.include_router(users.router)
    app.include_router(instructions_api.router)
    app.include_router(knowledge_skills_api.router)
    app.include_router(limits_api.router)
    app.include_router(slack_actor.router)
    app.include_router(approval_authz.router)
    app.include_router(sessions_api.router)
    app.include_router(analytics.router)
    app.include_router(knowledge_api.router)
    app.include_router(knowledge_files_api.router)
    app.include_router(actions.router)
    app.include_router(tools_api.router)
    app.include_router(events_api.router)
    app.include_router(evidence_api.router)
    app.include_router(investigations_api.router)
    app.include_router(investigations_api.alerts_router)
    app.include_router(milestones_api.router)
    app.include_router(feedback_api.router)
    app.include_router(usage_api.router)
    app.include_router(usage_settings_api.router)
    app.include_router(postmortems_api.router)
    app.include_router(retention_api.router)
    app.include_router(mcp.router)
    app.include_router(mcp.well_known_router)
    app.include_router(alert_connections.router)
    app.include_router(alert_filters.router)
    app.include_router(alerts_ingest.router)
    app.include_router(channels_ingest.router)
    for router in routers:
        app.include_router(router)
    app.include_router(actions.record_router)
    app.mount("/mcp", mcp_http)
    _serve_web(app, settings.web_dist)
    return app


class _SpaRoute(APIRoute):
    """Catch-all web app route that never intercepts API_PREFIXES, preserving 404 and 405 Allow headers."""

    def matches(self, scope):
        if scope.get("type") == "http":
            first = scope.get("path", "").lstrip("/").split("/", 1)[0]
            if first in API_PREFIXES:
                return Match.NONE, {}
        return super().matches(scope)


def _serve_web(app: FastAPI, dist: Path) -> None:
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False), name="assets")

    def web(path: str):
        index = dist / "index.html"
        if not index.is_file():
            raise ApiError(ErrorCode.unavailable, "the web app is not built")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    app.router.add_api_route("/{path:path}", web, methods=["GET"], route_class_override=_SpaRoute)
