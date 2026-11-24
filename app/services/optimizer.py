"""Roll slitting + cross-cutting optimizer using Google OR-Tools CP-SAT.

The model treats each order orientation as a lane family. A lane consumes
sheet-width plus inter-knife kerf; the roll edges consume configurable trim.
The roll's usable length is derived from available net paper weight when no
measured remaining length is supplied.
"""

from __future__ import annotations

import itertools
import math
from typing import Any

from ortools.sat.python import cp_model

from app.schemas.optimization import OptimizationRequest


_SCALE = 1000  # micron-scale integer constraints (1 mm = 1000 units)


def _quality_matches(order_quality: str, roll_quality: str) -> bool:
    return order_quality == "Any" or order_quality == roll_quality


def _roll_length_mm(roll: Any) -> float:
    if roll.available_length_mm is not None:
        return roll.available_length_mm
    width_m = roll.width_mm / 1000
    # kg * 1,000,000 / (GSM * width in metres) = length in mm
    return (roll.available_weight_kg * 1_000_000) / (roll.gsm * width_m)


def _compatible_subsets(orders: list[Any], max_groups: int) -> list[tuple[Any, ...]]:
    candidates = []
    for size in range(len(orders), 0, -1):
        for subset in itertools.combinations(orders, size):
            if len({round(o.gsm, 3) for o in subset}) != 1:
                continue
            qualities = {o.quality for o in subset if o.quality != "Any"}
            if len(qualities) <= 1:
                candidates.append(subset)
                if len(candidates) >= max_groups:
                    return candidates
    return candidates


def _orientations(order: Any, rotation_allowed: bool) -> list[dict[str, Any]]:
    result = [{
        "width": order.cutting_width_mm,
        "length": order.cutting_length_mm,
        "rotated": False,
    }]
    if rotation_allowed and order.grain == "Any Grain" and abs(order.cutting_width_mm - order.cutting_length_mm) > 1e-6:
        result.append({
            "width": order.cutting_length_mm,
            "length": order.cutting_width_mm,
            "rotated": True,
        })
    return result


