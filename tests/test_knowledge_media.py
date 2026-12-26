"""Unit tests for M11-13 extension/Content-Type matrix, octet-stream inference, encoding, and 10 MiB limit."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.errors import ApiError, ErrorCode  # noqa: E402
from api.knowledge_files import (  # noqa: E402
    MAX_BODY_BYTES,
    InMemoryKnowledgeFileStore,
    validate_media_and_size,
)

ORG_ID = "00000000-0000-0000-0000-000000000001"


def test_octet_stream_infers_stored_type_and_rejects_mismatch_or_non_identity_encoding():
    store = InMemoryKnowledgeFileStore()
    meta = store.put_file(
        ORG_ID,
        "user_generated/guide.md",
        body=b"# Guide\n",
        content_type="application/octet-stream",
    )
    assert meta["content_type"] == "text/markdown"

    # Mismatched Content-Type -> 415 unsupported_media_type.
    with pytest.raises(ApiError) as exc:
        validate_media_and_size(
            "user_generated/guide.md",
            content_type="application/json",
            content_encoding=None,
            content_length=8,
            body=b"# Guide\n",
        )
    assert exc.value.code == ErrorCode.unsupported_media_type

    # Non-identity Content-Encoding -> 415 unsupported_media_type.
    with pytest.raises(ApiError) as exc2:
        validate_media_and_size(
            "user_generated/guide.md",
            content_type="text/markdown",
            content_encoding="gzip",
            content_length=8,
            body=b"# Guide\n",
        )
    assert exc2.value.code == ErrorCode.unsupported_media_type


def test_body_size_exact_10_mib_boundary():
    store = InMemoryKnowledgeFileStore()
    ok = store.put_file(
        ORG_ID,
        "user_generated/exact.txt",
        body=b"x" * MAX_BODY_BYTES,
        content_type="text/plain",
        content_length=MAX_BODY_BYTES,
    )
    assert ok["size_bytes"] == MAX_BODY_BYTES

    with pytest.raises(ApiError) as exc:
        store.put_file(
            ORG_ID,
            "user_generated/too_big.txt",
            body=b"x" * (MAX_BODY_BYTES + 1),
            content_type="text/plain",
            content_length=MAX_BODY_BYTES + 1,
        )
    assert exc.value.code == ErrorCode.payload_too_large
    # File was not written.
    with pytest.raises(ApiError) as not_found:
        store.get_metadata(ORG_ID, "user_generated/too_big.txt")
    assert not_found.value.code == ErrorCode.not_found
