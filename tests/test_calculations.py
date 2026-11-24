"""Golden/parity tests for canonical paper-math calculations.

These tests lock current known behaviors from admin/SQL/python formulas.
They are pure and do not touch DB or inventory.
"""

import math

import pytest

from app.schemas.calculations import (
    DimensionInput,
    LengthUnit,
    ReelHeightFromBalanceInput,
    RollLengthFromWeightInput,
    RoundingMode,
    SheetsFromWeightInput,
    TotalWeightInput,
    WeightPerSheetInput,
)
from app.services.calculations import (
    calculate_reel_height_from_balance,
    calculate_roll_length_from_weight,
    calculate_sheets_from_weight,
    calculate_total_weight,
    calculate_weight_per_sheet,
    from_mm,
    to_cm,
    to_meter,
    to_mm,
)


def test_unit_conversions_match_admin_utility_behavior():
    assert to_mm(1, LengthUnit.CM) == 10
    assert to_mm(1, LengthUnit.INCH) == 25.4
    assert to_mm(10, LengthUnit.MM) == 10
    assert to_cm(25.4, LengthUnit.MM) == 2.54
    assert to_meter(100, LengthUnit.CM) == 1
    assert from_mm(25.4, LengthUnit.INCH) == 1


def test_weight_per_sheet_raw_formula():
    # 1000mm x 1000mm x 100gsm = 0.1kg
    result = calculate_weight_per_sheet(
        WeightPerSheetInput(width_mm=1000, height_mm=1000, gsm=100)
    )
    assert result.weight_kg == pytest.approx(0.1, abs=1e-12)


def test_sheets_from_weight_raw():
    result = calculate_sheets_from_weight(
        SheetsFromWeightInput(width_mm=1000, height_mm=1000, gsm=100, weight_kg=1.05)
    )
    assert result.weight_per_sheet_kg == pytest.approx(0.1, abs=1e-12)
    assert result.sheets == 10


def test_roll_length_from_weight_matches_python_optimizer_formula():
    # length_mm = kg * 1_000_000 / (gsm * width_m)
    result = calculate_roll_length_from_weight(
        RollLengthFromWeightInput(weight_kg=100, width_mm=500, gsm=250)
    )
    expected_mm = (100 * 1_000_000) / (250 * 0.5)
    assert result.length_mm == pytest.approx(expected_mm, abs=1e-9)
    assert result.length_m == pytest.approx(expected_mm / 1000, abs=1e-12)


def test_total_weight_raw_mode():
    result = calculate_total_weight(
        TotalWeightInput(
            width=DimensionInput(value=50, unit=LengthUnit.CM),
            height=DimensionInput(value=70, unit=LengthUnit.CM),
            gsm=120,
            qty=100,
            rounding_mode=RoundingMode.RAW,
        )
    )
    # 0.5m * 0.7m * 120 / 1000 = 0.042kg per sheet; *100 = 4.2kg
    assert result.total_weight_kg == pytest.approx(4.2, abs=1e-12)


def test_total_weight_admin_ream_ceil_mode_parity():
    # Parity with NewSale/AddandUpdateSheet:
    # w=20cm,h=30cm,gsm=100 => 0.2*0.3*100=6 grams/sheet; ceil=6; qty=250 => 1.5kg
    result = calculate_total_weight(
        TotalWeightInput(
            width=DimensionInput(value=20, unit=LengthUnit.CM),
            height=DimensionInput(value=30, unit=LengthUnit.CM),
            gsm=100,
            qty=250,
            rounding_mode=RoundingMode.ADMIN_REAM_CEIL,
        )
    )
    assert result.total_weight_kg == pytest.approx(1.5, abs=1e-12)


def test_total_weight_admin_ream_ceil_fractional_gram():
    # grams/sheet = 0.2m * 0.25m * 115 = 5.75 => ceil 6
    result = calculate_total_weight(
        TotalWeightInput(
            width=DimensionInput(value=20, unit=LengthUnit.CM),
            height=DimensionInput(value=25, unit=LengthUnit.CM),
            gsm=115,
            qty=1000,
            rounding_mode=RoundingMode.ADMIN_REAM_CEIL,
        )
    )
    assert result.total_weight_kg == pytest.approx(6.0, abs=1e-12)


def test_total_weight_sql_round_modes():
    payload = TotalWeightInput(
        width=DimensionInput(value=33, unit=LengthUnit.CM),
        height=DimensionInput(value=21, unit=LengthUnit.CM),
        gsm=80,
        qty=333,
        rounding_mode=RoundingMode.SQL_ROUND_2,
    )
    raw_total = (0.33 * 0.21 * 80 / 1000) * 333
    result_2 = calculate_total_weight(payload)
    result_4 = calculate_total_weight(payload.model_copy(update={"rounding_mode": RoundingMode.SQL_ROUND_4}))
    assert result_2.total_weight_kg == pytest.approx(round(raw_total + 1e-12, 2), abs=1e-12)
    # round_decimal uses floor(x*factor+0.5)
    assert result_4.total_weight_kg == pytest.approx(math.floor(raw_total * 10000 + 0.5) / 10000, abs=1e-12)


def test_reel_height_from_balance_cm_parity():
    # SQL: widthM=1m, heightM=(100*1000/100)/1=1000m => 100000cm
    result = calculate_reel_height_from_balance(
        ReelHeightFromBalanceInput(
            current_balance_kg=100,
            width=100,
            gsm=100,
            size_unit=LengthUnit.CM,
        )
    )
    assert result.height == 100000
    assert result.status == "unchanged"
    assert result.width == 100


def test_reel_height_from_balance_mm_and_inch():
    mm = calculate_reel_height_from_balance(
        ReelHeightFromBalanceInput(
            current_balance_kg=50, width=500, gsm=200, size_unit=LengthUnit.MM
        )
    )
    # widthM=0.5, heightM=(50*1000/200)/0.5=500m => 500000mm
    assert mm.height == 500000

    inch = calculate_reel_height_from_balance(
        ReelHeightFromBalanceInput(
            current_balance_kg=50, width=20, gsm=200, size_unit=LengthUnit.INCH
        )
    )
    # widthM=0.508, heightM=(250)/0.508=492.125984...m => /0.0254 = 19375.039...
    assert inch.height == 19375


def test_reel_height_from_balance_below_threshold_becomes_finished():
    result = calculate_reel_height_from_balance(
        ReelHeightFromBalanceInput(
            current_balance_kg=0.05,
            width=100,
            gsm=100,
            size_unit=LengthUnit.CM,
            minimum_stock_kg_threshold=0.1,
        )
    )
    assert result.height == 0
    assert result.width == 0
    assert result.status == "finished"


def test_reel_height_missing_inputs_returns_unchanged_zero_height():
    result = calculate_reel_height_from_balance(
        ReelHeightFromBalanceInput(current_balance_kg=0, width=100, gsm=100, size_unit=LengthUnit.CM)
    )
    assert result.height == 0
    assert result.status == "unchanged"

from app.schemas.calculations import ReelStatsInput
from app.services.calculations import calculate_reel_stats


def test_calculate_reel_stats_basic():
    res = calculate_reel_stats(ReelStatsInput(reel_width=24, reel_size_unit='inch', current_balance_kg=100, gsm=120, cut_width=20, cut_height=30, cut_unit='inch', target_qty=1000))
    assert res is not None
    assert res.ups == 1
    assert res.orientation in ('Normal','Rotated')
    assert res.sheets_per_piece >= 0
