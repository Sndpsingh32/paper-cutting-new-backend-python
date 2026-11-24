"""Health check endpoints."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return basic service health status."""
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        service="paper-cutting-optimization",
        version=settings.APP_VERSION,
    )
