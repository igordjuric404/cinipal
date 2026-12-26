"""Per-turn signed tokens bound to (org_id, investigation_id) for the tool server (M02-05).

Tokens are HMAC-SHA256 signed compact strings. A token from one investigation is never
accepted for another investigation, and verification never falls back to a Slack channel.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass

DEFAULT_TOKEN_TTL_S = 600
DEV_FALLBACK_SECRET = "cinipal-dev-tool-token-secret"


class TokenError(PermissionError):
    """Raised when a per-turn tool server token is missing, invalid, expired, revoked, or mismatched."""


@dataclass(frozen=True)
class TurnTokenClaims:
    org_id: str
    investigation_id: str
    turn: str
    jti: str
    iat: int
    exp: int
    turn_id: str | None = None
    action_id: str | None = None
    issued_at_ms: int | None = None


def token_secret_from_env() -> str:
    return (os.environ.get("TOOLS_TOKEN_SECRET") or "").strip() or DEV_FALLBACK_SECRET


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(payload_b64: str, secret: str | bytes) -> str:
    key = secret.encode("utf-8") if isinstance(secret, str) else bytes(secret)
    mac = hmac.new(key, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(mac)


def mint_turn_token(
    org_id: str,
    investigation_id: str,
    *,
    secret: str | bytes | None = None,
    ttl_s: int = DEFAULT_TOKEN_TTL_S,
    turn: str = "",
    turn_id: str | None = None,
    action_id: str | None = None,
    now: float | None = None,
) -> str:
    """Create a per-turn bearer token bound to a single org and M01 investigation ID."""
    clean_org = str(org_id or "").strip()
    clean_inv = str(investigation_id or "").strip()
    if not clean_org:
        raise ValueError("mint_turn_token requires a non-empty org_id")
    if not clean_inv:
        raise ValueError("mint_turn_token requires a non-empty investigation_id")
    if ttl_s <= 0:
        raise ValueError("ttl_s must be positive")
    issued_at_ms = int((time.time() if now is None else now) * 1000)
    issued = issued_at_ms // 1000
    payload = {
        "org_id": clean_org,
        "investigation_id": clean_inv,
        "turn": str(turn or ""),
        "turn_id": turn_id,
        "action_id": action_id,
        "jti": str(uuid.uuid4()),
        "iat": issued,
        "iat_ms": issued_at_ms,
        "exp": issued + int(ttl_s),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload_b64 = _b64url_encode(raw)
    sig_b64 = _sign(payload_b64, token_secret_from_env() if secret is None else secret)
    return f"ct1.{payload_b64}.{sig_b64}"


def verify_turn_token(
    token: str | None,
    *,
    secret: str | bytes | None = None,
    expected_org_id: str | None = None,
    expected_investigation_id: str | None = None,
    revoked_investigations: set[str] | frozenset[str] | None = None,
    revoked_jtis: set[str] | frozenset[str] | None = None,
    now: float | None = None,
) -> TurnTokenClaims:
    """Verify signature, expiry, revocation, and optional org/investigation binding."""
    raw = str(token or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw:
        raise TokenError("missing per-turn tool server token")
    parts = raw.split(".")
    if len(parts) != 3 or parts[0] != "ct1":
        raise TokenError("malformed per-turn tool server token")
    _, payload_b64, sig_b64 = parts
    expected_sig = _sign(payload_b64, token_secret_from_env() if secret is None else secret)
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise TokenError("invalid per-turn tool server token signature")
    try:
        data = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise TokenError("corrupt per-turn tool server token payload") from exc
    if not isinstance(data, dict):
        raise TokenError("corrupt per-turn tool server token payload")

    org_id = str(data.get("org_id") or "").strip()
    investigation_id = str(data.get("investigation_id") or "").strip()
    jti = str(data.get("jti") or "").strip()
    if not org_id or not investigation_id or not jti:
        raise TokenError("per-turn token missing org_id, investigation_id, or jti")
    try:
        iat = int(data["iat"])
        exp = int(data["exp"])
        issued_at_ms = int(data.get("iat_ms", iat * 1000))
        if issued_at_ms // 1000 != iat:
            raise ValueError("inconsistent issue time")
    except (KeyError, TypeError, ValueError) as exc:
        raise TokenError("per-turn token missing valid timestamps") from exc

    current = int(time.time() if now is None else now)
    if current > exp:
        raise TokenError("per-turn tool server token expired")
    if revoked_jtis and jti in revoked_jtis:
        raise TokenError("per-turn tool server token has been revoked")
    if revoked_investigations and investigation_id in revoked_investigations:
        raise TokenError("investigation has been cancelled")
    if expected_org_id is not None and org_id != str(expected_org_id).strip():
        raise TokenError("token org_id does not match requested org")
    if expected_investigation_id is not None and investigation_id != str(expected_investigation_id).strip():
        raise TokenError("token investigation_id does not match requested investigation")

    return TurnTokenClaims(
        org_id=org_id,
        investigation_id=investigation_id,
        turn=str(data.get("turn") or ""),
        jti=jti,
        iat=iat,
        exp=exp,
        turn_id=str(data.get("turn_id") or jti),
        action_id=str(data["action_id"]) if data.get("action_id") else None,
        issued_at_ms=issued_at_ms,
    )


class TokenRevocationList:
    """Thread-safe in-memory revocation registry for cancelled investigations and tokens."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._investigations: set[str] = set()
        self._jtis: set[str] = set()

    def revoke_investigation(self, investigation_id: str) -> None:
        with self._lock:
            self._investigations.add(str(investigation_id))

    def restore_investigation(self, investigation_id: str) -> None:
        with self._lock:
            self._investigations.discard(str(investigation_id))

    def revoke_jti(self, jti: str) -> None:
        with self._lock:
            self._jtis.add(str(jti))

    def is_investigation_revoked(self, investigation_id: str) -> bool:
        with self._lock:
            return str(investigation_id) in self._investigations

    def snapshot(self) -> tuple[frozenset[str], frozenset[str]]:
        with self._lock:
            return frozenset(self._investigations), frozenset(self._jtis)
