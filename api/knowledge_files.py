"""Knowledge files REST validation, media/size guards, and paged repository (M11-13)."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from .errors import ApiError, ErrorCode

ALLOWED_ROOTS: tuple[str, ...] = ("user_generated", "skills")
MAX_PATH_BYTES = 900
MAX_SEGMENT_BYTES = 255
MAX_BODY_BYTES = 10_485_760  # 10 MiB

EXTENSION_CONTENT_TYPES: dict[str, tuple[str, ...]] = {
    ".md": ("text/markdown",),
    ".markdown": ("text/markdown",),
    ".txt": ("text/plain",),
    ".csv": ("text/csv",),
    ".tsv": ("text/tab-separated-values", "text/tsv"),
    ".json": ("application/json",),
    ".yaml": ("application/yaml", "application/x-yaml", "text/yaml"),
    ".yml": ("application/yaml", "application/x-yaml", "text/yaml"),
    ".pdf": ("application/pdf",),
}


def validate_knowledge_path(raw: str) -> str:
    """Validate a knowledge-file path under user_generated/ or skills/ (REQ-KNW-065..069)."""
    if not isinstance(raw, str) or not raw:
        raise ApiError(ErrorCode.invalid_argument, "Knowledge file path is required.")
    if raw.startswith("/") or raw.startswith("\\") or "\\" in raw:
        raise ApiError(ErrorCode.invalid_argument, "Path must be relative and must not contain backslashes.")
    for ch in raw:
        code = ord(ch)
        if code < 0x20 or code == 0x7F:
            raise ApiError(ErrorCode.invalid_argument, "Path must not contain control characters.")
    if len(raw.encode("utf-8")) > MAX_PATH_BYTES:
        raise ApiError(
            ErrorCode.invalid_argument,
            f"Path exceeds maximum length of {MAX_PATH_BYTES} UTF-8 bytes.",
        )

    segments = raw.split("/")
    if len(segments) < 2 or segments[0] not in ALLOWED_ROOTS:
        raise ApiError(
            ErrorCode.invalid_argument,
            "Path must be under 'user_generated/' or 'skills/'.",
        )
    for seg in segments:
        if not seg or seg in (".", ".."):
            raise ApiError(ErrorCode.invalid_argument, f"Invalid path segment: {seg!r}")
        if len(seg.encode("utf-8")) > MAX_SEGMENT_BYTES:
            raise ApiError(
                ErrorCode.invalid_argument,
                f"Path segment exceeds maximum length of {MAX_SEGMENT_BYTES} UTF-8 bytes.",
            )

    ext = _extract_extension(segments[-1])
    if ext not in EXTENSION_CONTENT_TYPES:
        raise ApiError(
            ErrorCode.invalid_argument,
            f"Unsupported file extension {ext or '(none)'!r}.",
        )
    return raw


def _extract_extension(filename: str) -> str:
    dot = filename.rfind(".")
    if dot <= 0:
        return ""
    return filename[dot:].lower()


def validate_media_and_size(
    path: str,
    *,
    content_type: str | None,
    content_encoding: str | None,
    content_length: int | None,
    body: bytes,
) -> str:
    """Validate Content-Encoding, Content-Type vs extension, and 10 MiB limit (REQ-KNW-069..072)."""
    enc = (content_encoding or "").strip().lower()
    if enc and enc != "identity":
        raise ApiError(
            ErrorCode.unsupported_media_type,
            f"Unsupported Content-Encoding: {content_encoding!r}; only identity is accepted.",
        )

    if content_length is not None and content_length > MAX_BODY_BYTES:
        raise ApiError(
            ErrorCode.payload_too_large,
            f"Body exceeds maximum size of {MAX_BODY_BYTES} bytes.",
        )
    if len(body) > MAX_BODY_BYTES:
        raise ApiError(
            ErrorCode.payload_too_large,
            f"Body exceeds maximum size of {MAX_BODY_BYTES} bytes.",
        )

    ext = _extract_extension(path.rsplit("/", 1)[-1])
    accepted = EXTENSION_CONTENT_TYPES.get(ext)
    if not accepted:
        raise ApiError(ErrorCode.invalid_argument, f"Unsupported file extension {ext!r}.")

    media = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if not media or media == "application/octet-stream":
        return accepted[0]
    if media not in accepted:
        raise ApiError(
            ErrorCode.unsupported_media_type,
            f"Content-Type {media!r} does not match extension {ext!r}.",
        )
    return media


@dataclass
class KnowledgeFileRecord:
    org_id: str
    path: str
    content_type: str
    size_bytes: int
    content: bytes
    updated_at: str
    sha256: str = ""

    def __post_init__(self) -> None:
        if not self.sha256:
            self.sha256 = hashlib.sha256(self.content).hexdigest()

    @property
    def etag(self) -> str:
        return f'"{self.sha256}"'

    def metadata(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "etag": self.etag,
            "updated_at": self.updated_at,
        }


class ConcurrentWriteConflictError(Exception):
    """Raised internally when a storage-level CAS conflict occurs."""


class InMemoryKnowledgeFileStore:
    """Org-scoped knowledge-file store restricted strictly to user_generated/ and skills/."""

    def __init__(self, *, conflict_hook: Callable[[str, int], None] | None = None) -> None:
        self._files: dict[tuple[str, str], KnowledgeFileRecord] = {}
        self._locks_guard = threading.Lock()
        self._path_locks: dict[tuple[str, str], threading.Lock] = {}
        self._conflict_hook = conflict_hook

    def _lock_for(self, org_id: str, path: str) -> threading.Lock:
        key = (org_id, path)
        with self._locks_guard:
            lock = self._path_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._path_locks[key] = lock
            return lock

    def put_file(
        self,
        org_id: str,
        raw_path: str,
        *,
        body: bytes,
        content_type: str | None = None,
        content_encoding: str | None = None,
        content_length: int | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        path = validate_knowledge_path(raw_path)
        stored_type = validate_media_and_size(
            path,
            content_type=content_type,
            content_encoding=content_encoding,
            content_length=content_length,
            body=body,
        )
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        rec = KnowledgeFileRecord(
            org_id=org_id,
            path=path,
            content_type=stored_type,
            size_bytes=len(body),
            content=bytes(body),
            updated_at=ts,
        )
        with self._lock_for(org_id, path):
            self._files[(org_id, path)] = rec
        return rec.metadata()

    def put_file_conditional(
        self,
        org_id: str,
        raw_path: str,
        *,
        body: bytes,
        content_type: str | None = None,
        content_encoding: str | None = None,
        content_length: int | None = None,
        if_none_match: str | None = None,
        if_match: str | None = None,
        now: datetime | None = None,
    ) -> tuple[int, dict[str, Any], str]:
        """Create (201, If-None-Match: *) or replace (200, If-Match: <etag>) with 1 retry -> 409 (REQ-KNW-073..079)."""
        path = validate_knowledge_path(raw_path)
        stored_type = validate_media_and_size(
            path,
            content_type=content_type,
            content_encoding=content_encoding,
            content_length=content_length,
            body=body,
        )
        inm = (if_none_match or "").strip()
        im = (if_match or "").strip()

        for attempt in range(2):
            try:
                with self._lock_for(org_id, path):
                    if self._conflict_hook is not None:
                        self._conflict_hook(path, attempt)
                    existing = self._files.get((org_id, path))
                    if existing is None:
                        if inm != "*":
                            raise ApiError(
                                ErrorCode.precondition_failed,
                                "Creating a new knowledge file requires 'If-None-Match: *'.",
                            )
                        status_code = 201
                    else:
                        if inm == "*":
                            raise ApiError(
                                ErrorCode.precondition_failed,
                                f"Knowledge file already exists: {path}",
                            )
                        if not im or im != existing.etag:
                            raise ApiError(
                                ErrorCode.precondition_failed,
                                "Replacing an existing knowledge file requires a matching 'If-Match' ETag.",
                            )
                        status_code = 200

                    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
                    rec = KnowledgeFileRecord(
                        org_id=org_id,
                        path=path,
                        content_type=stored_type,
                        size_bytes=len(body),
                        content=bytes(body),
                        updated_at=ts,
                    )
                    self._files[(org_id, path)] = rec
                    return status_code, rec.metadata(), rec.etag
            except ConcurrentWriteConflictError:
                if attempt == 0:
                    continue
                raise ApiError(
                    ErrorCode.conflict,
                    f"Concurrent write conflict on {path} persisted after retry.",
                ) from None
        raise ApiError(ErrorCode.conflict, f"Concurrent write conflict on {path}.")

    def get_metadata(self, org_id: str, raw_path: str) -> dict[str, Any]:
        path = validate_knowledge_path(raw_path)
        rec = self._files.get((org_id, path))
        if rec is None:
            raise ApiError(ErrorCode.not_found, f"Knowledge file not found: {path}")
        return rec.metadata()

    def get_content(self, org_id: str, raw_path: str) -> KnowledgeFileRecord:
        path = validate_knowledge_path(raw_path)
        rec = self._files.get((org_id, path))
        if rec is None:
            raise ApiError(ErrorCode.not_found, f"Knowledge file not found: {path}")
        return rec

    def delete_file(self, org_id: str, raw_path: str, *, if_match: str | None = None) -> dict[str, Any]:
        path = validate_knowledge_path(raw_path)
        im = (if_match or "").strip()
        with self._lock_for(org_id, path):
            existing = self._files.get((org_id, path))
            if existing is None:
                raise ApiError(ErrorCode.not_found, f"Knowledge file not found: {path}")
            if im and im != existing.etag:
                raise ApiError(
                    ErrorCode.precondition_failed,
                    "DELETE 'If-Match' ETag does not match current file.",
                )
            self._files.pop((org_id, path), None)
        return {"deleted": True, "path": path}

    def list_files(
        self,
        org_id: str,
        *,
        page: int = 1,
        per_page: int = 50,
    ) -> dict[str, Any]:
        if page < 1:
            raise ApiError(ErrorCode.invalid_argument, "'page' must be >= 1.")
        if per_page < 1 or per_page > 100:
            raise ApiError(ErrorCode.invalid_argument, "'per_page' must be between 1 and 100.")
        items = [
            rec.metadata()
            for (oid, _p), rec in sorted(self._files.items(), key=lambda kv: kv[0][1])
            if oid == org_id
        ]
        start = (page - 1) * per_page
        return {
            "files": items[start : start + per_page],
            "page": page,
            "per_page": per_page,
            "total": len(items),
        }
