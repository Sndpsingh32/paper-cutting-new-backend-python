"""Reusable API response schemas."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorDetail(BaseModel):
    """Represents a single validation or application error detail."""

    model_config = ConfigDict(extra="allow")

    field: str | None = Field(default=None, description="Field related to the error")
    message: str = Field(..., description="Human-readable error message")


class ErrorPayload(BaseModel):
    """Standard error payload."""

    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable error message")
    details: list[dict[str, Any]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    """Standard error response envelope."""

    success: bool = False
    error: ErrorPayload
    request_id: str


class SuccessResponse[T](BaseModel):
    """Generic success response envelope."""

    success: bool = True
    data: T
    message: str = "Success"


class StrictBaseModel(BaseModel):
    """Base schema that rejects unexpected fields by default."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
