"""The public REST API skeleton (M11-01).

Base paths (DECISIONS.md D12, recommended (a)): `/api/v1` for sessions, investigations
and knowledge files, `/api/v0` for the event log, which is beta. Until M01 (Postgres)
exists the API stores nothing; this module provides the base paths and the envelope
that every later REST ticket inherits. Where this app runs (its own container or the
connector process) waits on decision D7.
"""

from datetime import datetime
from typing import Callable

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel

from .auth import (
    KeyMetadataOverlay,
    issue_api_key,
    list_api_key_metadata,
    require_key,
    revoke_api_key,
)
from .chats import InMemoryChatRepository
from .errors import ApiError, ErrorCode, register_error_handlers
from .investigations import InMemoryInvestigationRepository
from .knowledge_files import InMemoryKnowledgeFileStore
from .mcp import build_mcp_tool_registry, handle_mcp_jsonrpc
from .postmortems import InMemoryPostmortemRepository, validate_web_request
from .sessions import SessionRepository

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


class CreatePostmortemRequest(BaseModel):
    description: str | None = None
    channel_url: str | None = None


class EditPostmortemRequest(BaseModel):
    instruction: str = ""


class FollowUpRequest(BaseModel):
    question: str | None = None
    asked_by: str | None = None


class StopInvestigationRequest(BaseModel):
    actor_id: str | None = None


class CreateChatRequest(BaseModel):
    owner_type: str = "me"
    title: str = ""
    origin: str = "web"


class CreateSessionRequest(BaseModel):
    input: str | None = None
    idempotency_key: str | None = None
    title: str | None = None
    time: dict | None = None
    thinking_mode: str | None = None
    follow_up_session_id: str | None = None


