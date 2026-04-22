"""Typed error hierarchy and FastAPI exception handlers.

Keeping errors as a closed set of types makes them testable and
avoids leaking 500s to clients for recoverable conditions.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from company_atlas_api.core.logging import get_logger

log = get_logger(__name__)


class CompanyAtlasError(Exception):
    """Base application error. All public errors inherit from this."""

    http_status: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(CompanyAtlasError):
    http_status = 422
    code = "validation_error"


class NotFoundError(CompanyAtlasError):
    http_status = 404
    code = "not_found"


class UpstreamError(CompanyAtlasError):
    """The search backend (ES, embedder, LLM) failed."""

    http_status = 502
    code = "upstream_error"


class RateLimitExceeded(CompanyAtlasError):
    http_status = 429
    code = "rate_limited"


class FeatureDisabledError(CompanyAtlasError):
    http_status = 409
    code = "feature_disabled"


def register_exception_handlers(app: FastAPI) -> None:
    """Wire application-wide exception handlers."""

    @app.exception_handler(CompanyAtlasError)
    async def handle_app_error(_: Request, exc: CompanyAtlasError) -> JSONResponse:
        log.warning("application_error", code=exc.code, message=exc.message, details=exc.details)
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unexpected_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Unexpected server error."}},
        )
