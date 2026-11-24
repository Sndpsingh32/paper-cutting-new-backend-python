"""Canonical deterministic paper-math calculations.

Pure functions only: no DB access, no inventory mutation, no external I/O.
Rounding/behavior modes are explicit because admin and SQL flows currently differ.
"""

from __future__ import annotations

import math

from app.schemas.calculations import (
    LengthUnit,
    ReelHeightFromBalanceInput,
    ReelHeightFromBalanceResult,
    RoundingMode,
    RollLengthFromWeightInput,
    RollLengthResult,
    SheetsFromWeightInput,
    SheetsFromWeightResult,
    TotalWeightInput,
    TotalWeightResult,
    WeightPerSheetInput,
    WeightPerSheetResult,
)


def to_mm(value: float, unit: LengthUnit | str) -> float:
    """Convert a length value to millimeters."""
    unit_value = unit.value if isinstance(unit, LengthUnit) else str(unit).lower()
    if unit_value == LengthUnit.MM.value:
        return float(value)
    if unit_value == LengthUnit.CM.value:
        return float(value) * 10.0
    if unit_value == LengthUnit.INCH.value:
        return float(value) * 25.4
    raise ValueError(f"Unsupported length unit: {unit}")


def from_mm(value_mm: float, unit: LengthUnit | str) -> float:
    """Convert millimeters to a target unit."""
    unit_value = unit.value if isinstance(unit, LengthUnit) else str(unit).lower()
    if unit_value == LengthUnit.MM.value:
        return float(value_mm)
    if unit_value == LengthUnit.CM.value:
        return float(value_mm) / 10.0
    if unit_value == LengthUnit.INCH.value:
        return float(value_mm) / 25.4
    raise ValueError(f"Unsupported length unit: {unit}")


def to_cm(value: float, unit: LengthUnit | str) -> float:
    """Convert a length value to centimeters."""
    return to_mm(value, unit) / 10.0


def to_meter(value: float, unit: LengthUnit | str) -> float:
    """Convert a length value to meters."""
    return to_mm(value, unit) / 1000.0


def round_decimal(value: float, decimals: int) -> float:
    """Round using Python round with explicit decimal places."""
    factor = 10**decimals
    return math.floor(value * factor + 0.5) / factor


def weight_per_sheet_kg_raw(width_mm: float, height_mm: float, gsm: float) -> float:
    """Raw sheet weight in kg: width_mm * height_mm * gsm / 1_000_000_000."""
    return (float(width_mm) * float(height_mm) * float(gsm)) / 1_000_000_000.0


def calculate_weight_per_sheet(payload: WeightPerSheetInput) -> WeightPerSheetResult:
    """Calculate raw per-sheet weight."""
    return WeightPerSheetResult(
        weight_kg=weight_per_sheet_kg_raw(payload.width_mm, payload.height_mm, payload.gsm)
    )


def calculate_total_weight(payload: TotalWeightInput) -> TotalWeightResult:
    """Calculate total weight with explicit rounding mode.

    Modes reflect current system behavior:
    - raw: width_m*height_m*gsm/1000 * qty (kg)
    - admin_ream_ceil: ceil((width_m*height_m*gsm grams-per-sheet)) as kg-per-ream,
      total = (ream_kg * qty) / 1000? No: admin does (ceil(weightPerSheetGrams)*qty)/1000.
    - sql_round_2/sql_round_4: raw total rounded to requested decimals.
    """
    width_mm = to_mm(payload.width.value, payload.width.unit)
    height_mm = to_mm(payload.height.value, payload.height.unit)
    gsm = float(payload.gsm)
    qty = int(payload.qty)

    raw_per_sheet = weight_per_sheet_kg_raw(width_mm, height_mm, gsm)

    if payload.rounding_mode == RoundingMode.RAW:
        total = raw_per_sheet * qty
    elif payload.rounding_mode == RoundingMode.ADMIN_REAM_CEIL:
        # Admin parity (NewSale/AddandUpdateSheet):
        # weightPerSheetGrams = (w*mFactor * h*mFactor * gsm)  # grams per sheet
        # reamWeightKg = Math.ceil(weightPerSheetGrams)        # integer "kg-per-ream" value
        # finalW = (reamWeightKg * qty) / 1000
        width_m = width_mm / 1000.0
        height_m = height_mm / 1000.0
        grams_per_sheet = width_m * height_m * gsm
        ream_weight_kg = math.ceil(grams_per_sheet - 1e-12)
        total = (ream_weight_kg * qty) / 1000.0
    elif payload.rounding_mode == RoundingMode.SQL_ROUND_2:
        total = round_decimal(raw_per_sheet * qty, 2)
    elif payload.rounding_mode == RoundingMode.SQL_ROUND_4:
        total = round_decimal(raw_per_sheet * qty, 4)
    else:
        raise ValueError(f"Unsupported rounding mode: {payload.rounding_mode}")

    return TotalWeightResult(
        width_mm=width_mm,
        height_mm=height_mm,
        gsm=gsm,
        qty=qty,
        rounding_mode=payload.rounding_mode,
        weight_per_sheet_kg_raw=raw_per_sheet,
        total_weight_kg=total,
    )


def calculate_sheets_from_weight(payload: SheetsFromWeightInput) -> SheetsFromWeightResult:
    """Calculate whole sheets that fit in available weight."""
    per_sheet = weight_per_sheet_kg_raw(payload.width_mm, payload.height_mm, payload.gsm)
    if per_sheet <= 0:
        return SheetsFromWeightResult(weight_per_sheet_kg=per_sheet, sheets=0)
    sheets = int(math.floor((float(payload.weight_kg) + 1e-12) / per_sheet))
    return SheetsFromWeightResult(weight_per_sheet_kg=per_sheet, sheets=max(0, sheets))


