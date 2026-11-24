"""Golden parity tests for ZeroWaste pure helpers."""

import pytest

from app.schemas.calculations import LengthUnit
from app.services.zerowaste_helpers import (
    calc_available_length_cm,
    calc_sheets_from_weight,
    calc_total_weight_kg,
    calc_weight_per_sheet_kg,
    is_order_quality_match,
    normalize_order_quality,
    to_cm_value,
    to_mm_value,
)


def test_normalize_order_quality_parity():
    assert normalize_order_quality(None) == "Any"
    assert normalize_order_quality("") == "Any"
    assert normalize_order_quality("  any ") == "Any"
    assert normalize_order_quality(" SBS ") == "SBS"


def test_is_order_quality_match_parity():
    assert is_order_quality_match("Any", "SBS") is True
    assert is_order_quality_match("", "FBB") is True
    assert is_order_quality_match("SBS", "SBS") is True
    assert is_order_quality_match("SBS", "FBB") is False


def test_unit_helpers_parity():
    assert to_mm_value(10, LengthUnit.CM) == 100
    assert to_mm_value(1, LengthUnit.INCH) == 25.4
    assert to_cm_value(254, LengthUnit.MM) == 25.4


def test_calc_available_length_cm_parity():
    # 100kg, 100cm width, 100gsm: width_m=1 => (100*1000)/(1*100)*100 = 100000 cm
    length_cm = calc_available_length_cm(100, 100, LengthUnit.CM, 100)
    assert length_cm == pytest.approx(100000.0, abs=1e-9)


def test_weight_helpers_parity():
    # 1000mm x 1000mm x 100gsm = 0.1kg
    per_sheet = calc_weight_per_sheet_kg(1000, 1000, 100)
    assert per_sheet == pytest.approx(0.1, abs=1e-12)
    assert calc_total_weight_kg(1000, 1000, 100, 10) == pytest.approx(1.0, abs=1e-12)


def test_calc_sheets_from_weight_rounding_parity():
    # per sheet 0.1kg, weight 1.05 => 10.5 => Math.round => 10? JS Math.round(10.5)=11
    assert calc_sheets_from_weight(1000, 1000, 100, 1.05) == 11
    assert calc_sheets_from_weight(1000, 1000, 100, 1.04) == 10
    assert calc_sheets_from_weight(1000, 1000, 100, 0) == 0
