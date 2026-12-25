"""Connection credential administration endpoints (M02-02 backend half)."""

import logging

from fastapi import APIRouter, Depends, Request

from api.errors import ApiError, ErrorCode
from secrets_store import SecretStoreError, redact

from ..authz import require
from ..store import User

log = logging.getLogger("cinipal.control")
router = APIRouter(prefix="/api/v1/connections")


@router.post("/{connection_id}/credentials/revoke")
def revoke_connection_credentials(connection_id: str, request: Request, user: User = Depends(require("connections.manage"))):
    """Irreversibly revoke every credential version of one connection.

    The response contains only counts and identifiers. Credential ciphertext is erased in
    the store and plaintext is never accepted, logged, or returned by this route.
    """
    store = getattr(request.app.state, "secret_store", None)
    if store is None:
        raise ApiError(ErrorCode.unavailable, "The credential store is not configured.")
    try:
        revoked_count = store.revoke_all(connection_id, org_id=user.org_id)
    except SecretStoreError as exc:
        log.error("credential revocation failed: %s", redact(exc))
        raise ApiError(ErrorCode.internal, "The credentials could not be revoked.") from None
    except Exception as exc:
        log.error("credential revocation failed: %s", redact(exc))
        raise ApiError(ErrorCode.internal, "The credentials could not be revoked.") from None
    log.info("connection credentials revoked: connection=%s count=%s by=%s", connection_id, revoked_count, user.id)
    return {"id": connection_id, "credentials_revoked": True, "revoked_count": revoked_count}
