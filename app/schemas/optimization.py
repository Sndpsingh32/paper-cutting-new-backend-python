"""Pydantic contracts for roll cutting optimization."""

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import StrictBaseModel


class OrderInput(StrictBaseModel):
    id: str = Field(min_length=1, max_length=80)
    party: str = Field(min_length=1, max_length=120)
    quality: Literal["Any", "SBS", "FBB", "WHITE/BROWN", "GREY/BROWN"] = "Any"
    gsm: float = Field(gt=0, le=2000)
    cutting_width_mm: float = Field(gt=0, le=10000)
    cutting_length_mm: float = Field(gt=0, le=10000)
    quantity: int = Field(gt=0, le=10_000_000)
    grain: Literal["Any Grain", "Long Grain", "Short Grain"] = "Any Grain"


class RollInput(StrictBaseModel):
    id: str
    roll_number: str
    quality: Literal["SBS", "FBB", "WHITE/BROWN", "GREY/BROWN"]
    gsm: float = Field(gt=0)
    width_mm: float = Field(gt=0)
    available_weight_kg: float = Field(gt=0)
    available_length_mm: float | None = Field(default=None, gt=0)
    source_type: Literal["roll", "ready_strip"] = "roll"


class ProductionSettings(StrictBaseModel):
    knife_kerf_mm: float = Field(default=0, ge=0, le=20)
    edge_trim_mm: float = Field(default=0, ge=0, le=500)
    rotation_allowed: bool = True


class OptimizationRequest(StrictBaseModel):
    orders: list[OrderInput] = Field(min_length=1, max_length=30)
    rolls: list[RollInput] = Field(default_factory=list, max_length=500)
    settings: ProductionSettings = Field(default_factory=ProductionSettings)
    max_groups: int = Field(default=12, ge=1, le=30)
    time_limit_seconds: float = Field(default=3.0, gt=0, le=15)

    @model_validator(mode="after")
    def ensure_orders_have_compatible_gsm(self):
        if not self.orders:
            raise ValueError("At least one order is required")
        return self


class OptimizationResponse(StrictBaseModel):
    groups: list[dict]
    summary: dict
    warnings: list[str] = Field(default_factory=list)
    engine: str = "Google OR-Tools CP-SAT"
