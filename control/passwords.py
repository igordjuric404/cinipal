"""Argon2id password hashing for local sign-in (M04-02)."""

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_HASHER = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password against an Argon2id hash. Never raises on mismatch or malformed hash."""
    if not password_hash or not password:
        return False
    try:
        return bool(_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


# Verified against when an email is unknown or has no local password so response timing matches a wrong password.
DUMMY_PASSWORD_HASH: str = hash_password("cinipal-dummy-password-for-timing-parity")
