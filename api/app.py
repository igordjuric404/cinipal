"""The public REST API skeleton (M11-01).

Base paths (DECISIONS.md D12, recommended (a)): `/api/v1` for sessions, investigations
and knowledge files, `/api/v0` for the event log, which is beta. Until M01 (Postgres)
exists the API stores nothing; this module provides the base paths and the envelope
that every later REST ticket inherits. Where this app runs (its own container or the
connector process) waits on decision D7.
"""

from datetime import datetime
from typing import Callable

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import (
    KeyMetadataOverlay,
    issue_api_key,
    list_api_key_metadata,
    require_key,
    revoke_api_key,
)
from .errors import register_error_handlers

# The event log under /api/v0 is the legacy surface and is marked beta with this header.
BETA_HEADER = "X-Cinipal-Beta"


class CreateApiKeyRequest(BaseModel):
    kind: str = "personal"
    name: str = ""
    scopes: list[str] | None = None


def create_app(
    events=None,
    *,
    auth_store=None,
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

        @app.get("/mcp/v2/ping")
        def mcp_ping(principal=Depends(mcp_dep)):
            return {"ok": True, "key_kind": principal.key_kind}

    return app