def create_app(
    events=None,
    *,
    auth_store=None,
    investigation_repo: InMemoryInvestigationRepository | None = None,
    knowledge_store: InMemoryKnowledgeFileStore | None = None,
    chat_repo: InMemoryChatRepository | None = None,
    session_repo: SessionRepository | None = None,
    session_agent_runner: Callable[[dict], object] | None = None,
    postmortem_repo: InMemoryPostmortemRepository | None = None,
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

        kb_store = knowledge_store or InMemoryKnowledgeFileStore()

        @app.get("/api/v1/knowledge/files")
        def list_knowledge_files(page: int = 1, per_page: int = 50, principal=Depends(kb_dep)):
            out = kb_store.list_files(org_id, page=page, per_page=per_page)
            out["actor_user_id"] = principal.user.id
            return out

        @app.get("/api/v1/knowledge/files/{file_path:path}/content")
        def download_knowledge_file(file_path: str, request: Request, principal=Depends(kb_dep)):
            rec = kb_store.get_content(org_id, file_path)
            if (request.headers.get("if-none-match") or "").strip() == rec.etag:
                return Response(status_code=304, headers={"ETag": rec.etag})
            basename = rec.path.rsplit("/", 1)[-1]
            return Response(
                content=rec.content,
                media_type=rec.content_type,
                headers={
                    "Content-Disposition": f'attachment; filename="{basename}"',
                    "Content-Length": str(rec.size_bytes),
                    "ETag": rec.etag,
                    "Cache-Control": "private, no-cache, must-revalidate",
                    "X-Content-Type-Options": "nosniff",
                },
            )

        @app.get("/api/v1/knowledge/files/{file_path:path}")
        def get_knowledge_file_metadata(file_path: str, principal=Depends(kb_dep)):
            return kb_store.get_metadata(org_id, file_path)

        @app.put("/api/v1/knowledge/files/{file_path:path}")
        async def put_knowledge_file(file_path: str, request: Request, principal=Depends(kb_dep)):
            cl_raw = request.headers.get("content-length")
            cl = int(cl_raw) if cl_raw and cl_raw.isdigit() else None
            body = await request.body()
            status_code, meta, etag = kb_store.put_file_conditional(
                org_id,
                file_path,
                body=body,
                content_type=request.headers.get("content-type"),
                content_encoding=request.headers.get("content-encoding"),
                content_length=cl,
                if_none_match=request.headers.get("if-none-match"),
                if_match=request.headers.get("if-match"),
                now=clock() if clock else None,
            )
            headers = {"ETag": etag}
            if status_code == 201:
                headers["Location"] = f"/api/v1/knowledge/files/{meta['path']}"
            return JSONResponse(meta, status_code=status_code, headers=headers)

        @app.delete("/api/v1/knowledge/files/{file_path:path}")
        def delete_knowledge_file(file_path: str, request: Request, principal=Depends(kb_dep)):
            kb_store.delete_file(org_id, file_path, if_match=request.headers.get("if-match"))
            return Response(status_code=204)

        def admit_investigation(target_org_id):
            store = getattr(auth_store, "db", None)
            if store is not None:
                from app.spend import org_limit_reached
                if org_limit_reached(store, target_org_id):
                    raise ApiError(ErrorCode.resource_exhausted, "Organization spend limit reached.")

        inv_repo = investigation_repo or InMemoryInvestigationRepository(admit_run=admit_investigation)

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
                start_time=request.query_params.get("from", startTime),
                end_time=request.query_params.get("to", endTime),
                label_filters=label_filters,
                cursor=cursor,
                limit=limit,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/investigations/{canvas_id}")
        def get_investigation(canvas_id: str, principal=Depends(rest_dep)):
            return inv_repo.get_investigation(org_id, canvas_id)

        pm_repo = postmortem_repo or InMemoryPostmortemRepository()

        @app.post("/api/v1/postmortems")
        def create_postmortem(body: CreatePostmortemRequest, principal=Depends(rest_dep)):
            validate_web_request(body.description, body.channel_url)
            return pm_repo.create(org_id, body.description or "", body.channel_url or "")

        @app.get("/api/v1/postmortems/{proposal_id}")
        def get_postmortem(proposal_id: str, principal=Depends(rest_dep)):
            return pm_repo.get(org_id, proposal_id)

        @app.post("/api/v1/postmortems/{proposal_id}/edit")
        def edit_postmortem(proposal_id: str, body: EditPostmortemRequest, principal=Depends(rest_dep)):
            return pm_repo.edit(org_id, proposal_id, body.instruction)

        @app.post("/api/v1/investigations/{canvas_id}/followups", status_code=201)
        def follow_up_investigation(canvas_id: str, body: FollowUpRequest, principal=Depends(rest_dep)):
            asked_by = body.asked_by or getattr(principal.user, "email", None) or principal.key_id
            return inv_repo.add_followup(
                org_id,
                canvas_id,
                question=body.question or "",
                asked_by=asked_by or "",
                now=clock() if clock else None,
            )

        @app.post("/api/v1/investigations/{canvas_id}/stop")
        def stop_investigation_api(canvas_id: str, body: StopInvestigationRequest = StopInvestigationRequest(), principal=Depends(rest_dep)):
            actor_id = body.actor_id or getattr(principal.user, "id", None) or principal.key_id
            return inv_repo.stop_investigation(
                org_id,
                canvas_id,
                actor_id=actor_id,
                now=clock() if clock else None,
            )

        chats = chat_repo or InMemoryChatRepository()

        @app.post("/api/v1/chats", status_code=201)
        def create_chat(body: CreateChatRequest, principal=Depends(rest_dep)):
            return chats.create_chat(
                org_id,
                owner_type=body.owner_type,
                owner_user_id=principal.user.id,
                title=body.title,
                origin=body.origin,
                now=clock() if clock else None,
            )

        @app.get("/api/v1/chats/shared/{share_token}")
        def get_shared_chat(share_token: str, principal=Depends(rest_dep)):
            return chats.get_by_share_token(org_id, share_token)

        @app.get("/api/v1/chats/{chat_id}")
        def get_chat(chat_id: str, principal=Depends(rest_dep)):
            return chats.get_chat(org_id, chat_id, actor_user_id=principal.user.id)

        @app.post("/api/v1/chats/{chat_id}/escalate")
        def escalate_chat(chat_id: str, principal=Depends(rest_dep)):
            return chats.escalate_chat(
                org_id,
                chat_id,
                actor_user_id=principal.user.id,
                investigation_repo=inv_repo,
                now=clock() if clock else None,
            )

        sess_repo = session_repo or SessionRepository()

        @app.post("/api/v1/sessions")
        def create_session(body: CreateSessionRequest, principal=Depends(rest_dep)):
            status_code, payload = sess_repo.create_or_continue(
                org_id,
                created_by_key_id=principal.key_id,
                input_text=body.input,
                idempotency_key=body.idempotency_key,
                title=body.title,
                time_window=body.time,
                thinking_mode=body.thinking_mode,
                follow_up_session_id=body.follow_up_session_id,
                agent_runner=session_agent_runner,
                now=clock() if clock else None,
            )
            return JSONResponse(payload, status_code=status_code)

        @app.get("/api/v1/sessions")
        def list_sessions(principal=Depends(rest_dep)):
            return {"items": sess_repo.list_sessions(org_id)}

        @app.get("/api/v1/sessions/{session_id}")
        def get_session(session_id: str, principal=Depends(rest_dep)):
            return sess_repo.get_session(org_id, session_id)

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
