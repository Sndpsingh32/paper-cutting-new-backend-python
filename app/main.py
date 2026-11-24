"""FastAPI application entrypoint."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.logging import configure_logging, request_id_ctx_var
from app.core.middleware import RequestContextMiddleware
from app.core.security import configure_cors

logger = logging.getLogger(__name__)


def _get_request_id(request: Request) -> str:
    """Resolve request ID from request state or logging context."""
    return getattr(request.state, "request_id", None) or request_id_ctx_var.get("-")


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build a standardized error response."""
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
            },
            "request_id": _get_request_id(request),
        },
    )


def _format_validation_details(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Convert FastAPI validation errors into field-specific details."""
    details: list[dict[str, Any]] = []
    for error in exc.errors():
        location = [str(part) for part in error.get("loc", []) if part != "body"]
        field = ".".join(location) if location else None
        details.append(
            {
                "field": field,
                "message": error.get("msg", "Invalid value"),
                "type": error.get("type"),
            }
        )
    return details


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    settings: Settings = app.state.settings
    configure_logging(settings)
    logger.info(
        "application_startup name=%s version=%s environment=%s",
        settings.APP_NAME,
        settings.APP_VERSION,
        settings.APP_ENV,
    )
    yield
    logger.info("application_shutdown name=%s", settings.APP_NAME)


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        details: list[dict[str, Any]] = []
        if isinstance(detail, dict):
            message = str(detail.get("message") or detail.get("detail") or "HTTP error")
            raw_details = detail.get("details")
            if isinstance(raw_details, list):
                details = [item for item in raw_details if isinstance(item, dict)]
            code = str(detail.get("code") or f"HTTP_{exc.status_code}")
        else:
            message = str(detail) if detail else "HTTP error"
            if exc.status_code == 404 and message == "Not Found":
                code = "NOT_FOUND"
                message = "Resource not found"
            elif exc.status_code == 405 and message == "Method Not Allowed":
                code = "METHOD_NOT_ALLOWED"
            else:
                code = f"HTTP_{exc.status_code}"
        return _error_response(
            request,
            status_code=exc.status_code,
            code=code,
            message=message,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_starlette_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        message = str(exc.detail) if exc.detail else "HTTP error"
        if exc.status_code == 404 and message == "Not Found":
            code = "NOT_FOUND"
            message = "Resource not found"
        elif exc.status_code == 405 and message == "Method Not Allowed":
            code = "METHOD_NOT_ALLOWED"
        else:
            code = f"HTTP_{exc.status_code}"
        return _error_response(
            request,
            status_code=exc.status_code,
            code=code,
            message=message,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed",
            details=_format_validation_details(exc),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_exception path=%s", request.url.path)
        return _error_response(
            request,
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected error occurred",
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app_settings = settings or get_settings()

    docs_url = None if app_settings.is_production else "/docs"
    redoc_url = None if app_settings.is_production else "/redoc"
    openapi_url = None if app_settings.is_production else "/openapi.json"

    app = FastAPI(
        title=app_settings.APP_NAME,
        version=app_settings.APP_VERSION,
        debug=app_settings.DEBUG,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    app.state.settings = app_settings

    configure_cors(app, app_settings)
    app.add_middleware(RequestContextMiddleware, settings=app_settings)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=app_settings.API_V1_PREFIX)

    return app


app = create_app()
