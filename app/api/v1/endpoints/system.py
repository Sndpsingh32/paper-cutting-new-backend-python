"""System information endpoints."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.health import SystemInfoResponse

router = APIRouter(tags=["System"])


@router.get("/system/info", response_model=SystemInfoResponse)
async def get_system_info() -> SystemInfoResponse:
    """Return non-sensitive service information."""
    settings = get_settings()
    return SystemInfoResponse(
        application_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        api_version="v1",
        service_status="operational",
    )
