"""Pure helper parity for admin ZeroWasteOptimizer.

No DB access, no inventory mutation, no UI state.
"""

from __future__ import annotations

import math

from app.schemas.calculations import LengthUnit
from app.services.calculations import to_cm, to_mm, weight_per_sheet_kg_raw


def normalize_order_quality(quality: str | None) -> str:
    """Parity with admin normalizeOrderQuality."""
    if not quality or not quality.strip() or quality.strip().lower() == "any":
        return "Any"
    return quality.strip()


def is_order_quality_match(order_quality: str | None, reel_quality: str | None) -> bool:
    """Parity with admin isOrderQualityMatch."""
    normalized = normalize_order_quality(order_quality)
    if normalized == "Any":
        return True
    return normalized == (reel_quality or "")


def calc_available_length_cm(current_balance_kg: float, roll_width: float, roll_width_unit: LengthUnit | str, gsm: float) -> float:
    """Parity with admin calcAvailableLengthCm."""
    roll_width_m = to_mm(roll_width, roll_width_unit) / 1000.0
    if roll_width_m <= 0 or gsm <= 0:
        return 0.0
    return ((float(current_balance_kg) * 1000.0) / (roll_width_m * float(gsm))) * 100.0


def calc_weight_per_sheet_kg(width_mm: float, height_mm: float, gsm: float) -> float:
    """Parity with admin calcWeightPerSheetKg."""
    return weight_per_sheet_kg_raw(width_mm, height_mm, gsm)


def calc_total_weight_kg(width_mm: float, height_mm: float, gsm: float, sheets: int | float) -> float:
    """Parity with admin calcTotalWeightKg."""
    return calc_weight_per_sheet_kg(width_mm, height_mm, gsm) * float(sheets)


def _js_round(value: float) -> int:
    """JS Math.round parity: half-up toward +infinity."""
    if value >= 0:
        return int(math.floor(value + 0.5))
    return int(math.ceil(value - 0.5))


def calc_sheets_from_weight(width_mm: float, height_mm: float, gsm: float, weight_kg: float) -> int:
    """Parity with admin calcSheetsFromWeight (Math.round)."""
    weight_per_sheet = calc_weight_per_sheet_kg(width_mm, height_mm, gsm)
    if weight_per_sheet <= 0:
        return 0
    return _js_round(float(weight_kg) / weight_per_sheet)


def to_mm_value(val: float, unit: LengthUnit | str) -> float:
    """Explicit alias for readability in ZW parity code."""
    return to_mm(val, unit)


def to_cm_value(val: float, unit: LengthUnit | str) -> float:
    """Explicit alias for readability in ZW parity code."""
    return to_cm(val, unit)
