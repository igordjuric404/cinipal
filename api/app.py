"""The public REST API skeleton (M11-01).

Base paths (DECISIONS.md D12, recommended (a)): `/api/v1` for sessions, investigations
and knowledge files, `/api/v0` for the event log, which is beta. Until M01 (Postgres)
exists the API stores nothing; this module provides the base paths and the envelope
that every later REST ticket inherits. Where this app runs (its own container or the
connector process) waits on decision D7.
"""

from datetime import datetime
from typing import Callable

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from .auth import (
    KeyMetadataOverlay,
    issue_api_key,
    list_api_key_metadata,
    require_key,
    revoke_api_key,
)
from .errors import ApiError, ErrorCode, register_error_handlers
from .investigations import InMemoryInvestigationRepository
from .mcp import build_mcp_tool_registry, handle_mcp_jsonrpc

# The event log under /api/v0 is the legacy surface and is marked beta with this header.
BETA_HEADER = "X-Cinipal-Beta"


class CreateApiKeyRequest(BaseModel):
    kind: str = "personal"
    name: str = ""
    scopes: list[str] | None = None


class StartInvestigationRequest(BaseModel):
    source: str | None = None
    alertId: str | None = None
    labels: dict[str, str] | None = None


def create_app(
    events=None,
    *,
    auth_store=None,
    investigation_repo: InMemoryInvestigationRepository | None = None,
    org_id: str = "00000000-0000-0000-0000-000000000001",
    clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    """Build the API app. `events` is the connector's EventLog (a `.get(channel)` method);
    None serves an empty log. When `auth_store` is supplied, /api/v1 routes enforce M11-02 keys."""
    app = FastAPI(title="cinipal-api", openapi_url=None, docs_url=None, redoc_url=None)
    register_error_handlers(app)
    overlay = KeyMetadataOverlay()

    @app.get("/api/v1")
    def v1_index():
        return {
            "version": "v1",
            "resources": ["sessions", "investigations", "knowledge-files", "api-keys"],
        }

    @app.get("/api/v0/events")
    def v0_events(channel: str | None = None):
        body = events.get(channel) if events is not None else []
        return JSONResponse(body, headers={BETA_HEADER: "true"})

    if auth_store is not None:
        rest_dep = require_key("rest", auth_store=auth_store, org_id=org_id, overlay=overlay, clock=clock)
        kb_dep = require_key("knowledge", auth_store=auth_store, org_id=org_id, overlay=overlay, clock=clock)
        mcp_dep = require_key("mcp", auth_store=auth_store, org_id=org_id, overlay=overlay, clock=clock)

        @app.post("/api/v1/api-keys")
        def create_key(body: CreateApiKeyRequest, principal=Depends(rest_dep)):
            return issue_api_key(
                auth_store,
                org_id,
                actor=principal,
                kind=body.kind,
                name=body.name,
                scopes=body.scopes,
                overlay=overlay,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/api-keys")
        def list_keys(principal=Depends(rest_dep)):
            return {
                "api_keys": list_api_key_metadata(
                    auth_store, org_id, owner_user_id=principal.user.id, overlay=overlay
                )
            }

        @app.post("/api/v1/api-keys/{key_id}/revoke")
        def revoke_key(key_id: str, principal=Depends(rest_dep)):
            return revoke_api_key(
                auth_store,
                org_id,
                key_id,
                actor=principal,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/knowledge/files")
        def list_knowledge_files(principal=Depends(kb_dep)):
            return {"files": [], "actor_user_id": principal.user.id}

        inv_repo = investigation_repo or InMemoryInvestigationRepository()

        @app.post("/api/v1/investigations", status_code=202)
        def start_investigation(body: StartInvestigationRequest, principal=Depends(rest_dep)):
            return inv_repo.start_investigation(
                org_id,
                source=body.source,
                alert_id=body.alertId,
                labels=body.labels,
                created_by_key_id=principal.key_id,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/investigations")
        def list_investigations(
            request: Request,
            startTime: str | None = None,
            endTime: str | None = None,
            cursor: str | None = None,
            limit: int = 20,
            principal=Depends(rest_dep),
        ):
            label_filters = {
                k[len("label.") :]: v
                for k, v in request.query_params.items()
                if k.startswith("label.") and len(k) > len("label.")
            }
            return inv_repo.list_investigations(
                org_id,
                start_time=startTime,
                end_time=endTime,
                label_filters=label_filters,
                cursor=cursor,
                limit=limit,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/investigations/{canvas_id}")
        def get_investigation(canvas_id: str, principal=Depends(rest_dep)):
            return inv_repo.get_investigation(org_id, canvas_id)

        @app.get("/mcp/v2/ping")
        def mcp_ping(principal=Depends(mcp_dep)):
            return {"ok": True, "key_kind": principal.key_kind}

        mcp_registry = build_mcp_tool_registry(inv_repo)

        def _require_mcp_transport_key(request: Request):
            try:
                principal = mcp_dep(request)
            except ApiError as exc:
                if exc.code == ErrorCode.permission_denied:
                    raise ApiError(
                        ErrorCode.unauthenticated,
                        "MCP endpoint requires a Bearer kind=mcp key.",
                    ) from None
                raise
            return principal

        @app.post("/mcp/v2")
        async def mcp_v2_post(request: Request, principal=Depends(_require_mcp_transport_key)):
            payload = await request.json()
            result = handle_mcp_jsonrpc(payload, registry=mcp_registry, org_id=org_id)
            return JSONResponse(result)

        @app.get("/mcp/v2")
        def mcp_v2_get():
            return JSONResponse(
                {
                    "error": {
                        "code": ErrorCode.invalid_argument.value,
                        "message": "GET /mcp/v2 is not supported; use stateless POST /mcp/v2.",
                    }
                },
                status_code=405,
                headers={"Allow": "POST"},
            )

        @app.api_route("/mcp/v2/", methods=["GET", "POST"])
        def mcp_v2_trailing_slash():
            return RedirectResponse(url="/mcp/v2", status_code=307)

    return app
