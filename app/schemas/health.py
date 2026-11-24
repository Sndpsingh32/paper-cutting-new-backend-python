"""Schemas for health and system endpoints."""

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """Response schema for the health endpoint."""

    model_config = ConfigDict(extra="forbid")

    status: str = Field(..., examples=["healthy"])
    service: str = Field(..., examples=["paper-cutting-optimization"])
    version: str = Field(..., examples=["1.0.0"])


class SystemInfoResponse(BaseModel):
    """Response schema for the system info endpoint."""

    model_config = ConfigDict(extra="forbid")

    application_name: str
    version: str
    environment: str
    api_version: str
    service_status: str
