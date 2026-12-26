"""Shared redaction for alert intake, reads, and retention."""

from typing import Any

from .audit_redact import is_sensitive_header, redact_secrets

_SENSITIVE_RAW_KEY_SUBSTRINGS = ("token", "secret", "password", "passwd", "api_key", "apikey", "credential")


def _is_sensitive_raw_key(key: str) -> bool:
    if is_sensitive_header(key):
        return True
    low = key.strip().lower()
    return any(sub in low for sub in _SENSITIVE_RAW_KEY_SUBSTRINGS)


def redact_raw_payload(value: Any) -> Any:
    """Recursively redact secrets from a raw alert payload prior to database storage."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k).replace("\x00", "")
            if _is_sensitive_raw_key(key):
                out[key] = "[redacted]"
            else:
                out[key] = redact_raw_payload(v)
        return out
    if isinstance(value, list):
        return [redact_raw_payload(item) for item in value]
    if isinstance(value, str):
        return redact_secrets(value.replace("\x00", ""))
    return value


PUBLIC_LABELS = frozenset({"alertname", "service", "severity", "environment", "team", "namespace", "region", "cluster"})


def public_alert_labels(labels: dict) -> dict:
    return redact_raw_payload({key: value for key, value in labels.items() if key in PUBLIC_LABELS})
