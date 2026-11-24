"""Pydantic contracts for canonical paper-math calculations.

These schemas define deterministic, pure calculation inputs/outputs.
They do not perform database access or inventory mutation.
"""

from enum import Enum
from typing import Literal

from pydantic import Field

from app.schemas.common import StrictBaseModel


class LengthUnit(str, Enum):
    """Supported length units used by admin/SQL flows."""

    MM = "mm"
    CM = "cm"
    INCH = "inch"


class RoundingMode(str, Enum):
    """Explicit rounding modes to preserve current behavior across systems.

    - raw: no business rounding; return calculated float.
    - admin_ream_ceil: matches NewSale/AddandUpdateSheet behavior:
      grams_per_sheet = width_m * height_m * gsm; ream_kg = ceil(grams_per_sheet) / 1000;
      total_kg = ream_kg * qty.
    - sql_round_2: round to 2 decimal places (sale weight/money-adjacent weight fields).
    - sql_round_4: round to 4 decimal places (sheet/reel inventory balance adjustments).
    """

    RAW = "raw"
    ADMIN_REAM_CEIL = "admin_ream_ceil"
    SQL_ROUND_2 = "sql_round_2"
    SQL_ROUND_4 = "sql_round_4"


class DimensionInput(StrictBaseModel):
    """A dimension with unit, normalized by calculation service."""

    value: float = Field(gt=0)
    unit: LengthUnit = LengthUnit.CM


class WeightPerSheetInput(StrictBaseModel):
    """Input for per-sheet weight calculation."""

    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)
    gsm: float = Field(gt=0)


class WeightPerSheetResult(StrictBaseModel):
    """Per-sheet weight result."""

    weight_kg: float
    formula: Literal["width_mm * height_mm * gsm / 1_000_000_000"] = (
        "width_mm * height_mm * gsm / 1_000_000_000"
    )


class TotalWeightInput(StrictBaseModel):
    """Input for total weight calculation."""

    width: DimensionInput
    height: DimensionInput
    gsm: float = Field(gt=0)
    qty: int = Field(gt=0)
    rounding_mode: RoundingMode = RoundingMode.RAW


class TotalWeightResult(StrictBaseModel):
    """Total weight calculation result."""

    width_mm: float
    height_mm: float
    gsm: float
    qty: int
    rounding_mode: RoundingMode
    weight_per_sheet_kg_raw: float
    total_weight_kg: float


class SheetsFromWeightInput(StrictBaseModel):
    """Input for calculating sheet count from available weight."""

    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)
    gsm: float = Field(gt=0)
    weight_kg: float = Field(ge=0)


class SheetsFromWeightResult(StrictBaseModel):
    """Sheet count result."""

    weight_per_sheet_kg: float
    sheets: int


class RollLengthFromWeightInput(StrictBaseModel):
    """Input for roll length derivation from weight/GSM/width."""

    weight_kg: float = Field(gt=0)
    width_mm: float = Field(gt=0)
    gsm: float = Field(gt=0)


class RollLengthResult(StrictBaseModel):
    """Roll length derivation result."""

    length_mm: float
    length_cm: float
    length_m: float


class ReelHeightFromBalanceInput(StrictBaseModel):
    """Input matching SQL sheet.service.js recalculateReelHeight behavior."""

    current_balance_kg: float = Field(ge=0)
    width: float = Field(ge=0)
    gsm: float = Field(ge=0)
    size_unit: LengthUnit = LengthUnit.CM
    minimum_stock_kg_threshold: float = Field(default=0.1, ge=0)


class ReelHeightFromBalanceResult(StrictBaseModel):
    """Result matching SQL reel height recalculation behavior."""

    height: float
    width: float
    status: Literal["active", "finished", "unchanged"]
    reason: str

class ReelStatsInput(StrictBaseModel):
    reel_width: float = Field(..., gt=0)
    reel_size_unit: LengthUnit
    current_balance_kg: float = Field(..., ge=0)
    gsm: int = Field(..., ge=1, le=5000)
    cut_width: float = Field(..., gt=0)
    cut_height: float = Field(..., gt=0)
    cut_unit: LengthUnit
    target_qty: int = Field(default=0, ge=0)


class ReelStatsResult(StrictBaseModel):
    ups: int
    total_sheets: int
    sheets_per_piece: int
    trim_waste_percent: float
    strips_used: int
    piece_wise_waste: int
    piece_wise_waste_percent: float
    safe_strips: int
    orientation: str
    weight_per_sheet_kg: float
    detected_grain: str
    available_length_cm: float
