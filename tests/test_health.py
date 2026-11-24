"""Tests for the health endpoint."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_healthy_status(client: TestClient) -> None:
    """Health endpoint should return HTTP 200 with expected payload."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "paper-cutting-optimization",
        "version": "1.0.0",
    }
    assert "X-Request-ID" in response.headers
