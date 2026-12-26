"""Knowledge Bank web routes for wiki, memories, uploads, skills and feedback (M10-16)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from api.errors import ApiError, ErrorCode
from app.store.feedback import FeedbackValidationError

from ..authz import require
from ..knowledge_bank import (
    InvalidProposalTransitionError,
    ProposalError,
    decide_memory,
    download_memory,
    get_wiki_document,
    knowledge_store,
    list_feedback,
    list_kind_documents,
    list_memories,
    list_wiki_documents,
    skills_payload,
)
from ..store import User

router = APIRouter()


def _store(request: Request):
    return knowledge_store(request.app.state.audit_store or request.app.state.store)


def _org(request: Request, user: User) -> str:
    org_id = request.app.state.org_id
    if user.org_id != org_id:
        raise ApiError(ErrorCode.permission_denied, "You do not have access to this.")
    return org_id


@router.get("/api/v1/knowledge/wiki")
@router.get("/api/v1/knowledge/pages")
def get_wiki(request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    org_id = _org(request, user)
    return {"items": list_wiki_documents(_store(request), org_id), "next_cursor": None}


@router.get("/api/v1/knowledge/wiki/{doc_id:path}")
@router.get("/api/v1/knowledge/pages/{doc_id:path}")
def get_wiki_doc(doc_id: str, request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    org_id = _org(request, user)
    row = get_wiki_document(_store(request), org_id, doc_id)
    if row is None:
        raise ApiError(ErrorCode.not_found, "This wiki page does not exist.")
    return row


@router.get("/api/v1/knowledge/memories")
def get_memories(request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    org_id = _org(request, user)
    return {"items": list_memories(_store(request), org_id), "next_cursor": None}


@router.get("/api/v1/knowledge/memories/{proposal_id}/download")
def get_memory_download(
    proposal_id: str, request: Request, user: User = Depends(require("knowledge.read")),
) -> Response:
    org_id = _org(request, user)
    try:
        filename, body = download_memory(_store(request), org_id, proposal_id)
    except KeyError as exc:
        raise ApiError(ErrorCode.not_found, "This memory does not exist.") from exc
    return Response(
        content=body.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


def _decide(proposal_id: str, action: str, request: Request, user: User) -> dict:
    org_id = _org(request, user)
    try:
        return decide_memory(
            _store(request),
            org_id,
            proposal_id,
            action,
            actor_id=user.id,
            actor_role=user.role or "",
        )
    except PermissionError as exc:
        raise ApiError(ErrorCode.permission_denied, str(exc)) from exc
    except KeyError as exc:
        raise ApiError(ErrorCode.not_found, "This memory does not exist.") from exc
    except InvalidProposalTransitionError as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from exc
    except ProposalError as exc:
        raise ApiError(ErrorCode.conflict, str(exc)) from exc


@router.post("/api/v1/knowledge/memories/{proposal_id}/approve")
def approve_memory(
    proposal_id: str, request: Request, user: User = Depends(require("knowledge.write")),
) -> dict:
    return _decide(proposal_id, "approve", request, user)


@router.post("/api/v1/knowledge/memories/{proposal_id}/reject")
def reject_memory(
    proposal_id: str, request: Request, user: User = Depends(require("knowledge.write")),
) -> dict:
    return _decide(proposal_id, "reject", request, user)


@router.get("/api/v1/knowledge/uploads")
def get_uploads(request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    org_id = _org(request, user)
    return {"items": list_kind_documents(_store(request), org_id, "upload"), "next_cursor": None}


@router.get("/api/v1/knowledge/skills")
def get_skills(request: Request, user: User = Depends(require("knowledge.read"))) -> dict:
    org_id = _org(request, user)
    return skills_payload(_store(request), org_id)


@router.get("/api/v1/analytics/feedback")
def get_feedback_view(
    request: Request,
    direction: str | None = None,
    user: User = Depends(require("analytics.read")),
) -> dict:
    org_id = _org(request, user)
    try:
        items = list_feedback(_store(request), org_id, direction=direction)
    except FeedbackValidationError as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    return {"items": items, "next_cursor": None}
