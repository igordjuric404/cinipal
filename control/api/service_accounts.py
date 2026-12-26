"""Management endpoints for organization service accounts and keys."""

from dataclasses import asdict
from typing import Annotated, TypeVar
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints

from api.errors import ApiError, ErrorCode

from ..auth import SERVICE_ACCOUNT_PATH
from ..authz import require
from ..service_account_store import ServiceAccount, ServiceAccountKey
from ..store import User

router = APIRouter(prefix=SERVICE_ACCOUNT_PATH)
Admin = Annotated[User, Depends(require("service_accounts.manage"))]
T = TypeVar("T")


class CreateAccountRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _account_or_404(row: T | None) -> T:
    if row is None:
        raise ApiError(ErrorCode.not_found, "This service account does not exist.")
    return row


def _key_or_404(row: ServiceAccountKey | None) -> ServiceAccountKey:
    if row is None:
        raise ApiError(ErrorCode.not_found, "This service-account key does not exist.")
    return row


def _key_metadata(row: ServiceAccountKey) -> dict:
    return {
        "id": row.id,
        "service_account_id": row.service_account_id,
        "prefix": row.prefix,
        "status": row.status,
        "created_at": row.created_at,
        "revoked_at": row.revoked_at,
    }


@router.post("", status_code=201)
def create_account(body: CreateAccountRequest, request: Request, user: Admin):
    store = request.app.state.store.service_accounts
    row = ServiceAccount(str(uuid4()), user.org_id, body.name, request.app.state.sessions.clock())
    return asdict(store.add_account(row))


@router.get("")
def list_accounts(request: Request, user: Admin):
    rows = request.app.state.store.service_accounts.list_accounts(user.org_id)
    return {"items": [asdict(row) for row in rows], "next_cursor": None}


@router.get("/{id}")
def get_account(id: UUID, request: Request, user: Admin):
    return asdict(_account_or_404(request.app.state.store.service_accounts.get_account(user.org_id, str(id))))


@router.post("/{id}/keys", status_code=201)
def create_key(id: UUID, request: Request, user: Admin):
    auth = request.app.state.service_account_auth
    if user.org_id != auth.org_id:
        raise ApiError(ErrorCode.not_found, "This service account does not exist.")
    row, raw = _account_or_404(auth.issue_key(str(id), request.app.state.sessions.clock()))
    return {**_key_metadata(row), "plain_key": raw}


@router.get("/{id}/keys")
def list_keys(id: UUID, request: Request, user: Admin):
    store = request.app.state.store.service_accounts
    _account_or_404(store.get_account(user.org_id, str(id)))
    return {"items": [_key_metadata(row) for row in store.list_keys(user.org_id, str(id))], "next_cursor": None}


@router.get("/{id}/keys/{key_id}")
def get_key(id: UUID, key_id: UUID, request: Request, user: Admin):
    row = request.app.state.store.service_accounts.get_key(user.org_id, str(id), str(key_id))
    return _key_metadata(_key_or_404(row))


@router.post("/{id}/keys/{key_id}/revoke")
def revoke_key(id: UUID, key_id: UUID, request: Request, user: Admin):
    row = request.app.state.store.service_accounts.revoke_key(
        user.org_id, str(id), str(key_id), request.app.state.sessions.clock(),
    )
    return _key_metadata(_key_or_404(row))


def _set_disabled(id: UUID, request: Request, user: User, disabled: bool):
    row = request.app.state.store.service_accounts.set_disabled(
        user.org_id, str(id), disabled, request.app.state.sessions.clock(),
    )
    return asdict(_account_or_404(row))


@router.post("/{id}/disable")
def disable_account(id: UUID, request: Request, user: Admin):
    return _set_disabled(id, request, user, True)


@router.post("/{id}/enable")
def enable_account(id: UUID, request: Request, user: Admin):
    return _set_disabled(id, request, user, False)
