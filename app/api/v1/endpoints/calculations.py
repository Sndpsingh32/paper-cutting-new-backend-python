"""Read-only calculation API endpoints.

These endpoints expose deterministic paper-math calculations only.
They perform no database access and no inventory mutation.
"""

from fastapi import APIRouter

from app.schemas.calculations import (
    ReelStatsInput,
    ReelStatsResult,
    ReelHeightFromBalanceInput,
    ReelHeightFromBalanceResult,
    RollLengthFromWeightInput,
    RollLengthResult,
    SheetsFromWeightInput,
    SheetsFromWeightResult,
    TotalWeightInput,
    TotalWeightResult,
    WeightPerSheetInput,
    WeightPerSheetResult,
)
from app.services.calculations import (
    calculate_reel_stats,
    calculate_reel_height_from_balance,
    calculate_roll_length_from_weight,
    calculate_sheets_from_weight,
    calculate_total_weight,
    calculate_weight_per_sheet,
)

router = APIRouter(prefix="/calculations", tags=["Calculations"])


@router.post("/weight-per-sheet", response_model=WeightPerSheetResult)
async def weight_per_sheet(payload: WeightPerSheetInput) -> WeightPerSheetResult:
    """Calculate raw per-sheet weight in kg."""
    return calculate_weight_per_sheet(payload)


@router.post("/total-weight", response_model=TotalWeightResult)
async def total_weight(payload: TotalWeightInput) -> TotalWeightResult:
    """Calculate total weight with explicit rounding mode."""
    return calculate_total_weight(payload)


@router.post("/sheets-from-weight", response_model=SheetsFromWeightResult)
async def sheets_from_weight(payload: SheetsFromWeightInput) -> SheetsFromWeightResult:
    """Calculate whole sheets obtainable from available weight."""
    return calculate_sheets_from_weight(payload)


@router.post("/roll-length", response_model=RollLengthResult)
async def roll_length(payload: RollLengthFromWeightInput) -> RollLengthResult:
    """Derive roll length from weight, width, and GSM."""
    return calculate_roll_length_from_weight(payload)


@router.post("/reel-height-from-balance", response_model=ReelHeightFromBalanceResult)
async def reel_height_from_balance(
    payload: ReelHeightFromBalanceInput,
) -> ReelHeightFromBalanceResult:
    """Recalculate reel height from balance (SQL parity behavior)."""
    return calculate_reel_height_from_balance(payload)


@router.post("/reel-stats", response_model=ReelStatsResult | None)
async def reel_stats(payload: ReelStatsInput):
    """Read-only reel cut/production stats estimate (no DB mutation)."""
    return calculate_reel_stats(payload)
