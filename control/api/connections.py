"""Connection credential management endpoints (M02-02)."""

import logging
import uuid

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from secrets_store.store import secret_repo_for_store

from ..authz import require
from ..store import User

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/connections")


@router.post("/{connection_id}/credentials/revoke")
def revoke_connection_credentials(
    connection_id: str,
    request: Request,
    user: User = Depends(require("connections.manage")),
):
    """Admin-only endpoint to revoke and zero every credential of a connection (REQ-DEP-100)."""
    try:
        normalized_id = str(uuid.UUID(connection_id))
    except ValueError:
        raise ApiError(ErrorCode.invalid_argument, "Invalid connection id.") from None

    secret_store = getattr(request.app.state, "secret_store", None)
    if secret_store is not None:
        revoked_count = secret_store.revoke_all(normalized_id, org=user.org_id)
    else:
        db = getattr(request.app.state.store, "db", None)
        repo = secret_repo_for_store(db)
        revoked_count = repo.revoke_all(normalized_id, org_id=user.org_id)

    log.info(
        "connection credentials revoked via API: connection=%s org=%s by=%s count=%d",
        normalized_id,
        user.org_id,
        user.id,
        revoked_count,
    )
    return {
        "connection_id": normalized_id,
        "status": "credentials_revoked",
        "revoked_count": revoked_count,
    }
