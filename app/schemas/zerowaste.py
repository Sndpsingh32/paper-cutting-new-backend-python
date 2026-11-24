"""Admin-compatible ZeroWaste contracts (parity foundation).

These schemas mirror the current admin ZeroWasteOptimizer data shapes where needed.
They are pure DTOs for future parity endpoints; no DB/inventory mutation.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.calculations import LengthUnit
from app.schemas.common import StrictBaseModel


Grain = Literal["Long", "Short", "Any"]
WasteCategory = Literal["zero", "low", "medium", "high"]
StripMode = Literal["Fixed", "Full", "Skip"]


class ZeroWasteOrderRow(StrictBaseModel):
    """Mirrors admin `OrderRow` (TS). Tolerates extra frontend fields."""

    model_config = {"extra": "ignore", "str_strip_whitespace": True}

    id: str = Field(min_length=1)
    client: str = ""
    quality: str = ""
    gsm: str | float | int = ""
    reelSize: str | float | int = ""
    reelSizeUnit: LengthUnit = LengthUnit.INCH
    cutSize: str | float | int = ""
    cutSizeUnit: LengthUnit = LengthUnit.INCH
    packets: str | float | int = ""
    sheetsPerPacket: str | float | int = "100"
    qty: str | float | int = ""
    grain: Grain = "Any"
    weightKg: str | float | int | None = None


class ZeroWasteReel(StrictBaseModel):
    """Minimal reel fields used by ZeroWaste logic/UI. Tolerates extra frontend fields."""

    id: str = Field(alias="_id", min_length=1)
    reelNo: str | int = ""
    width: float = Field(gt=0)
    sizeUnit: LengthUnit = LengthUnit.CM
    gsm: float = Field(gt=0)
    quality: str = ""
    currentBalanceKg: float = Field(ge=0)
    totalWeightKg: float | None = Field(default=None, ge=0)
    status: str | None = None
    isPattiStock: bool | None = None

    model_config = {"populate_by_name": True, "extra": "ignore", "str_strip_whitespace": True}


class StripLayout(StrictBaseModel):
    """Mirrors admin `StripLayout`."""

    orderId: str
    client: str
    clientName: str | None = None
    mode: StripMode = "Fixed"
    slitIndex: int | None = None
    reelSize: float
    adjustedReelSize: float | None = None
    cutSize: float
    count: int
    sheetsPerStrip: int
    totalSheets: int
    usableSheets: int
    requestedSheets: int
    originalOrderQty: int
    excessSheets: int
    excessSheetsPercent: float
    isRotated: bool


class ActionableAdjustment(StrictBaseModel):
    orderId: str
    adjustToWidthMm: float
    label: str
    isWidthRotated: bool | None = None


class OptimizationResult(StrictBaseModel):
    """Mirrors admin `OptimizationResult`."""

    reel: ZeroWasteReel
    orders: list[ZeroWasteOrderRow]
    stripsLayout: list[StripLayout]
    totalReelWidthUsed: float
    reelWidth: float
    trimWasteMm: float
    trimWastePercent: float
    trimIsUsable: bool
    trimMatchesOrderWidth: bool
    trimBestMatchMm: float
    trimIsAdjustableMatch: bool | None = None
    lengthWasteSheets: int
    lengthWastePercent: float
    totalOrderedSheets: int
    rollYieldSheets: int
    totalUsableSheets: int
    totalWeightKg: str
    isZeroWaste: bool
    approvalNeeded: bool
    wasteCategory: WasteCategory
    recommendation: str
    optimizations: list[str] = Field(default_factory=list)
    wasteReasons: list[str] = Field(default_factory=list)
    score: float
    cannotFit: bool | None = None
    cannotFitReason: str | None = None
    isDeadZone: bool | None = None
    actionableAdjustment: ActionableAdjustment | None = None


class OrderGroup(StrictBaseModel):
    key: str
    quality: str
    gsm: float
    orders: list[ZeroWasteOrderRow]


class GroupResult(StrictBaseModel):
    group: OrderGroup
    rollOptions: list[OptimizationResult]
    noReelsFound: bool


class ZeroWasteConfig(StrictBaseModel):
    """Mirrors admin OPT_CONFIG defaults."""

    TRIM_USEFUL_MIN_MM: float = 10
    TRIM_MATCH_TOLERANCE_MM: float = 8
    MAX_DFS_PATTERNS: int = 100
    CACHE_SIZE_LIMIT: int = 3000
    EXPLORATION_BIAS: float = 0.7
    MAX_SEQUENCE_LENGTH: int = 15
    MAX_ITERATIONS: int = 30
    DFS_TIMEOUT_MS: int = 200
    EARLY_EXIT_SCORE: int = 70000
    WEIGHTS: dict[str, float] = Field(default_factory=lambda: {
        "PERFECT_FIT": 10000,
        "USABLE_TRIM": 2000,
        "DEAD_TRIM_PENALTY": -10000,
        "MULTI_ORDER_BONUS": 2000,
    })
