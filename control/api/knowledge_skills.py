"""Skills page API: list, editor save, template import, GitHub import (M10-17)."""

from __future__ import annotations

import json
from collections import Counter

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from api.errors import ApiError, ErrorCode
from app.skill_git_import import import_github_directory
from app.skills import DESCRIPTION_MAX, SkillConflict, SkillInvalid, SkillStore, SkillTooLarge, folder_path
from app.store import events as store_events
from app.store import knowledge
from control.connectors.github_readonly import GitHubReadOnlyConnector

from ..authz import require
from ..store import User

router = APIRouter(prefix="/api/v1/knowledge/skills", tags=["knowledge-skills"])

SOURCE_LABELS = {"template": "template", "github": "github"}


class NewSkill(BaseModel):
    name: str | None = None
    description: str | None = None
    body: str | None = None
    skill_md: str | None = None


class GitHubImport(BaseModel):
    repo: str = Field(min_length=1)
    directory: str = ""


def skill_store(request: Request) -> SkillStore:
    store = request.app.state.audit_store
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The skill store is not available.")
    return SkillStore(store, request.app.state.org_id)


def assemble_skill_md(name: str, description: str, body: str) -> bytes:
    """Build a SKILL.md from the editor fields. Description is a JSON string, which YAML accepts."""
    header = f"---\nname: {name}\ndescription: {json.dumps(description)}\n---\n\n"
    text = body if body.endswith("\n") or body == "" else f"{body}\n"
    return (header + text.lstrip("\n")).encode()


def ui_source(document_source: str | None) -> str:
    return SOURCE_LABELS.get(document_source or "", "custom")


def invocation_counts(store, org_id: str) -> Counter:
    """Count `skill_invoked` rows per skill name."""
    crypto = getattr(store, "crypto", None)
    counts: Counter = Counter()
    try:
        rows = store_events.list_events(store, org_id, event_type="skill_invoked", crypto=crypto)
    except Exception:
        return counts
    for row in rows:
        name = (row.get("data") or {}).get("skill_name")
        if isinstance(name, str) and name:
            counts[name] += 1
    return counts


def github_connection(request: Request):
    store = getattr(request.app.state, "connection_store", None)
    if store is None:
        return None
    org_id = request.app.state.org_id
    for connection in store.list_connections(org_id):
        if connection.plugin == "github" and connection.status != "credentials_revoked":
            return connection
    return None


def github_client(request: Request):
    injected = getattr(request.app.state, "skill_github", None)
    if injected is not None:
        return injected
    connection = github_connection(request)
    if connection is None:
        return None
    secret_store = getattr(request.app.state, "secret_store", None)
    if secret_store is None:
        raise ApiError(ErrorCode.unavailable, "The GitHub credential store is not available.")
    record = secret_store.active_secret(connection.id, "read", org=request.app.state.org_id)
    if record is None:
        raise ApiError(ErrorCode.unavailable, "The GitHub connection has no read credential.")
    token = secret_store.get_for_use(record.id, "tool_server", org_id=request.app.state.org_id).decode()
    return GitHubReadOnlyConnector(dict(connection.config), secret_provider=lambda _: token)


def skill_item(skills: SkillStore, row: dict, counts: Counter) -> dict:
    document = knowledge.get_document(skills.store, skills.org_id, folder_path(row["name"]))
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "source": ui_source(document["source"] if document else None),
        "last_used_at": row.get("last_used_at"),
        "invocations": counts[row["name"]],
        "body": row["body"],
        "updated_at": row.get("updated_at"),
    }


def raise_skill_error(exc: Exception) -> None:
    if isinstance(exc, SkillTooLarge):
        raise ApiError(ErrorCode.payload_too_large, str(exc)) from exc
    if isinstance(exc, SkillInvalid):
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    if isinstance(exc, SkillConflict):
        raise ApiError(ErrorCode.conflict, str(exc)) from exc
    raise exc


def saved_item(request: Request, row: dict) -> dict:
    skills = skill_store(request)
    counts = invocation_counts(skills.store, skills.org_id)
    stored = skills.get(row["name"]) or row
    return skill_item(skills, stored, counts)


@router.get("")
def list_skills(request: Request, _user: User = Depends(require("knowledge.read"))) -> dict:
    skills = skill_store(request)
    counts = invocation_counts(skills.store, skills.org_id)
    items = [skill_item(skills, row, counts) for row in skills.list_published_rows()]
    github = github_client_available(request)
    return {
        "skills": items,
        "templates": skills.list_templates(),
        "github_connected": github,
        "description_max": DESCRIPTION_MAX,
    }


def github_client_available(request: Request) -> bool:
    if getattr(request.app.state, "skill_github", None) is not None:
        return True
    return github_connection(request) is not None


@router.get("/{name}")
def get_skill(name: str, request: Request, _user: User = Depends(require("knowledge.read"))) -> dict:
    skills = skill_store(request)
    row = skills.get(name)
    if row is None:
        raise ApiError(ErrorCode.not_found, "skill not found")
    counts = invocation_counts(skills.store, skills.org_id)
    item = skill_item(skills, row, counts)
    document = knowledge.get_document(skills.store, skills.org_id, folder_path(name))
    body = knowledge.get_document_body(skills.store, skills.org_id, folder_path(name)) if document else None
    item["skill_md"] = body
    return item


@router.post("", status_code=201)
def create_skill(payload: NewSkill, request: Request, user: User = Depends(require("knowledge.write"))) -> dict:
    skills = skill_store(request)
    try:
        if payload.skill_md:
            data = payload.skill_md.encode()
        else:
            if not payload.name or payload.description is None or payload.body is None:
                raise SkillInvalid("name, description and body are required")
            data = assemble_skill_md(payload.name, payload.description, payload.body)
        row = skills.create(data, created_by=user.id, source="skill")
    except (SkillInvalid, SkillConflict, SkillTooLarge) as exc:
        raise_skill_error(exc)
    return saved_item(request, row)


@router.post("/templates/{name}", status_code=201)
def import_template(name: str, request: Request, user: User = Depends(require("knowledge.write"))) -> dict:
    skills = skill_store(request)
    try:
        row = skills.create_from_template(name, created_by=user.id)
    except (SkillInvalid, SkillConflict, SkillTooLarge) as exc:
        raise_skill_error(exc)
    return saved_item(request, row)


@router.post("/import", status_code=201)
def import_from_github(payload: GitHubImport, request: Request,
                       user: User = Depends(require("knowledge.write"))) -> dict:
    github = github_client(request)
    if github is None:
        raise ApiError(ErrorCode.invalid_argument, "Connect GitHub before importing a skill directory.")
    skills = skill_store(request)
    try:
        result = import_github_directory(
            skills, github, payload.repo, payload.directory, created_by=user.id,
        )
    except (SkillInvalid, SkillConflict, SkillTooLarge) as exc:
        raise_skill_error(exc)
    except Exception as exc:
        raise ApiError(ErrorCode.invalid_argument, str(exc)) from exc
    counts = invocation_counts(skills.store, skills.org_id)
    imported = []
    for row in result["skills"]:
        stored = skills.get(row["name"]) or row
        imported.append(skill_item(skills, stored, counts))
    return {"skills": imported, "runbooks": result["runbooks"], "skipped": result["skipped"]}
