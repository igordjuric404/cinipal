"""Per-run random values (nonces). The test chooses them; they reach the system only through the logs."""
import secrets


def token(prefix: str) -> str:
    """For example token("feed") -> "feed-7f3a9c"."""
    return f"{prefix}-{secrets.token_hex(3)}"
