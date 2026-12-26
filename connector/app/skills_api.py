"""Internal HTTP routes for skills, until the public API (M11) has them.

Agent containers can reach the connector port, so every route needs SKILLS_API_KEY.
"""

import hmac
import os

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.errors import ApiError, ErrorCode, error_response

from .skills import ENTRY_FILE, FILE_MAX_BYTES, SkillConflict, SkillInvalid, SkillStore, SkillTooLarge

CREATED_BY = "skills-api"


def _authorize(request: Request) -> None:
    expected = os.environ.get("SKILLS_API_KEY", "").strip()
    if not expected:
        raise ApiError(ErrorCode.not_found, "not found")
    given = request.headers.get("Authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {expected}".encode()):
        raise ApiError(ErrorCode.unauthenticated, "a valid bearer key is required")


async def _read_body(request: Request) -> bytes:
    """The request body, given up as soon as it passes the limit."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > FILE_MAX_BYTES:
            raise SkillTooLarge(f"a skill file may be at most {FILE_MAX_BYTES} bytes")
    return bytes(data)


def skills_router(skills: SkillStore) -> APIRouter:
    router = APIRouter()

    async def answer(request: Request, call, status: int = 200):
        try:
            _authorize(request)
            data = await _read_body(request) if request.method in ("POST", "PUT") else b""
            result = await run_in_threadpool(call, data)
        except ApiError as exc:
            return error_response(exc.status, exc.code, exc.message)
        except SkillTooLarge as exc:
            return error_response(413, ErrorCode.payload_too_large, str(exc))
        except SkillInvalid as exc:
            return error_response(400, ErrorCode.invalid_argument, str(exc))
        except SkillConflict as exc:
            return error_response(409, ErrorCode.conflict, str(exc))
        return JSONResponse(result, status_code=status)

    @router.get("/skills")
    async def list_skills(request: Request):
        return await answer(request, lambda _: {
            "skills": [{"name": name, "description": description} for name, description in skills.discovery()]})

    @router.get("/slack/skill-commands")
    async def list_skill_commands(request: Request):
        return await answer(request, lambda _: {
            "skills": [{"name": name, "description": description}
                       for name, description in skills.published_commands()]})

    @router.get("/skill-templates")
    async def list_templates(request: Request):
        return await answer(request, lambda _: {"templates": skills.list_templates()})

    @router.post("/skill-templates/{name}")
    async def create_from_template(name: str, request: Request):
        return await answer(request, lambda _: skills.create_from_template(name, CREATED_BY), 201)

    @router.get("/skills/{name}")
    async def get_skill(name: str, request: Request):
        def call(_):
            row = skills.get(name)
            if row is None:
                raise ApiError(ErrorCode.not_found, "skill not found")
            return row
        return await answer(request, call)

    @router.post("/skills")
    async def create_skill(request: Request):
        return await answer(request, lambda data: skills.create(data, created_by=CREATED_BY), 201)

    @router.put("/skills/{name}/{path:path}")
    async def put_skill_file(name: str, path: str, request: Request):
        if path == ENTRY_FILE:
            return await answer(request, lambda data: skills.create(data, name, CREATED_BY), 201)
        return await answer(request, lambda data: skills.add_file(name, path, data, CREATED_BY))

    return router