def calculate_roll_length_from_weight(payload: RollLengthFromWeightInput) -> RollLengthResult:
    """Derive roll length from weight, width and GSM.

    Formula parity with Python optimizer/admin helper:
    length_mm = weight_kg * 1_000_000 / (gsm * width_m)
    """
    width_m = float(payload.width_mm) / 1000.0
    denominator = float(payload.gsm) * width_m
    if denominator <= 0:
        raise ValueError("gsm * width_m must be > 0")
    length_mm = (float(payload.weight_kg) * 1_000_000.0) / denominator
    return RollLengthResult(
        length_mm=length_mm,
        length_cm=length_mm / 10.0,
        length_m=length_mm / 1000.0,
    )


def calculate_reel_height_from_balance(
    payload: ReelHeightFromBalanceInput,
) -> ReelHeightFromBalanceResult:
    """Recalculate reel height from balance, matching SQL SheetService behavior.

    Parity target: paper-cutting-backend-Sql/src/services/sheet.service.js
    recalculateReelHeight().
    """
    gsm = float(payload.gsm)
    width_raw = float(payload.width)
    balance = float(payload.current_balance_kg)
    unit = payload.size_unit

    if not gsm or not width_raw or balance <= 0:
        return ReelHeightFromBalanceResult(
            height=0.0,
            width=width_raw,
            status="unchanged",
            reason="gsm/width/balance missing or non-positive",
        )

    # SQL converts width to meters by unit, then computes height meters.
    if unit == LengthUnit.MM:
        width_m = width_raw / 1000.0
    elif unit == LengthUnit.INCH:
        width_m = width_raw * 0.0254
    else:
        width_m = width_raw / 100.0

    if width_m <= 0:
        return ReelHeightFromBalanceResult(
            height=0.0,
            width=width_raw,
            status="unchanged",
            reason="width_m <= 0",
        )

    height_m = (balance * 1000.0 / gsm) / width_m

    if unit == LengthUnit.MM:
        new_height = height_m * 1000.0
    elif unit == LengthUnit.INCH:
        new_height = height_m / 0.0254
    else:
        new_height = height_m * 100.0

    rounded_height = float(round(new_height))
    result_width = width_raw
    status: Literal["active", "finished", "unchanged"] = "unchanged"
    reason = "height recalculated"

    if balance < payload.minimum_stock_kg_threshold:
        rounded_height = 0.0
        result_width = 0.0
        status = "finished"
        reason = "balance below minimum stock threshold"

    return ReelHeightFromBalanceResult(
        height=rounded_height,
        width=result_width,
        status=status,
        reason=reason,
    )

def calculate_reel_stats(payload):
    # Local import to avoid circular/unused in old callers
    from app.schemas.calculations import ReelStatsResult
    reel_w_cm = to_cm(payload.reel_width, payload.reel_size_unit.value)
    cut_w_cm = to_cm(payload.cut_width, payload.cut_unit.value)
    cut_h_cm = to_cm(payload.cut_height, payload.cut_unit.value)
    gsm = int(payload.gsm)
    ups1 = int((reel_w_cm + 0.001) / cut_w_cm) if cut_w_cm > 0 else 0
    ups2 = int((reel_w_cm + 0.001) / cut_h_cm) if cut_h_cm > 0 else 0
    ups = max(ups1, ups2)
    if ups <= 0 or gsm <= 0:
        return None
    best_cut_w = cut_w_cm if ups1 >= ups2 else cut_h_cm
    best_cut_l = cut_h_cm if ups1 >= ups2 else cut_w_cm
    weight_per_sheet = (cut_w_cm * 0.01 * cut_h_cm * 0.01 * gsm) / 1000
    roll_w_m = reel_w_cm * 0.01
    available_length_m = ((float(payload.current_balance_kg) * 1000) / (roll_w_m * gsm)) if roll_w_m * gsm > 0 else 0
    available_length_cm = available_length_m * 100
    sheets_per_piece = int(available_length_cm / best_cut_l) if best_cut_l > 0 else 0
    total_sheets = sheets_per_piece * ups
    trim_waste = ((reel_w_cm - (best_cut_w * ups)) / reel_w_cm) * 100 if reel_w_cm > 0 else 0
    target_q = int(payload.target_qty or 0)
    strips_used = 0
    piece_wise_waste = 0
    piece_wise_waste_pct = 0.0
    safe_strips = ups
    if target_q > 0 and sheets_per_piece > 0:
        if total_sheets < target_q:
            strips_used, piece_wise_waste, piece_wise_waste_pct, safe_strips = ups, 0, 0.0, 0
        else:
            strips_used = int(math.ceil(target_q / sheets_per_piece))
            piece_wise_waste = (strips_used * sheets_per_piece) - target_q
            piece_wise_waste_pct = (piece_wise_waste / (strips_used * sheets_per_piece)) * 100 if strips_used * sheets_per_piece else 0
            safe_strips = max(0, ups - strips_used)
    grain_dir = ('Long Grain' if cut_h_cm > cut_w_cm else 'Short Grain') if ups1 >= ups2 else ('Long Grain' if cut_w_cm > cut_h_cm else 'Short Grain')
    orientation = 'Normal' if ups1 >= ups2 else 'Rotated'
    return ReelStatsResult(
        ups=ups, total_sheets=total_sheets, sheets_per_piece=sheets_per_piece,
        trim_waste_percent=trim_waste, strips_used=strips_used, piece_wise_waste=piece_wise_waste,
        piece_wise_waste_percent=piece_wise_waste_pct, safe_strips=safe_strips, orientation=orientation,
        weight_per_sheet_kg=weight_per_sheet, detected_grain=grain_dir, available_length_cm=available_length_cm,
    )
