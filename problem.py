"""problem.py — RFC 9457 Problem Details responses for FastAPI.

Every error the API returns to clients uses application/problem+json with a
stable `type` URI so clients can branch on the error kind without parsing
human-readable `detail` text.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from services import ServiceError

# ---------------------------------------------------------------------------
# Error catalogue
# ---------------------------------------------------------------------------

BASE_URI = "https://example.com/problems/"

# Maps ServiceError.code -> (HTTP status, type slug, RFC title)
_CATALOGUE: dict[str, tuple[int, str, str]] = {
    "EMAIL_TAKEN":      (409, "email-taken",       "Email already in use"),
    "ALREADY_ENROLLED": (409, "already-enrolled",   "Already enrolled"),
    "COURSE_NOT_FOUND": (404, "course-not-found",   "Course not found"),
    "STUDENT_NOT_FOUND":(404, "student-not-found",  "Student not found"),
}

# ---------------------------------------------------------------------------
# Response helper
# ---------------------------------------------------------------------------


def problem(
    request: Request,
    *,
    status: int,
    type_slug: str,
    title: str,
    detail: str | None = None,
    headers: dict[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    """Return an application/problem+json JSONResponse."""
    body: dict[str, Any] = {
        "type": f"{BASE_URI}{type_slug}",
        "title": title,
        "status": status,
        "instance": str(request.url.path),
    }
    if detail is not None:
        body["detail"] = detail
    body.update(extra)
    return JSONResponse(
        content=body,
        status_code=status,
        headers=headers,
        media_type="application/problem+json",
    )


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


def _service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    if exc.code not in _CATALOGUE:
        # Unknown code — let it bubble up as 500
        raise exc
    status, slug, title = _CATALOGUE[exc.code]
    return problem(
        request,
        status=status,
        type_slug=slug,
        title=title,
        detail=exc.message,
    )


def _http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Convert FastAPI/Starlette HTTPExceptions to Problem Details format.

    Preserves `exc.headers` (e.g. WWW-Authenticate on 401 responses).
    """
    slug = str(exc.status_code)
    title = {
        400: "Bad Request",
        401: "Unauthorized",
        403: "Forbidden",
        404: "Not Found",
        405: "Method Not Allowed",
        409: "Conflict",
        422: "Unprocessable Content",
        500: "Internal Server Error",
    }.get(exc.status_code, "Error")

    return problem(
        request,
        status=exc.status_code,
        type_slug=slug,
        title=title,
        detail=str(exc.detail) if exc.detail else None,
        headers=dict(exc.headers) if exc.headers else None,
    )


def install(app: FastAPI) -> None:
    """Register Problem Details error handlers on the FastAPI application."""
    app.add_exception_handler(ServiceError, _service_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)  # type: ignore[arg-type]
