"""Redaction helpers for secret-store error text and logs (M02-02)."""

from __future__ import annotations

import base64
import re
from collections.abc import Iterable

_FALLBACK_TOKEN_RE = re.compile(
    r"(xox[abpre]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+|sk-ant-[A-Za-z0-9_-]+"
    r"|sk-proj-[A-Za-z0-9_-]+|sk-svcacct-[A-Za-z0-9_-]+|sk-[A-Za-z0-9]{20,}"
    r"|key_[A-Za-z0-9_-]{16,}|crsr_[A-Za-z0-9_-]{16,}"
    r"|eyJ[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,})"
)

try:
    from app.messages import redact as _base_redact
except Exception:  # pragma: no cover - fallback when connector/ is not on sys.path
    def _base_redact(text: str) -> str:
        return _FALLBACK_TOKEN_RE.sub("[redacted]", str(text))


def _secret_variants(secret: bytes | str) -> list[str]:
    if isinstance(secret, (bytes, bytearray)):
        raw = bytes(secret)
        text = raw.decode("utf-8", errors="ignore")
    else:
        text = str(secret)
        raw = text.encode("utf-8")
    variants: list[str] = []
    if text:
        variants.append(text)
        if len(text) >= 4:
            variants.append(text[::-1])
    if raw:
        variants.append(raw.hex())
        variants.append(raw.hex().upper())
        b64 = base64.b64encode(raw).decode("ascii")
        b64u = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        variants.extend([b64, b64u])
        variants.append(repr(raw))
    return [v for v in variants if v]


def redact_text(text: str, extra_secrets: Iterable[bytes | str] = ()) -> str:
    """Redact known token patterns and any supplied secret values from error text."""
    out = _base_redact(str(text))
    for secret in extra_secrets:
        for variant in _secret_variants(secret):
            if variant in out:
                out = out.replace(variant, "[redacted]")
    return out
