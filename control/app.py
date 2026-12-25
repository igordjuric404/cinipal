"""App factory of the control-plane service: sign-in routes plus the built web app."""

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.routing import Match

from api.errors import ApiError, ErrorCode, register_error_handlers

from .api import auth, keys, slack_actor
from .auth import allowed_methods_for_request, enforce_request_auth
from .oidc import OidcClient
from .security import add_security_headers
from .sessions import Clock, SessionService, utc_now
from .settings import Settings
from .store import AuthStore

log = logging.getLogger("cinipal.control")
REFRESH_EVERY_S = 30
# Unknown paths here are API errors, never the web app's index page.
API_PREFIXES = ("api", "auth", "assets", "mcp")


async def _refresh_loop(sessions: SessionService) -> None:
    while True:
        await asyncio.sleep(REFRESH_EVERY_S)
        try:
            await asyncio.to_thread(sessions.refresh_due)
        except Exception:
            log.exception("background refresh failed")


def create_app(settings: Settings, store: AuthStore, org_id: str, *, oidc: OidcClient | None = None,
               clock: Clock = utc_now, routers: Sequence[APIRouter] = ()) -> FastAPI:
    oidc = oidc or OidcClient(settings)
    sessions = SessionService(settings, store, oidc, clock)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        task = asyncio.create_task(_refresh_loop(sessions))
        yield
        task.cancel()

    app = FastAPI(title="cinipal-control", openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.store = store
    app.state.org_id = org_id
    app.state.oidc = oidc
    app.state.sessions = sessions
    register_error_handlers(app)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.url.path.startswith(slack_actor.INTERNAL_SLACK_PREFIX):
            response = await call_next(request)
        else:
            rejected = enforce_request_auth(request, settings, store, org_id, sessions)
            response = rejected if rejected is not None else await call_next(request)
        if response.status_code == 405:
            allowed = allowed_methods_for_request(request.app, request.scope)
            if allowed:
                response.headers["Allow"] = ", ".join(allowed)
        add_security_headers(response, settings)
        if request.url.path.startswith(("/auth/", "/api/", "/mcp/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    app.include_router(auth.router)
    app.include_router(keys.router)
    app.include_router(slack_actor.router)
    for router in routers:
        app.include_router(router)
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

    spa_router = APIRouter(route_class=_SpaRoute)

    @spa_router.get("/{path:path}")
    def web(path: str):
        index = dist / "index.html"
        if not index.is_file():
            raise ApiError(ErrorCode.unavailable, "the web app is not built")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    app.include_router(spa_router)
