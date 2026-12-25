"""Encrypted-column serialization on top of common.crypto's one envelope implementation."""

import copy

from common.crypto import (
    decrypt_json_value,
    decrypt_text_value,
    encrypt_json_value,
    encrypt_text_value,
)


def cipher_for(store):
    """The store cipher, or None for a plain in-memory fake. Postgres stores always configure one lazily."""
    get_cipher = getattr(store, "encryption_cipher", None)
    return get_cipher() if get_cipher is not None else getattr(store, "cipher", None)


def encrypt_json_field(store, org_id: str, purpose: str, record_id: str, value):
    cipher = cipher_for(store)
    if cipher is None:
        return copy.deepcopy(value)
    return encrypt_json_value(cipher, org_id, purpose, record_id, value)


def decrypt_json_field(store, org_id: str, purpose: str, value, *, expected_record_id: str | None = None):
    cipher = cipher_for(store)
    if cipher is None:
        return copy.deepcopy(value)
    return decrypt_json_value(cipher, org_id, purpose, value, expected_record_id=expected_record_id)


def encrypt_text_field(store, org_id: str, purpose: str, record_id: str, value: str) -> str:
    cipher = cipher_for(store)
    if cipher is None:
        return str(value or "")
    return encrypt_text_value(cipher, org_id, purpose, record_id, str(value or ""))


def decrypt_text_field(store, org_id: str, purpose: str, value, *, expected_record_id: str | None = None) -> str:
    cipher = cipher_for(store)
    if cipher is None:
        return "" if value is None else str(value)
    return decrypt_text_value(cipher, org_id, purpose, value, expected_record_id=expected_record_id)
