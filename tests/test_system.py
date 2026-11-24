"""Tests for system, validation, and error handling behavior."""

import re

from fastapi import Query
from fastapi.testclient import TestClient

from app.main import create_app

UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def test_system_info_endpoint_returns_expected_fields(client: TestClient) -> None:
    """System info endpoint should expose non-sensitive service metadata."""
    response = client.get("/api/v1/system/info")

    assert response.status_code == 200
    assert response.json() == {
        "application_name": "Paper Cutting Optimization Service",
        "version": "1.0.0",
        "environment": "testing",
        "api_version": "v1",
        "service_status": "operational",
    }


def test_invalid_api_path_returns_standard_not_found_error(client: TestClient) -> None:
    """Unknown routes should return a standardized 404 error response."""
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["error"]["message"] == "Resource not found"
    assert isinstance(body["error"]["details"], list)
    assert UUID_PATTERN.match(body["request_id"])


def test_validation_errors_follow_standard_response_format() -> None:
    """Validation failures should return standardized error details."""
    app = create_app()

    @app.get("/api/v1/validation-probe")
    async def validation_probe(quantity: int = Query(gt=0)) -> dict[str, int]:
        return {"quantity": quantity}

    with TestClient(app, raise_server_exceptions=False) as probe_client:
        response = probe_client.get("/api/v1/validation-probe", params={"quantity": 0})

    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Request validation failed"
    assert isinstance(body["error"]["details"], list)
    assert len(body["error"]["details"]) > 0
    assert "message" in body["error"]["details"][0]
    assert UUID_PATTERN.match(body["request_id"])


def test_unexpected_exceptions_do_not_expose_internal_details() -> None:
    """Unhandled exceptions should return a safe generic error response."""
    app = create_app()

    @app.get("/api/v1/boom")
    async def boom() -> dict[str, str]:
        raise RuntimeError("sensitive internal failure")

    with TestClient(app, raise_server_exceptions=False) as probe_client:
        response = probe_client.get("/api/v1/boom")

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert body["error"]["message"] == "An unexpected error occurred"
    assert body["error"]["details"] == []
    assert "sensitive internal failure" not in response.text
    assert "Traceback" not in response.text
    assert UUID_PATTERN.match(body["request_id"])


def test_request_id_header_is_returned(client: TestClient) -> None:
    """Responses should include a request identifier header."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None
    assert UUID_PATTERN.match(request_id)


def test_cors_configuration_allows_configured_origin(client: TestClient) -> None:
    """CORS should allow configured origins and expose custom headers."""
    preflight = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:3000"

    response = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"
    exposed = response.headers.get("access-control-expose-headers", "").lower()
    assert "x-request-id" in exposed
    assert "x-process-time-ms" in exposed


def test_request_size_limit_is_enforced(client: TestClient) -> None:
    """Requests exceeding the configured payload size should be rejected."""
    oversized_body = "x" * (2 * 1024 * 1024)
    response = client.post(
        "/api/v1/health",
        content=oversized_body,
        headers={"Content-Type": "text/plain"},
    )

    assert response.status_code == 413
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "REQUEST_TOO_LARGE"
    assert body["error"]["message"] == "Request payload too large"
    assert UUID_PATTERN.match(body["request_id"])
