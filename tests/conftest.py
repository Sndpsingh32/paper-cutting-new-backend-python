"""Shared pytest fixtures."""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

os.environ.update(
    {
        "APP_NAME": "Paper Cutting Optimization Service",
        "APP_ENV": "testing",
        "APP_VERSION": "1.0.0",
        "DEBUG": "false",
        "API_V1_PREFIX": "/api/v1",
        "HOST": "127.0.0.1",
        "PORT": "8001",
        "LOG_LEVEL": "INFO",
        "CORS_ORIGINS": "http://localhost:3000,http://localhost:5173",
        "REQUEST_TIMEOUT_SECONDS": "120",
        "MAX_REQUEST_SIZE_MB": "1",
    }
)

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.main import create_app  # noqa: E402


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Return a test client with isolated application settings."""
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
