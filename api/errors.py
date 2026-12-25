"""One error envelope for every public API route (REQ-API-002, REQ-API-003, REQ-KNW-084).

Every error body is {"error": {"code", "message", "retry_after"?}} with one of the 11
fixed codes. When retry_after is set, the same integer seconds go into the Retry-After
header; the knowledge-file routes (M11-13, M11-14) use the same helpers.
"""

from enum import Enum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErrorCode(str, Enum):
    conflict = "conflict"
    internal = "internal"
    invalid_argument = "invalid_argument"
    not_found = "not_found"
    payload_too_large = "payload_too_large"
    permission_denied = "permission_denied"
    precondition_failed = "precondition_failed"
    resource_exhausted = "resource_exhausted"
    unauthenticated = "unauthenticated"
    unavailable = "unavailable"
    unsupported_media_type = "unsupported_media_type"


STATUS_TO_CODE: dict[int, ErrorCode] = {
    400: ErrorCode.invalid_argument,
    401: ErrorCode.unauthenticated,
    403: ErrorCode.permission_denied,
    404: ErrorCode.not_found,
    405: ErrorCode.invalid_argument,
    409: ErrorCode.conflict,
    412: ErrorCode.precondition_failed,
    413: ErrorCode.payload_too_large,
    415: ErrorCode.unsupported_media_type,
    429: ErrorCode.resource_exhausted,
    500: ErrorCode.internal,
    503: ErrorCode.unavailable,
}

CODE_TO_STATUS: dict[ErrorCode, int] = {}
for _status, _code in STATUS_TO_CODE.items():
    CODE_TO_STATUS.setdefault(_code, _status)


class ApiError(Exception):
    """The one exception API routes raise. status defaults to the code's mapping."""

    def __init__(self, code: ErrorCode, message: str, retry_after: int | None = None,
                 status: int | None = None):
        super().__init__(message)
        self.code = ErrorCode(code)
        self.message = message
        self.retry_after = retry_after
        self.status = status if status is not None else CODE_TO_STATUS.get(self.code, 500)


def envelope(code: ErrorCode, message: str, retry_after: int | None = None) -> dict:
    error = {"code": ErrorCode(code).value, "message": message}
    if retry_after is not None:
        error["retry_after"] = retry_after
    return {"error": error}


def error_response(status: int, code: ErrorCode, message: str, retry_after: int | None = None,
                   headers: dict | None = None) -> JSONResponse:
    out = dict(headers or {})
    if retry_after is not None:
        out["Retry-After"] = str(int(retry_after))
    if status == 401:
        out.setdefault("WWW-Authenticate", "Bearer")
    return JSONResponse(envelope(code, message, retry_after), status_code=status, headers=out)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def on_api_error(_request: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message, exc.retry_after)

    @app.exception_handler(StarletteHTTPException)
    async def on_http_exception(_request: Request, exc: StarletteHTTPException):
        code = STATUS_TO_CODE.get(exc.status_code, ErrorCode.internal)
        message = exc.detail if isinstance(exc.detail, str) else code.value.replace("_", " ")
        return error_response(exc.status_code, code, message, headers=dict(exc.headers or {}))

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_request: Request, exc: RequestValidationError):
        first = (exc.errors() or [{}])[0]
        loc = ".".join(str(part) for part in first.get("loc", []))
        message = f"invalid request: {loc} {first.get('msg', '')}".strip()
        return error_response(400, ErrorCode.invalid_argument, message)

    @app.exception_handler(Exception)
    async def on_unhandled(_request: Request, _exc: Exception):
        # No traceback, no exception text: the body only says "internal".
        return error_response(500, ErrorCode.internal, "internal error")
