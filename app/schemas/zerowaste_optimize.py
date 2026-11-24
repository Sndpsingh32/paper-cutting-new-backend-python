"""Request/response contracts for ZeroWaste optimizeOrders parity endpoint."""

from pydantic import Field

from app.schemas.common import StrictBaseModel
from app.schemas.zerowaste import (
    OptimizationResult,
    ZeroWasteConfig,
    ZeroWasteOrderRow,
    ZeroWasteReel,
)


class ZeroWasteOptimizeOrdersRequest(StrictBaseModel):
    """Input for strict-parity optimizeOrders."""

    reel: ZeroWasteReel
    orders: list[ZeroWasteOrderRow] = Field(default_factory=list)
    original_orders: list[ZeroWasteOrderRow] | None = None
    seed: int = 42
    config: ZeroWasteConfig = Field(default_factory=ZeroWasteConfig)


class ZeroWasteOptimizeOrdersResponse(StrictBaseModel):
    """Output matching admin optimizeOrders result list."""

    results: list[OptimizationResult]
    engine: str = "python-ortools"


class ZeroWasteGeneticOptimizeRequest(StrictBaseModel):
    """Input for strict-parity geneticOptimize."""

    reels: list[ZeroWasteReel] = Field(default_factory=list)
    orders: list[ZeroWasteOrderRow] = Field(default_factory=list)
    seed: int = 42
    config: ZeroWasteConfig = Field(default_factory=ZeroWasteConfig)


class ZeroWasteGeneticOptimizeResponse(StrictBaseModel):
    """Output matching admin geneticOptimize sequence."""

    sequence: list[OptimizationResult]
    engine: str = "python-ortools"

class StripModeInput(StrictBaseModel):
    strip_idx: int
    is_full: bool = False
    manual_sheets: int | None = None
    is_skipped: bool = False


class FulfillmentSimInput(StrictBaseModel):
    best_opt: dict
    orders: list[dict]
    strip_modes: list[StripModeInput] = Field(default_factory=list)


class FulfillmentOrderResult(StrictBaseModel):
    order_id: str
    produced: int
    remaining: int
    fulfilled: bool
    skipped: bool


class FulfillmentSimResult(StrictBaseModel):
    order_results: list[FulfillmentOrderResult]
    next_orders: list[dict]
    progress: bool
    total_output_sheets: int
    total_weight_kg: float
    skipped_width_mm: float = 0
    effective_trim_waste_mm: float = 0
    effective_trim_waste_percent: float = 0
    effective_is_zero_waste: bool = False


class ShareSummaryInput(StrictBaseModel):
    phone: str = ''
    client_name: str = ''
    orders: list[dict] = Field(default_factory=list)
    group_results: list[dict] = Field(default_factory=list)
    selected_roll_indices: dict[str, int] = Field(default_factory=dict)


class ShareSummaryResult(StrictBaseModel):
    message: str
