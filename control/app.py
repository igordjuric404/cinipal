"""App factory of the control-plane service: sign-in routes plus the built web app."""

import asyncio
import contextlib
import logging
from collections.abc import Sequence
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.errors import ApiError, ErrorCode, error_response, register_error_handlers

from .api import auth
from .oidc import OidcClient
from .security import CSRF_COOKIE, CSRF_HEADER, add_security_headers, csrf_ok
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
        if csrf_ok(request.method, request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
            response = await call_next(request)
        else:
            response = error_response(403, ErrorCode.permission_denied, "The CSRF token is missing or wrong.")
        add_security_headers(response, settings)
        if request.url.path.startswith(("/auth/", "/api/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    app.include_router(auth.router)
    for router in routers:
        app.include_router(router)
    _serve_web(app, settings.web_dist)
    return app


def _serve_web(app: FastAPI, dist: Path) -> None:
    app.mount("/assets", StaticFiles(directory=dist / "assets", check_dir=False), name="assets")

    @app.get("/{path:path}")
    def web(path: str):
        index = dist / "index.html"
        if path.split("/", 1)[0] in API_PREFIXES:
            raise ApiError(ErrorCode.not_found, "not found")
        if not index.is_file():
            raise ApiError(ErrorCode.unavailable, "the web app is not built")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
