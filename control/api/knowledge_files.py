"""Durable knowledge-file HTTP contract for the public API."""

import hashlib
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response

from api.errors import ApiError, ErrorCode
from api.knowledge_files import MAX_BODY_BYTES, validate_knowledge_path, validate_media_and_size

from ..authz import require
from ..store import User

BASE = "/api/v1/knowledge/files"
PURPOSE = "knowledge_api_files.content"
router = APIRouter(prefix=BASE)
COLUMNS = "org_id, path, id, content_type, bytes, etag, updated_at"


def _store(request):
    store = request.app.state.store.db
    if store.is_memory:
        raise ApiError(ErrorCode.unavailable, "Knowledge-file storage is unavailable.")
    return store


def _metadata(row):
    return {**row, "size_bytes": row["bytes"], "content_url": f"{BASE}/{quote(row['path'])}/content"}


def _lookup(conn, org_id, path, *, include_content=False):
    cols = COLUMNS + ", content, key_id" if include_content else COLUMNS
    row = conn.execute(f"SELECT {cols} FROM knowledge_api_files WHERE org_id = %s AND path = %s",
                       (org_id, path)).fetchone()
    if row is None:
        raise ApiError(ErrorCode.not_found, "Knowledge file not found.")
    return row


@router.get("")
def list_files(request: Request, page: int = 1, per_page: int = 50,
               user: User = Depends(require("knowledge.read"))):
    if not 1 <= page <= 100_000 or not 1 <= per_page <= 100:
        raise ApiError(ErrorCode.invalid_argument, "Give a valid page and a page size from 1 to 100.")
    with _store(request).connection() as conn:
        total = conn.execute("SELECT count(*) AS total FROM knowledge_api_files WHERE org_id = %s",
                             (user.org_id,)).fetchone()["total"]
        rows = conn.execute(
            f"SELECT {COLUMNS} FROM knowledge_api_files WHERE org_id = %s ORDER BY path LIMIT %s OFFSET %s",
            (user.org_id, per_page, (page - 1) * per_page),
        ).fetchall()
    return {"items": [_metadata(row) for row in rows], "page": page, "per_page": per_page, "total": total}


@router.get("/{path:path}/content")
def download_file(path: str, request: Request, user: User = Depends(require("knowledge.read"))):
    path = validate_knowledge_path(path)
    store = _store(request)
    with store.connection() as conn:
        row = _lookup(conn, user.org_id, path, include_content=True)
    headers = {"ETag": row["etag"], "Cache-Control": "private, no-cache, must-revalidate",
               "X-Content-Type-Options": "nosniff"}
    if request.headers.get("if-none-match") == row["etag"]:
        return Response(status_code=304, headers=headers)
    content = bytes(row["content"])
    if row["key_id"]:
        content = store.crypto.decrypt(user.org_id, PURPOSE, str(row["id"]), content)
    headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(path.rsplit("/", 1)[-1], safe="")
    return Response(content, media_type=row["content_type"], headers=headers)


@router.get("/{path:path}")
def get_file(path: str, request: Request, response: Response, user: User = Depends(require("knowledge.read"))):
    with _store(request).connection() as conn:
        row = _lookup(conn, user.org_id, validate_knowledge_path(path))
    response.headers["ETag"] = row["etag"]
    return _metadata(row)


def _lock_path(conn, org_id, path):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"knowledge-file:{org_id}/{path}",))


@router.put("/{path:path}")
async def put_file(path: str, request: Request, response: Response,
                   user: User = Depends(require("knowledge.write"))):
    from starlette.concurrency import run_in_threadpool

    path = validate_knowledge_path(path)
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or len(length) > 12):
        raise ApiError(ErrorCode.invalid_argument, "Invalid Content-Length.")
    data = bytearray()
    validation = {"content_type": request.headers.get("content-type"),
                  "content_encoding": request.headers.get("content-encoding"),
                  "content_length": int(length) if length is not None else None}
    media = validate_media_and_size(path, body=b"", **validation)
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BODY_BYTES:
            raise ApiError(ErrorCode.payload_too_large, "Body exceeds the 10 MiB limit.")
        data.extend(chunk)
    row, created = await run_in_threadpool(_save_file, _store(request), user.org_id, path, media,
                                           bytes(data), request.headers.get("if-match"),
                                           request.headers.get("if-none-match"))
    response.headers["ETag"] = row["etag"]
    if created:
        response.status_code = 201
        response.headers["Location"] = f"{BASE}/{quote(path)}"
    return _metadata(row)


def _save_file(store, org_id, path, media, content, if_match, if_none_match):
    etag = f'"{hashlib.sha256(content).hexdigest()}"'
    with store.transaction() as conn:
        _lock_path(conn, org_id, path)
        old = conn.execute("SELECT etag, id FROM knowledge_api_files WHERE org_id = %s AND path = %s",
                           (org_id, path)).fetchone()
        if (old is None and if_none_match != "*") or (old is not None and
                                                        (if_none_match == "*" or if_match != old["etag"])):
            raise ApiError(ErrorCode.precondition_failed, "The file precondition was not met.")
        file_id = str(old["id"]) if old else str(uuid4())
        encrypted, key = store.crypto.encrypt_with_key(org_id, PURPOSE, file_id, content) if store.crypto else (content, None)
        row = conn.execute(
            f"""INSERT INTO knowledge_api_files (org_id, path, id, content_type, bytes, etag, content, key_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (org_id, path) DO UPDATE
                SET content_type = EXCLUDED.content_type, bytes = EXCLUDED.bytes, etag = EXCLUDED.etag,
                    content = EXCLUDED.content, key_id = EXCLUDED.key_id, updated_at = now() RETURNING {COLUMNS}""",
            (org_id, path, file_id, media, len(content), etag, encrypted, key),
        ).fetchone()
    return row, old is None


@router.delete("/{path:path}", status_code=204)
def delete_file(path: str, request: Request, user: User = Depends(require("knowledge.write"))):
    path = validate_knowledge_path(path)
    with _store(request).transaction() as conn:
        _lock_path(conn, user.org_id, path)
        row = _lookup(conn, user.org_id, path)
        if request.headers.get("if-match") not in (None, row["etag"]):
            raise ApiError(ErrorCode.precondition_failed, "The file precondition was not met.")
        conn.execute("DELETE FROM knowledge_api_files WHERE org_id = %s AND path = %s", (user.org_id, path))
    return Response(status_code=204)