def _evaluate_roll(orders: tuple[Any, ...], roll: Any, request: OptimizationRequest) -> dict[str, Any] | None:
    gsm = orders[0].gsm
    if any(not _quality_matches(o.quality, roll.quality) for o in orders):
        return None
    if abs(roll.gsm - gsm) > 0.001:
        return None

    length_mm = _roll_length_mm(roll)
    settings = request.settings
    trim = settings.edge_trim_mm
    kerf = settings.knife_kerf_mm
    usable_width = roll.width_mm - 2 * trim
    if usable_width <= 0 or length_mm <= 0:
        return None

    choices = []
    for oi, order in enumerate(orders):
        for orientation in _orientations(order, settings.rotation_allowed):
            # Each lane requires sheet width plus kerf for its right-hand cut.
            # Edge trim is accounted separately at both roll edges.
            lane_width_units = int(round((orientation["width"] + kerf) * _SCALE))
            usable_units = int(math.floor(usable_width * _SCALE))
            max_lanes = max(0, usable_units // max(1, lane_width_units))
            # Cross-cut kerf is paid between successive sheets, not after the last.
            per_lane = max(0, int(math.floor((length_mm + kerf) / (orientation["length"] + kerf))))
            if max_lanes and per_lane:
                choices.append({
                    "order_index": oi,
                    "width": orientation["width"],
                    "length": orientation["length"],
                    "rotated": orientation["rotated"],
                    "lane_width_units": lane_width_units,
                    "max_lanes": min(max_lanes, orders[oi].quantity),
                    "per_lane": per_lane,
                })
    if not choices:
        return None

    model = cp_model.CpModel()
    lane_vars = []
    produced_vars = []
    orientation_active = []
    for ci, choice in enumerate(choices):
        lane = model.new_int_var(0, choice["max_lanes"], f"lanes_{ci}")
        active = model.new_bool_var(f"orientation_active_{ci}")
        produced = model.new_int_var(0, orders[choice["order_index"]].quantity, f"produced_{ci}")
        model.add(lane <= choice["max_lanes"] * active)
        model.add(produced <= lane * choice["per_lane"])
        lane_vars.append(lane)
        orientation_active.append(active)
        produced_vars.append(produced)

    # A given order uses one orientation only, keeping the production instruction unambiguous.
    for oi, order in enumerate(orders):
        indexes = [i for i, c in enumerate(choices) if c["order_index"] == oi]
        model.add(sum(orientation_active[i] for i in indexes) <= 1)
        model.add(sum(produced_vars[i] for i in indexes) <= order.quantity)

    model.add(
        sum(lane_vars[i] * choices[i]["lane_width_units"] for i in range(len(choices)))
        <= int(math.floor(usable_width * _SCALE))
    )

    total_produced = sum(produced_vars)
    total_lanes = sum(lane_vars)
    # Fulfilment dominates. For equal output, prefer shorter sheet length
    # (less run-length waste) then more parallel lanes.
    # Using produced*length penalizes rotated orientations that create
    # more lanes but longer cuts (higher consumed length for same output).
    run_length_proxy = sum(
        produced_vars[i] * int(round(choices[i]["length"]))
        for i in range(len(choices))
    )
    model.maximize(total_produced * 10_000_000 + total_lanes * 10 - run_length_proxy)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = request.time_limit_seconds
    solver.parameters.num_search_workers = 8
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None

    lines = []
    produced_total = 0
    target_total = sum(o.quantity for o in orders)
    used_width_mm = 0.0
    max_run_mm = 0.0
    for oi, order in enumerate(orders):
        order_output = 0
        order_lanes = 0
        selected_orientation = None
        for ci, choice in enumerate(choices):
            if choice["order_index"] != oi:
                continue
            lanes = solver.value(lane_vars[ci])
            output = solver.value(produced_vars[ci])
            if lanes <= 0 or output <= 0:
                continue
            order_lanes += lanes
            order_output += output
            used_width_mm += lanes * (choice["width"] + kerf)
            run_length = min(length_mm, math.ceil(output / lanes) * choice["length"] + max(0, math.ceil(output / lanes) - 1) * kerf)
            max_run_mm = max(max_run_mm, run_length)
            selected_orientation = choice
        produced_total += order_output
        if order_lanes:
            c = selected_orientation
            lines.append({
                "orderId": order.id,
                "party": order.party,
                "segment": "Primary",
                "cuttingWidthMm": round(c["width"], 3),
                "cuttingLengthMm": round(c["length"], 3),
                "rotated": bool(c["rotated"]),
                "lanes": order_lanes,
                "target": order.quantity,
                "output": order_output,
                "shortfall": max(0, order.quantity - order_output),
                "fitStatus": "exact" if order_output == order.quantity else "shortfall",
            })

    if produced_total <= 0:
        return None

    # Net width used includes inter-lane kerf; edge trim is shown separately.
    width_consumed = min(roll.width_mm, used_width_mm + 2 * trim)
    side_cut_mm = max(0.0, roll.width_mm - width_consumed)
    produced_area_m2 = sum(
        line["output"] * line["cuttingWidthMm"] * line["cuttingLengthMm"]
        for line in lines
    ) / 1_000_000
    produced_weight = produced_area_m2 * gsm / 1000
    consumed_length = min(length_mm, max_run_mm)
    consumed_weight = consumed_length * (roll.width_mm / 1000) * gsm / 1_000_000
    consumed_weight = min(roll.available_weight_kg, consumed_weight)
    waste_weight = max(0.0, consumed_weight - produced_weight)
    waste_pct = (waste_weight / consumed_weight * 100) if consumed_weight else 0.0
    exact = produced_total == target_total
    waste_label = (
        "Zero Waste" if waste_pct <= 1 else
        "Low Waste" if waste_pct <= 10 else
        "Medium Waste" if waste_pct <= 25 else "High Waste"
    )
    decision = (
        "PROCEED TO PRODUCTION" if exact and waste_pct <= 10 else
        "ASK CUSTOMER APPROVAL" if exact else
        "PARTIAL FULFILMENT — REVIEW SHORTFALL"
    )

    return {
        "roll": {
            "id": roll.id, "rollNumber": roll.roll_number, "sourceType": roll.source_type,
            "quality": roll.quality, "gsm": roll.gsm, "widthMm": round(roll.width_mm, 3),
            "availableWeightKg": round(roll.available_weight_kg, 3),
            "availableLengthMm": round(length_mm, 3),
        },
        "matchOptions": [],
        "bestMatch": {
            "rollId": roll.id, "rollNumber": roll.roll_number, "sourceType": roll.source_type,
            "quality": roll.quality, "gsm": roll.gsm, "widthMm": round(roll.width_mm, 3),
            "producedWeightKg": round(produced_weight, 3),
            "wastePercent": round(waste_pct, 2), "wasteLabel": waste_label,
            "sideCutMm": round(side_cut_mm, 3),
        },
        "productionDecision": decision,
        "metrics": {
            "machineProduces": produced_total, "customerNeeds": target_total,
            "producedWeightKg": round(produced_weight, 3),
            "consumedWeightKg": round(consumed_weight, 3),
            "wasteWeightKg": round(waste_weight, 3),
            "sideCutMm": round(side_cut_mm, 3), "edgeTrimEachSideMm": round(trim, 3),
            "knifeKerfMm": round(kerf, 3),
            "sideCutInch": round(side_cut_mm / 25.4, 3),
            "usedWidthMm": round(used_width_mm, 3), "rollWidthMm": round(roll.width_mm, 3),
            "utilizationPercent": round(produced_area_m2 / max(1e-9, consumed_length * roll.width_mm / 1_000_000) * 100, 2),
            "wastePercent": round(waste_pct, 2),
        },
        "cuttingPlan": lines,
        "targetTotal": target_total, "selectedTotal": produced_total,
        "shortfall": max(0, target_total - produced_total),
        "isExactFit": exact, "canCreateSale": exact and waste_pct <= 10,
    }


def optimize(request: OptimizationRequest) -> dict[str, Any]:
    groups = []
    warnings: list[str] = []
    if not request.rolls:
        return {
            "groups": [],
            "summary": {"orders": len(request.orders), "rollsEvaluated": 0, "groupsFound": 0},
            "warnings": ["No active inventory rolls were supplied for optimization."],
        }

    subsets = _compatible_subsets(request.orders, request.max_groups)
    for subset in subsets:
        roll_results = []
        for roll in request.rolls:
            result = _evaluate_roll(subset, roll, request)
            if result:
                roll_results.append(result)
        if not roll_results:
            continue
        roll_results.sort(key=lambda item: (
            not item["isExactFit"], item["metrics"]["wastePercent"],
            -item["selectedTotal"], item["roll"]["availableWeightKg"],
        ))
        best = roll_results[0]
        best["matchOptions"] = [{
            "rollId": item["roll"]["id"], "rollNumber": item["roll"]["rollNumber"],
            "sourceType": item["roll"]["sourceType"], "widthMm": item["roll"]["widthMm"],
            "availableWeightKg": item["roll"]["availableWeightKg"],
            "wastePercent": item["metrics"]["wastePercent"],
            "wasteLabel": item["bestMatch"]["wasteLabel"],
        } for item in roll_results[:12]]
        best["groupId"] = f"G{len(groups) + 1}"
        best["groupLabel"] = f"{subset[0].quality if subset[0].quality != 'Any' else 'Any'} · {subset[0].gsm:g} GSM"
        best["orders"] = [{"id": o.id, "party": o.party, "quantity": o.quantity} for o in subset]
        best["orderCount"] = len(subset)
        groups.append(best)

    if not groups:
        warnings.append("No compatible active roll could produce any requested sheet for the supplied orders.")
    return {
        "groups": groups,
        "summary": {"orders": len(request.orders), "rollsEvaluated": len(request.rolls), "groupsFound": len(groups)},
        "warnings": warnings,
    }
