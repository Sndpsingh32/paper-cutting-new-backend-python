"""Centralized logging configuration."""

import logging
import sys
from contextvars import ContextVar

from app.core.config import Settings

request_id_ctx_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Inject request ID into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach the current request ID to the log record."""
        record.request_id = request_id_ctx_var.get("-")
        return True


def configure_logging(settings: Settings) -> None:
    """Configure application logging."""
    root_logger = logging.getLogger()
    root_logger.setLevel(settings.LOG_LEVEL)

    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt=(
            "timestamp=%(asctime)s level=%(levelname)s logger=%(name)s "
            "request_id=%(request_id)s message=%(message)s"
        ),
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    handler.setFormatter(formatter)
    handler.addFilter(RequestIdFilter())

    root_logger.handlers.clear()
    root_logger.addHandler(handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.propagate = True
        logger.setLevel(settings.LOG_LEVEL)
