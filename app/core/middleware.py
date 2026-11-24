"""HTTP middleware for request context, limits, and observability."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import Settings
from app.core.logging import request_id_ctx_var

logger = logging.getLogger(__name__)

RequestHandler = Callable[[Request], Awaitable[Response]]


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Handle request ID, size limits, timing, logging, and security headers."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestHandler) -> Response:
        """Process request lifecycle concerns."""
        request_id = self._resolve_request_id(request)
        request.state.request_id = request_id
        token = request_id_ctx_var.set(request_id)
        start_time = time.perf_counter()

        try:
            size_error = self._validate_request_size(request, request_id)
            response: Response
            if size_error is not None:
                response = size_error
            else:
                response = await call_next(request)

            duration_ms = (time.perf_counter() - start_time) * 1000
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"
            self._apply_security_headers(response)

            logger.info(
                "request_completed method=%s path=%s status_code=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response
        except Exception:
            duration_ms = (time.perf_counter() - start_time) * 1000
            logger.exception(
                "request_failed method=%s path=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                duration_ms,
            )
            raise
        finally:
            request_id_ctx_var.reset(token)

    def _resolve_request_id(self, request: Request) -> str:
        """Use incoming request ID when valid, otherwise generate one."""
        incoming = request.headers.get("X-Request-ID")
        if incoming:
            try:
                return str(uuid.UUID(incoming))
            except ValueError:
                return str(uuid.uuid4())
        return str(uuid.uuid4())

    def _validate_request_size(self, request: Request, request_id: str) -> JSONResponse | None:
        """Reject requests whose declared content length exceeds the configured limit."""
        content_length = request.headers.get("content-length")
        if content_length is None:
            return None
        try:
            length = int(content_length)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": {
                        "code": "BAD_REQUEST",
                        "message": "Invalid Content-Length header",
                        "details": [
                            {
                                "field": "Content-Length",
                                "message": "Content-Length must be an integer",
                            }
                        ],
                    },
                    "request_id": request_id,
                },
            )

        if length > self.settings.max_request_size_bytes:
            return JSONResponse(
                status_code=413,
                content={
                    "success": False,
                    "error": {
                        "code": "REQUEST_TOO_LARGE",
                        "message": "Request payload too large",
                        "details": [
                            {
                                "field": "body",
                                "limit_mb": self.settings.MAX_REQUEST_SIZE_MB,
                                "actual_bytes": length,
                            }
                        ],
                    },
                    "request_id": request_id,
                },
            )
        return None

    @staticmethod
    def _apply_security_headers(response: Response) -> None:
        """Apply basic security headers to responses."""
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=()",
        )
