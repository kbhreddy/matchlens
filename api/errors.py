"""One error shape for every failure. Internal details never reach a response.

Log lines name only the exception class, so they carry no file paths.
"""

import logging
import re
import sqlite3

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException

from database import DatabaseError

log = logging.getLogger("matchlens.api")

# SQLite result codes that mean "the file cannot be used now". Anything else,
# such as bad SQL, is a defect and must not look like a setup problem.
UNAVAILABLE = {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_READONLY,
               sqlite3.SQLITE_IOERR, sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_FULL,
               sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_PROTOCOL, sqlite3.SQLITE_NOTADB}

LOCAL_HOST = re.compile(r"(localhost|127\.0\.0\.1)(:[0-9]{1,5})?", re.IGNORECASE)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def not_found(what: str) -> ApiError:
    return ApiError(404, "not_found", f"{what} not found.")


def _response(status, code, message, headers=None):
    return JSONResponse({"error": {"code": code, "message": message}}, status, headers)


class LocalHostMiddleware:
    """Refuse other Host names (DNS rebinding), in the API's error shape.

    Starlette's TrustedHostMiddleware answers in plain text, so it is not used.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not LOCAL_HOST.fullmatch(
                Headers(scope=scope).get("host", "")):
            response = _response(400, "invalid_host", "Use localhost or 127.0.0.1.")
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def api_error(request: Request, exc: ApiError):
        return _response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    def invalid(request: Request, exc: RequestValidationError):
        problems = [".".join(str(part)[:60] for part in error["loc"]) + ": " + error["msg"]
                    for error in exc.errors()[:5]]
        return _response(422, "invalid_request", "; ".join(problems))

    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        code, message = {
            404: ("not_found", "Resource not found."),
            405: ("method_not_allowed", "Only GET is supported."),
        }.get(exc.status_code, ("request_error", "The request could not be handled."))
        return _response(exc.status_code, code, message, exc.headers)

    def unavailable(request: Request, exc: Exception):
        log.warning("Database unavailable (%s)", type(exc).__name__)
        return _response(503, "database_unavailable",
                         "The database is not available. Initialize and import it first.")

    app.add_exception_handler(DatabaseError, unavailable)

    @app.exception_handler(sqlite3.Error)
    def sqlite_error(request: Request, exc: sqlite3.Error):
        # Extended codes keep the primary code in the low byte.
        if getattr(exc, "sqlite_errorcode", 0) & 0xFF in UNAVAILABLE:
            return unavailable(request, exc)
        raise exc  # the generic handler answers 500 and the server logs it

    @app.exception_handler(Exception)
    def unexpected(request: Request, exc: Exception):
        return _response(500, "internal_error", "Unexpected server error.")
