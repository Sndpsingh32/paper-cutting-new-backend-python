"""Strict-parity port of admin ZeroWasteOptimizer optimizeOrders.

This module intentionally mirrors the TS logic shape/order to reduce logic loss.
No DB access, no inventory mutation.
"""

from __future__ import annotations

import math
import random
import time
from typing import Any

from app.schemas.calculations import LengthUnit
from app.schemas.zerowaste import (
    OptimizationResult,
    StripLayout,
    ZeroWasteConfig,
    ZeroWasteOrderRow,
    ZeroWasteReel,
)
from app.services.zerowaste_helpers import (
    calc_available_length_cm,
    is_order_quality_match,
    to_cm_value,
    to_mm_value,
)


def _n(val: Any, default: float = 0.0) -> float:
    try:
        x = float(val)
        if math.isnan(x) or math.isinf(x):
            return default
        return x
    except Exception:
        return default


def _seeded_random(seed: int):
    current = int(seed)

    def rnd() -> float:
        nonlocal current
        current = (current * 16807) % 2147483647
        return (current - 1) / 2147483646

    return rnd


def _shuffle(arr: list[Any], rnd) -> list[Any]:
    for i in range(len(arr) - 1, 0, -1):
        j = int(math.floor(rnd() * (i + 1)))
        arr[i], arr[j] = arr[j], arr[i]
    return arr


def _order_to_dict(o: ZeroWasteOrderRow) -> dict[str, Any]:
    if hasattr(o, "model_dump"):
        return o.model_dump()
    return dict(o)


def _reel_to_dict(r: ZeroWasteReel) -> dict[str, Any]:
    if hasattr(r, "model_dump"):
        return r.model_dump(by_alias=True)
    return dict(r)


def optimize_orders(
    reel: ZeroWasteReel | dict[str, Any],
    orders: list[ZeroWasteOrderRow] | list[dict[str, Any]],
    seed: int = 42,
    original_orders: list[ZeroWasteOrderRow] | list[dict[str, Any]] | None = None,
    config: ZeroWasteConfig | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    cfg = ZeroWasteConfig.model_validate(config or {})
    rnd = _seeded_random(seed)
    reel_d = _reel_to_dict(reel) if not isinstance(reel, dict) else reel
    orders_d = [_order_to_dict(o) if not isinstance(o, dict) else o for o in orders]
    original_d = [_order_to_dict(o) if not isinstance(o, dict) else o for o in (original_orders or orders_d)]

    orig_map: dict[str, float] = {}
    for o in original_d:
        orig_map[str(o.get("id"))] = _n(o.get("qty"), 0)

    valid_orders = []
    for o in orders_d:
        oo = dict(o)
        oo["qty"] = str(oo.get("qty")) if oo.get("qty") not in (None, "") else "1000"
        if oo.get("reelSize") not in (None, "") and oo.get("cutSize") not in (None, "") and oo.get("gsm") not in (None, ""):
            valid_orders.append(oo)

    if not valid_orders:
        return []

    first_order = valid_orders[0]
    gsm = _n(first_order.get("gsm"), 0) or _n(reel_d.get("gsm"), 0)
    reel_width_mm = to_mm_value(_n(reel_d.get("width")), reel_d.get("sizeUnit", "cm"))
    avail_length_cm = calc_available_length_cm(_n(reel_d.get("currentBalanceKg")), _n(reel_d.get("width")), reel_d.get("sizeUnit", "cm"), gsm)

    candidate_heights: list[float] = []
    for o in valid_orders:
        h = to_mm_value(_n(o.get("cutSize")), o.get("cutSizeUnit", "mm"))
        candidate_heights.append(h)
    candidate_heights = [h for i, h in enumerate(candidate_heights) if h > 0 and h <= 5000 and h not in candidate_heights[:i]]

    ADJUSTMENT_TOLERANCE_MM = 25.0

    def matches_reel_quality(order: dict[str, Any]) -> bool:
        return is_order_quality_match(order.get("quality"), reel_d.get("quality"))

    def calc_for_set(master_h: float, target_orders: list[dict[str, Any]], is_random_mode: bool = False) -> list[dict[str, Any]]:
        master_cut_len_cm = to_cm_value(master_h, LengthUnit.MM)
        cuts_in_full_roll = math.floor(avail_length_cm / master_cut_len_cm) if master_cut_len_cm > 0 else 0
        if cuts_in_full_roll <= 0:
            return []

        remaining_qty_map_at_start: dict[str, float] = {}
        for o in orders_d:
            remaining_qty_map_at_start[str(o.get("id"))] = _n(o.get("qty"), 0)

        valid_orders_info: list[dict[str, Any]] = []
        for order in target_orders:
            if not matches_reel_quality(order):
                continue
            qty_in_map = remaining_qty_map_at_start.get(str(order.get("id")), 0)
            if qty_in_map <= 0:
                continue
            w = to_mm_value(_n(order.get("reelSize")), order.get("reelSizeUnit", "mm"))
            l = to_mm_value(_n(order.get("cutSize")), order.get("cutSizeUnit", "mm"))
            if w <= 0 or l <= 0:
                continue
            final_w, final_h = w, l
            grain = order.get("grain", "Any")
            if grain == "Long":
                if w > l:
                    final_w, final_h = l, w
            elif grain == "Short":
                if l > w:
                    final_w, final_h = l, w
            valid_orders_info.append({
                "order": order,
                "widthMm": final_w,
                "heightMm": final_h,
                "pcsPerCut": 1,
                "rotated": final_w != w,
                "qtyNeeded": qty_in_map,
            })

        if not valid_orders_info:
            return []
        if is_random_mode:
            _shuffle(valid_orders_info, rnd)

        patterns: list[dict[str, Any]] = []
        seen_at_leaf: set[str] = set()
        dfs_start = time.perf_counter()

        def dfs(idx: int, current_counts: list[int], current_used: float):
            if len(patterns) > cfg.MAX_DFS_PATTERNS:
                return
            if (time.perf_counter() - dfs_start) * 1000 > cfg.DFS_TIMEOUT_MS:
                return
            if current_used > reel_width_mm + 0.1:
                return
            if idx == len(valid_orders_info):
                if current_used > 0 and current_used <= reel_width_mm + 0.1:
                    key = "|".join(str(c) for c in current_counts)
                    if key in seen_at_leaf:
                        return
                    seen_at_leaf.add(key)
                    trim = reel_width_mm - current_used
                    used_percent = (current_used / reel_width_mm) * 100 if reel_width_mm else 0
                    local_score = 0
                    if used_percent >= 99:
                        local_score += 100000
                    elif used_percent >= 95:
                        local_score += 70000
                    if trim < 1:
                        local_score += 200000
                    elif trim >= cfg.TRIM_USEFUL_MIN_MM:
                        local_score += 10000
                    elif trim > 0:
                        local_score -= 80000
                    distinct_orders = sum(1 for c in current_counts if c > 0)
                    if distinct_orders >= 2:
                        local_score += 50000
                    patterns.append({"counts": list(current_counts), "usedWidth": current_used, "trim": trim, "score": local_score})
                return

            info = valid_orders_info[idx]
            sheets_per_strip = math.floor(avail_length_cm / (info["heightMm"] / 10)) if info["heightMm"] > 0 else 0
            max_by_width = math.floor(reel_width_mm / max(0.0001, (info["widthMm"] - ADJUSTMENT_TOLERANCE_MM)))
            max_strips = min(max_by_width, math.ceil(info["qtyNeeded"] / (sheets_per_strip or 1)) + 5)
            for c in range(0, max_strips + 1):
                if c == 0 or (current_used + c * info["widthMm"] <= reel_width_mm + 0.1):
                    current_counts.append(c)
                    dfs(idx + 1, current_counts, current_used + c * info["widthMm"])
                    current_counts.pop()

        dfs(0, [], 0.0)
        if not patterns:
            return []

        rated_patterns = []
        for p in patterns:
            local_remaining = dict(remaining_qty_map_at_start)
            tot_yield = 0
            for i, info in enumerate(valid_orders_info):
                count = p["counts"][i]
                if count <= 0:
                    continue
                h_cm = info["heightMm"] / 10
                for _k in range(count):
                    r_len = avail_length_cm
                    need = local_remaining.get(str(info["order"]["id"]), 0)
                    if need > 0:
                        use = min(need, math.floor(r_len / h_cm)) if h_cm > 0 else 0
                        r_len -= (use * h_cm)
                        local_remaining[str(info["order"]["id"])] = max(0, need - use)
                        tot_yield += use
                    for o in orders_d:
                        if not matches_reel_quality(o):
                            continue
                        o_need = local_remaining.get(str(o.get("id")), _n(o.get("qty"), 0))
                        if o_need > 0 and abs(to_mm_value(_n(o.get("reelSize")), o.get("reelSizeUnit", "mm")) - info["widthMm"]) <= ADJUSTMENT_TOLERANCE_MM:
                            o_h_cm = to_mm_value(_n(o.get("cutSize")), o.get("cutSizeUnit", "mm")) / 10
                            if o_h_cm > 0:
                                fill = min(o_need, math.floor(r_len / o_h_cm))
                                r_len -= (fill * o_h_cm)
                                local_remaining[str(o.get("id"))] = max(0, o_need - fill)
                                tot_yield += fill
                    tot_yield += math.floor(r_len / h_cm) if h_cm > 0 else 0
            total_req = sum(remaining_qty_map_at_start.values())
            unfill = sum(local_remaining.values())
            u_p = unfill / (total_req or 1)
            sscore = p["score"]
            if u_p > 0.05:
                sscore -= 120000
            sscore -= u_p * 10000
            rated_patterns.append({"p": p, "s": sscore})
        rated_patterns.sort(key=lambda x: x["s"], reverse=True)

        results: list[dict[str, Any]] = []
        for best_pattern in [x["p"] for x in rated_patterns[:10]]:
            strips: list[dict[str, Any]] = []
            local_remaining_qty_map = dict(remaining_qty_map_at_start)
            total_slits_in_pattern = sum(best_pattern["counts"])
            physical_slit_counter = 1

            for i, info in enumerate(valid_orders_info):
                count = best_pattern["counts"][i]
                if count <= 0:
                    continue
                strip_height_cm = info["heightMm"] / 10
                for _k in range(count):
                    rem_len_cm = avail_length_cm
                    physical_slit_header = f"[Slit {physical_slit_counter}/{total_slits_in_pattern}]"
                    segment_index = 1

                    primary_needed = local_remaining_qty_map.get(str(info["order"]["id"]), 0)
                    if primary_needed > 0:
                        usable = min(primary_needed, math.floor(rem_len_cm / strip_height_cm)) if strip_height_cm > 0 else 0
                        strips.append({
                            "orderId": info["order"]["id"],
                            "client": f"{physical_slit_header} Seg {physical_slit_counter}.{segment_index}: {info['order'].get('client') or 'Party'} (Primary)",
                            "clientName": info["order"].get("client") or "Party",
                            "reelSize": int(info["widthMm"]) if float(info["widthMm"]).is_integer() else info["widthMm"],
                            "cutSize": int(info["heightMm"]) if float(info["heightMm"]).is_integer() else info["heightMm"],
                            "count": 1,
                            "sheetsPerStrip": math.floor(avail_length_cm / strip_height_cm) if strip_height_cm > 0 else 0,
                            "totalSheets": int(usable),
                            "usableSheets": int(usable),
                            "requestedSheets": int(info["qtyNeeded"]),
                            "originalOrderQty": int(orig_map.get(str(info["order"]["id"]), info["qtyNeeded"])),
                            "excessSheets": 0,
                            "excessSheetsPercent": 0,
                            "isRotated": bool(info["rotated"]),
                            "mode": "Fixed",
                            "slitIndex": physical_slit_counter,
                        })
                        rem_len_cm -= (usable * strip_height_cm)
                        local_remaining_qty_map[str(info["order"]["id"])] = max(0, primary_needed - usable)
                        segment_index += 1

                    if rem_len_cm > 10:
                        for o in orders_d:
                            if not matches_reel_quality(o):
                                continue
                            o_need = local_remaining_qty_map.get(str(o.get("id")), _n(o.get("qty"), 0))
                            if o_need <= 0:
                                continue
                            o_width = to_mm_value(_n(o.get("reelSize")), o.get("reelSizeUnit", "mm"))
                            if abs(o_width - info["widthMm"]) <= ADJUSTMENT_TOLERANCE_MM:
                                o_h = to_mm_value(_n(o.get("cutSize")), o.get("cutSizeUnit", "mm"))
                                o_h_cm = o_h / 10
                                if o_h_cm > 0:
                                    fill = min(o_need, math.floor(rem_len_cm / o_h_cm))
                                    if fill > 0:
                                        strips.append({
                                            "orderId": o.get("id"),
                                            "client": f"{physical_slit_header} Seg {physical_slit_counter}.{segment_index}: {o.get('client') or 'Party'} (Adjust from Slit {physical_slit_counter})",
                                            "clientName": o.get("client") or "Party",
                                            "reelSize": int(info["widthMm"]) if float(info["widthMm"]).is_integer() else info["widthMm"],
                                            "cutSize": int(o_h) if float(o_h).is_integer() else o_h,
                                            "count": 0,
                                            "sheetsPerStrip": math.floor(avail_length_cm / o_h_cm),
                                            "totalSheets": int(fill),
                                            "usableSheets": int(fill),
                                            "requestedSheets": int(_n(o.get("qty"), 0)),
                                            "originalOrderQty": int(orig_map.get(str(o.get("id")), _n(o.get("qty"), 0))),
                                            "excessSheets": 0,
                                            "excessSheetsPercent": 0,
                                            "isRotated": False,
                                            "mode": "Fixed",
                                            "slitIndex": physical_slit_counter,
                                        })
                                        rem_len_cm -= (fill * o_h_cm)
                                        local_remaining_qty_map[str(o.get("id"))] = max(0, o_need - fill)
                                        segment_index += 1

                    if rem_len_cm > 10 and strips:
                        last = strips[-1]
                        extra = math.floor(rem_len_cm / (last["cutSize"] / 10)) if last["cutSize"] > 0 else 0
                        if extra > 0:
                            last["totalSheets"] += int(extra)
                            last["excessSheets"] = int(extra)
                            last["excessSheetsPercent"] = (extra / last["totalSheets"]) * 100 if last["totalSheets"] else 0
                    physical_slit_counter += 1

            total_usable = sum(s["usableSheets"] for s in strips)
            total_yield = sum(s["totalSheets"] for s in strips)
            if total_usable == 0:
                continue

            active_slit_widths = []
            processed_slit_ids = set()
            for s in strips:
                m = None
                import re
                mm = re.search(r"\[Slit (\d+)/\d+\]", str(s.get("client", "")))
                if mm and s.get("usableSheets", 0) > 0:
                    sid = int(mm.group(1))
                    if sid in processed_slit_ids:
                        continue
                    processed_slit_ids.add(sid)
                    active_slit_widths.append(_n(s.get("reelSize"), 0))
            used_width_calculated = sum(active_slit_widths)

            extra_sheets = total_yield - total_usable
            total_requested_now = sum(int(_n(o.get("qty"), 0)) for o in target_orders)
            trim_waste_mm = reel_width_mm - used_width_calculated
            t_waste_pct = (trim_waste_mm / reel_width_mm) * 100 if reel_width_mm else 0
            score = 1000
            all_order_widths_mm = [to_mm_value(_n(o.get("reelSize")), o.get("reelSizeUnit", "mm")) for o in valid_orders if _n(o.get("reelSize"), 0) > 0]
            trim_best_match_mm = 0.0
            trim_best_match_diff = float("inf")
            trim_is_adjustable = False
            for w in all_order_widths_mm:
                diff = abs(trim_waste_mm - w)
                if diff < trim_best_match_diff:
                    trim_best_match_diff = diff
                    trim_best_match_mm = w
                if diff <= ADJUSTMENT_TOLERANCE_MM and diff < trim_best_match_diff:
                    trim_best_match_diff = diff
                    trim_best_match_mm = w
                    trim_is_adjustable = True
            if trim_waste_mm > 1 and trim_waste_mm < ADJUSTMENT_TOLERANCE_MM + 50:
                for order in valid_orders:
                    order_width_mm = to_mm_value(_n(order.get("reelSize")), order.get("reelSizeUnit", "mm"))
                    expansion_needed = trim_waste_mm
                    slit_count = sum(best_pattern["counts"]) or 1
                    expansion_per_strip = expansion_needed / slit_count
                    if expansion_per_strip <= ADJUSTMENT_TOLERANCE_MM and expansion_per_strip > 0:
                        trim_is_adjustable = True
                        trim_best_match_mm = order_width_mm
                        break

            trim_matches_order_width = trim_best_match_diff <= cfg.TRIM_MATCH_TOLERANCE_MM or trim_is_adjustable
            trim_is_perfect = trim_waste_mm < 1
            is_usable_trim = trim_waste_mm >= cfg.TRIM_USEFUL_MIN_MM or trim_is_perfect or trim_matches_order_width
            if trim_is_perfect:
                score += 50000
            elif trim_matches_order_width:
                score += 20000
                score -= t_waste_pct * 5
            elif trim_waste_mm >= cfg.TRIM_USEFUL_MIN_MM:
                score += 10000
                score -= t_waste_pct * 10
            else:
                score -= 10000 + (t_waste_pct * 100)

            if total_yield >= total_requested_now:
                score += 5000
            if total_yield > 0:
                score -= (extra_sheets / total_yield) * 100
            unique_order_ids = {s["orderId"] for s in strips}
            if len(unique_order_ids) > 1:
                score += 25000 * len(unique_order_ids)
            if trim_is_perfect:
                score += 200000
            if len(unique_order_ids) == 1 and abs(total_yield - total_requested_now) <= (total_requested_now * 0.02):
                score += 5000
            if total_usable == 0:
                score -= 10000

            optimizations = []
            waste_reasons = []
            actionable_adjustment = None
            if trim_is_adjustable and trim_waste_mm >= 10:
                total_strips_count = len([s for s in strips if s["totalSheets"] > 0])
                if total_strips_count > 0:
                    adjustment_per_strip = trim_waste_mm / total_strips_count
                    optimizations.append(f"Slight expansion (~{adjustment_per_strip:.1f}mm per strip) can achieve Zero Waste")
                    first_active = next((s for s in strips if s["totalSheets"] > 0), None)
                    if first_active and first_active.get("orderId"):
                        orig_order = next((o for o in valid_orders if str(o.get("id")) == str(first_active.get("orderId"))), None)
                        is_inch = orig_order and orig_order.get("reelSizeUnit") == "inch"
                        is_cm = orig_order and orig_order.get("reelSizeUnit") == "cm"
                        target_width_mm = math.floor((first_active["reelSize"] + adjustment_per_strip) * 10) / 10
                        if is_inch:
                            label_target = f"{float(f'{(target_width_mm / 25.4):.2f}')}inch"
                        elif is_cm:
                            label_target = f"{float(f'{(target_width_mm / 10):.2f}')}cm"
                        else:
                            label_target = f"{target_width_mm:.1f}mm"
                        actionable_adjustment = {"orderId": first_active["orderId"], "adjustToWidthMm": target_width_mm, "label": f"Expand to {label_target}"}

            if (not actionable_adjustment) and (not trim_is_perfect):
                active_order_ids = {s["orderId"] for s in strips if s["totalSheets"] > 0}
                candidates = []
                for info in valid_orders_info:
                    gap = info["widthMm"] - trim_waste_mm
                    candidates.append({"info": info, "gap": gap, "isInLayout": info["order"]["id"] in active_order_ids})
                candidates = [c for c in candidates if c["gap"] > 0 and c["gap"] <= 28]
                candidates.sort(key=lambda c: (0 if c["isInLayout"] else 1, c["gap"]))
                if candidates:
                    info = candidates[0]["info"]
                    target_width_mm = math.floor(trim_waste_mm * 100) / 100
                    is_inch = info["order"].get("reelSizeUnit") == "inch"
                    label_target = f"{float(f'{(target_width_mm / 25.4):.3f}')}inch" if is_inch else f"{target_width_mm:.1f}mm"
                    original_width_label = f"{info['order'].get('cutSize')}{info['order'].get('cutSizeUnit')}" if info["rotated"] else f"{info['order'].get('reelSize')}{info['order'].get('reelSizeUnit')}"
                    actionable_adjustment = {"orderId": info["order"]["id"], "adjustToWidthMm": target_width_mm, "isWidthRotated": info["rotated"], "label": f"Fit extra slit by reducing {original_width_label} to {label_target}"}
                    score += 80000

            if (not actionable_adjustment) and trim_waste_mm > 10 and trim_waste_mm <= 53:
                active_strips = [s for s in strips if s["totalSheets"] > 0]
                if active_strips:
                    first_ord_info = next((vi for vi in valid_orders_info if str(vi["order"]["id"]) == str(active_strips[0]["orderId"])), None)
                    if first_ord_info:
                        add_total_mm = trim_waste_mm
                        current_width = first_ord_info["widthMm"]
                        new_width_mm = current_width + add_total_mm
                        is_inch = first_ord_info["order"].get("reelSizeUnit") == "inch"
                        dist = (trim_waste_mm / (25.4 if is_inch else 1))
                        unit = '"' if is_inch else 'mm'
                        actionable_adjustment = {"orderId": first_ord_info["order"]["id"], "adjustToWidthMm": new_width_mm, "isWidthRotated": first_ord_info["rotated"], "label": f"Distribute ~{dist:.2f}{unit} waste into layout for Zero Waste"}
                        score += 30000

            if not actionable_adjustment:
                active_strips = [s for s in strips if s["totalSheets"] > 0]
                if active_strips:
                    avg_width = sum(s["reelSize"] for s in active_strips) / len(active_strips)
                    unique_slit_count = len({re.search(r"\[Slit (\d+)/", str(s.get("client", ""))).group(1) if re.search(r"\[Slit (\d+)/", str(s.get("client", ""))) else "0" for s in active_strips})
                    next_slit_count = unique_slit_count + 1
                    reduction_per_strip = avg_width - (reel_width_mm / next_slit_count)
                    if reduction_per_strip > 0 and reduction_per_strip <= 25.4:
                        target_width = reel_width_mm / next_slit_count
                        optimizations.append(f"Reduce width by ~{reduction_per_strip:.1f}mm per strip ({(avg_width - reduction_per_strip):.1f}mm total) to fit {next_slit_count} strips and achieve Zero Waste")
                        if active_strips[0].get("orderId"):
                            orig_order = next((o for o in valid_orders if str(o.get("id")) == str(active_strips[0].get("orderId"))), None)
                            is_inch = orig_order and orig_order.get("reelSizeUnit") == "inch"
                            is_cm = orig_order and orig_order.get("reelSizeUnit") == "cm"
                            target_width_mm = math.floor(target_width * 10) / 10
                            if is_inch:
                                label_target = f"{float(f'{(target_width_mm / 25.4):.2f}')}inch"
                            elif is_cm:
                                label_target = f"{float(f'{(target_width_mm / 10):.2f}')}cm"
                            else:
                                label_target = f"{target_width_mm:.1f}mm"
                            actionable_adjustment = {"orderId": active_strips[0]["orderId"], "adjustToWidthMm": target_width_mm, "label": f"Reduce to {label_target}"}

            sorted_order_widths = sorted(all_order_widths_mm, reverse=True)
            for w in sorted_order_widths:
                if trim_waste_mm >= w:
                    extra_possible = math.floor(trim_waste_mm / w)
                    matching_order = next((o for o in valid_orders if to_mm_value(_n(o.get("reelSize")), o.get("reelSizeUnit", "mm")) == w), None)
                    if matching_order:
                        optimizations.append(f"Add {extra_possible} extra slit(s) of {matching_order.get('client') or 'Party'} ({w:.1f}mm) to utilize the side-cut")
                        break

            total_weight_kg = 0.0
            for s in strips:
                w = _n(s.get("reelSize"), 0)
                h = _n(s.get("cutSize"), 0)
                sheets = _n(s.get("totalSheets"), 0)
                segment_weight = (w * h * sheets * _n(gsm, 0)) / 1000000000
                total_weight_kg += segment_weight

            final_score = score + (50000 if trim_is_adjustable else 0)
            final_trim_pct = (trim_waste_mm / reel_width_mm) * 100 if reel_width_mm else 0
            results.append({
                "reel": reel_d,
                "orders": target_orders,
                "stripsLayout": strips,
                "totalReelWidthUsed": used_width_calculated,
                "reelWidth": reel_width_mm,
                "trimWasteMm": trim_waste_mm,
                "trimWastePercent": final_trim_pct,
                "trimIsUsable": is_usable_trim,
                "trimMatchesOrderWidth": trim_matches_order_width,
                "trimBestMatchMm": trim_best_match_mm,
                "trimIsAdjustableMatch": trim_is_adjustable,
                "lengthWasteSheets": int(extra_sheets),
                "lengthWastePercent": (extra_sheets / total_yield) * 100 if total_yield > 0 else 0,
                "totalOrderedSheets": int(total_requested_now),
                "rollYieldSheets": int(total_yield),
                "totalUsableSheets": int(total_usable),
                "totalWeightKg": f"{total_weight_kg:.2f}",
                "isZeroWaste": trim_waste_mm < 10,
                "approvalNeeded": trim_waste_mm >= 10 and final_trim_pct <= 15,
                "wasteCategory": "zero" if trim_waste_mm < 10 else ("low" if final_trim_pct < 5 else "high"),
                "recommendation": "Proceed to Production" if final_trim_pct < 1 else "Ask Customer Approval",
                "optimizations": optimizations,
                "wasteReasons": waste_reasons,
                "actionableAdjustment": actionable_adjustment,
                "score": final_score,
            })
        return results

    all_candidates: list[dict[str, Any]] = []
    monte_carlo_iterations = 20 if len(valid_orders) <= 2 else 40 if len(valid_orders) <= 4 else 60
    for _ in range(monte_carlo_iterations):
        master_h = candidate_heights[int(math.floor(rnd() * len(candidate_heights)))] if candidate_heights else None
        if not master_h:
            continue
        shuffled = list(valid_orders)
        _shuffle(shuffled, rnd)
        if rnd() > 0.5 and len(shuffled) > 1:
            shuffled = shuffled[: int(math.floor(rnd() * len(shuffled))) + 1]
        all_candidates.extend(calc_for_set(master_h, shuffled, True))
        all_candidates.extend(calc_for_set(master_h, [shuffled[0]], True))

    for master_h in candidate_heights:
        for order in valid_orders:
            all_candidates.extend(calc_for_set(master_h, [order]))
        if len(valid_orders) > 1:
            all_candidates.extend(calc_for_set(master_h, valid_orders))

    all_candidates.sort(key=lambda a: a.get("score", 0), reverse=True)

    def get_hash(opt: dict[str, Any]) -> str:
        return "|".join(sorted(f"{s.get('orderId')}_{s.get('count')}_{s.get('reelSize')}" for s in opt.get("stripsLayout", [])))

    seen_hashes = set()
    top5 = []
    for opt in all_candidates:
        hsh = get_hash(opt)
        if hsh in seen_hashes:
            continue
        seen_hashes.add(hsh)
        top5.append(opt)
        if len(top5) >= 5:
            break

    if not top5:
        return [{
            "reel": reel_d, "orders": orders_d, "stripsLayout": [], "totalReelWidthUsed": 0, "reelWidth": reel_width_mm,
            "trimWasteMm": reel_width_mm, "trimWastePercent": 100, "trimIsUsable": False, "trimMatchesOrderWidth": False, "trimBestMatchMm": 0,
            "lengthWasteSheets": 0, "lengthWastePercent": 0, "totalOrderedSheets": int(sum(_n(o.get("qty"), 0) for o in orders_d)),
            "rollYieldSheets": 0, "totalUsableSheets": 0, "totalWeightKg": "0.00", "isZeroWaste": False, "approvalNeeded": False,
            "wasteCategory": "high", "recommendation": "Reject & Re-optimize", "optimizations": [], "wasteReasons": ["Dimensions mismatch"],
            "score": -999, "cannotFit": True, "cannotFitReason": "No suitable layout found for these dimensions."
        }]

    final_results = []
    for opt in top5:
        primary_unit = orders_d[0].get("reelSizeUnit", "mm") if orders_d else "mm"
        if primary_unit == "inch":
            side_cut_str = f"{float(f'{(opt['trimWasteMm'] / 25.4):.2f}'):g}\""
        elif primary_unit == "cm":
            side_cut_str = f"{float(f'{(opt['trimWasteMm'] / 10):.2f}'):g} cm"
        else:
            side_cut_str = f"{opt['trimWasteMm']:.1f} mm"
        combined_waste = opt["trimWastePercent"]
        waste_category = "high"
        recommendation = opt.get("recommendation")
        if opt.get("isZeroWaste") or opt.get("trimWasteMm", 0) < 10:
            waste_category = "zero"
            recommendation = "Proceed to Production"
        elif opt.get("trimMatchesOrderWidth"):
            waste_category = "low"
            recommendation = f"Proceed: Standard Side-cut ({side_cut_str}) produced"
        elif combined_waste <= 5:
            waste_category = "low"
            recommendation = "Proceed to Production"
        elif combined_waste <= 40:
            waste_category = "medium"
            recommendation = "Ask Customer Approval"
        else:
            waste_category = "high"
            recommendation = "Reject & Re-optimize"

        can_fit = not (combined_waste > 40 and not opt.get("trimIsUsable"))
        is_partial_reel = (_n(reel_d.get("currentBalanceKg"), 0) < _n(reel_d.get("totalWeightKg"), 0)) and (_n(reel_d.get("totalWeightKg"), 0) > 0)
        is_dead_zone = opt.get("trimWasteMm", 0) > 20 and opt.get("trimWasteMm", 0) < 450

        if "Adjust widths" in str(opt.get("recommendation", "")) or "Auto-Optimized" in str(opt.get("recommendation", "")) or opt.get("isZeroWaste"):
            recommendation = opt.get("recommendation")

        item = {
            **opt,
            "wasteCategory": waste_category,
            "recommendation": "Proceed to Production" if "Perfect Single Order Fit" in (opt.get("optimizations") or []) else recommendation,
            "score": _n(opt.get("score"), 0) + (1000 if is_partial_reel else 0) + (-50000 if is_dead_zone else 0),
            "cannotFit": not can_fit,
            "cannotFitReason": "" if can_fit else f"Reject Roll: Waste is extremely high ({combined_waste:.1f}%).",
            "isDeadZone": is_dead_zone,
        }
        if item.get("actionableAdjustment") is None:
            item.pop("actionableAdjustment", None)
        final_results.append(item)

    return final_results


async def genetic_optimize(
    reels: list[ZeroWasteReel] | list[dict[str, Any]],
    orders: list[ZeroWasteOrderRow] | list[dict[str, Any]],
    seed: int = 42,
    config: ZeroWasteConfig | dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Async parity port of admin geneticOptimize.

    Uses optimize_orders internally (deterministic with seed-derived per-call seeds are
    not used; we mirror TS by passing a deterministic rnd and a local cache keyed by
    reel+orders signature).
    """
    cfg = ZeroWasteConfig.model_validate(config or {})
    rnd = _seeded_random(seed)
    reels_d = [_reel_to_dict(r) if not isinstance(r, dict) else dict(r) for r in reels]
    orders_d = [_order_to_dict(o) if not isinstance(o, dict) else dict(o) for o in orders]

    cache: dict[str, list[dict[str, Any]]] = {}

    def cache_key(r: dict[str, Any], ords: list[dict[str, Any]], original: list[dict[str, Any]] | None = None) -> str:
        base = f"{r.get('_id') or r.get('id')}:"
        items = sorted(ords, key=lambda x: str(x.get('id', '')))
        base += "|".join(f"{o.get('id')}_{o.get('qty')}_{o.get('reelSize')}_{o.get('cutSize')}_{o.get('gsm')}_{o.get('quality')}" for o in items)
        return base

    def get_cached_optimization(r: dict[str, Any], ords: list[dict[str, Any]], original: list[dict[str, Any]] | None = None):
        key = cache_key(r, ords, original)
        if key in cache:
            return cache[key]
        res = optimize_orders(r, ords, seed=42, original_orders=original or orders_d, config=cfg)
        cache[key] = res
        return res

    population_size = 80
    generations = 30

    sorted_orders = sorted(list(orders_d), key=lambda a: _n(a.get("qty"), 0), reverse=True)

    orders_by_width: dict[str, list[dict[str, Any]]] = {}
    for o in sorted_orders:
        width_key = f"{o.get('reelSize')}_{o.get('reelSizeUnit')}"
        orders_by_width.setdefault(width_key, []).append(o)

    total_order_width_mm = sum(to_mm_value(_n(o.get("reelSize"), 0), o.get("reelSizeUnit", "mm")) for o in sorted_orders)

    def reel_width_mm(r):
        return to_mm_value(_n(r.get("width"), 0), r.get("sizeUnit", "cm"))

    sorted_reels = sorted(list(reels_d), key=lambda r: (0 if reel_width_mm(r) >= total_order_width_mm else 1, reel_width_mm(r)))

    width_groups = sorted(list(orders_by_width.values()), key=lambda g: sum(_n(o.get("qty"), 0) for o in g), reverse=True)

    population = []
    for _ in range(population_size):
        shuffled_groups = [sorted(list(g), key=lambda _x: rnd() - 0.5) for g in width_groups]
        shuffled_orders = [o for g in shuffled_groups for o in g]
        shuffled_reels = sorted(list(sorted_reels), key=lambda _r: rnd() * 0.3 - 0.15)
        population.append({"reels": shuffled_reels, "orders": shuffled_orders})

    async def get_score(solution: dict[str, Any]):
        current_orders = list(solution["orders"])
        sequence = []
        orders_at_step = []

        if len(current_orders) > 1:
            smallest_viable = next((r for r in solution["reels"] if reel_width_mm(r) >= total_order_width_mm), None)
            if smallest_viable:
                combined_results = get_cached_optimization(smallest_viable, current_orders, orders_d)
                combined_best = None
                for res in combined_results:
                    if res.get("cannotFit"):
                        continue
                    if len({s.get("orderId") for s in res.get("stripsLayout", [])}) != len(current_orders):
                        continue
                    if combined_best is None or _n(res.get("score"), 0) > _n(combined_best.get("score"), 0):
                        combined_best = res
                if combined_best:
                    all_fulfilled = True
                    for o in current_orders:
                        produced = sum(_n(s.get("usableSheets"), 0) for s in combined_best.get("stripsLayout", []) if str(s.get("orderId")) == str(o.get("id")))
                        if produced < _n(o.get("qty"), 0) * 0.85:
                            all_fulfilled = False
                            break
                    if all_fulfilled:
                        orders_at_step.append(list(current_orders))
                        sequence.append(combined_best)
                        current_orders = []
                        return {"sequence": sequence, "score": _n(combined_best.get("score"), 0) + 500000}

        for r in solution["reels"][:5]:
            results = get_cached_optimization(r, current_orders, orders_d)
            best = None
            for res in results:
                if res.get("cannotFit"):
                    continue
                if best is None or _n(res.get("score"), 0) > _n(best.get("score"), 0):
                    best = res

            if best and best.get("isDeadZone") and len(current_orders) > 1:
                for i in range(min(len(current_orders), 3)):
                    reduced_orders = [o for idx, o in enumerate(current_orders) if idx != i]
                    reduced_results = get_cached_optimization(r, reduced_orders, orders_d)
                    reduced_best = None
                    for res in reduced_results:
                        if res.get("cannotFit"):
                            continue
                        if reduced_best is None or _n(res.get("score"), 0) > _n(reduced_best.get("score"), 0):
                            reduced_best = res
                    if reduced_best and (not reduced_best.get("isDeadZone")) and _n(reduced_best.get("score"), 0) > _n(best.get("score"), 0):
                        best = dict(reduced_best)
                        removed = current_orders[i]
                        strips = list(best.get("stripsLayout", []))
                        strips.append({
                            "orderId": removed.get("id"),
                            "client": f"{removed.get('client') or 'Party'} (Next Roll)",
                            "reelSize": to_mm_value(_n(removed.get("reelSize"), 0), removed.get("reelSizeUnit", "mm")),
                            "cutSize": to_mm_value(_n(removed.get("cutSize"), 0), removed.get("cutSizeUnit", "mm")),
                            "count": 0, "sheetsPerStrip": 0, "totalSheets": 0, "usableSheets": 0,
                            "requestedSheets": int(_n(removed.get("qty"), 0)),
                            "originalOrderQty": int(_n(removed.get("qty"), 0)),
                            "excessSheets": 0, "excessSheetsPercent": 0, "isRotated": False, "mode": "Skip",
                        })
                        best["stripsLayout"] = strips
                        break

            if not best:
                break
            orders_at_step.append(list(current_orders))
            sequence.append(best)
            remaining = []
            for o in current_orders:
                sheets_prod = sum(_n(s.get("usableSheets"), 0) for s in best.get("stripsLayout", []) if str(s.get("orderId")) == str(o.get("id")))
                if sheets_prod < _n(o.get("qty"), 0):
                    rem = _n(o.get("qty"), 0) - sheets_prod
                    rem_str = str(int(rem)) if float(rem).is_integer() else str(rem)
                    remaining.append({**o, "qty": rem_str})
            current_orders = remaining
            if not current_orders:
                break

        score = 0
        for seq_idx, res in enumerate(sequence):
            pending_snapshot = orders_at_step[seq_idx] if seq_idx < len(orders_at_step) else []
            trim = _n(res.get("trimWasteMm"), 0)
            reel_width = _n(res.get("reelWidth"), 0)
            used_percent = ((reel_width - trim) / reel_width) * 100 if reel_width else 0
            if used_percent >= 95:
                score += 50000
            elif used_percent >= 90:
                score += 30000
            elif used_percent >= 80:
                score += 10000
            if trim <= 20:
                score += 200000
            elif 20 < trim < 450:
                score -= 50000 + (trim * 100)
            elif trim >= 450:
                score += 5000
            order_count = len({s.get("orderId") for s in res.get("stripsLayout", [])})
            score += order_count * 5000
            strip_counts_by_order = {}
            for s in res.get("stripsLayout", []):
                if _n(s.get("totalSheets"), 0) > 0:
                    oid = str(s.get("orderId"))
                    strip_counts_by_order[oid] = strip_counts_by_order.get(oid, 0) + 1
            for count in strip_counts_by_order.values():
                if count >= 2:
                    score += count * 60000
            width_counts = {}
            for s in res.get("stripsLayout", []):
                if _n(s.get("totalSheets"), 0) > 0:
                    w = _n(s.get("reelSize"), 0)
                    width_counts[w] = width_counts.get(w, 0) + 1
            for count in width_counts.values():
                if count >= 2:
                    score += count * 20000
            if order_count > 1 and pending_snapshot:
                all_fulfilled = True
                for o in pending_snapshot:
                    produced = sum(_n(s.get("usableSheets"), 0) for s in res.get("stripsLayout", []) if str(s.get("orderId")) == str(o.get("id")))
                    if produced < _n(o.get("qty"), 0) * 0.90:
                        all_fulfilled = False
                        break
                if all_fulfilled:
                    score += 350000
                else:
                    score += 50000
            if order_count == 1:
                strips = res.get("stripsLayout", [])
                if strips:
                    total_usable_in_roll = sum(_n(s.get("usableSheets"), 0) for s in strips)
                    original_qty = _n(strips[0].get("originalOrderQty"), 0)
                    if total_usable_in_roll >= original_qty * 0.95:
                        score += 200000
        return {"sequence": sequence, "score": score}

    best_final_sequence = []
    best_final_score = -10**18

    for _gen in range(generations):
        scored_population = []
        for sol in population:
            seq_score = await get_score(sol)
            if seq_score["score"] > best_final_score:
                best_final_score = seq_score["score"]
                best_final_sequence = seq_score["sequence"]
            scored_population.append({"sol": sol, "score": seq_score["score"]})

        selected = [x["sol"] for x in sorted(scored_population, key=lambda x: x["score"], reverse=True)[:5]]
        next_gen = list(selected)
        while len(next_gen) < population_size:
            p1 = selected[int(math.floor(rnd() * len(selected)))]
            p2 = selected[int(math.floor(rnd() * len(selected)))]
            child_reels = list(p1["reels"][:1]) + list(p2["reels"][1:])
            child_orders = sorted(list(p1["orders"]), key=lambda _x: rnd() - 0.5) if rnd() < 0.3 else list(p1["orders"])
            next_gen.append({"reels": child_reels, "orders": child_orders})
        population = next_gen

    return best_final_sequence


def simulate_fulfillment(best_opt: dict, orders: list[dict], strip_modes: list[dict] | None = None) -> dict:
    """Read-only fulfillment simulation - logical ownership for UI-stateful modes."""
    modes = {int(m.get("strip_idx", m.get("stripIdx", -1))): m for m in (strip_modes or [])}
    layout = list(best_opt.get("stripsLayout") or best_opt.get("strips_layout") or [])
    gsm = float((best_opt.get("reel") or {}).get("gsm") or 0)
    next_orders = []
    order_results = []
    progress = False
    total_output_sheets = 0
    total_weight_kg = 0.0

    # total output/weight across all strips
    for idx, s in enumerate(layout):
        m = modes.get(idx, {})
        if m.get("is_skipped") or m.get("isSkipped"):
            sheets = 0
        elif m.get("manual_sheets") is not None or m.get("manualSheets") is not None:
            sheets = int(m.get("manual_sheets", m.get("manualSheets")) or 0)
        elif m.get("is_full") or m.get("isFull"):
            sheets = int(s.get("totalSheets") or 0)
        else:
            sheets = int(s.get("usableSheets") or 0)
        total_output_sheets += sheets
        # weight: (w_mm * h_mm * gsm * sheets) / 1_000_000_000
        w_mm = float(s.get("reelSize") or 0)
        h_mm = float(s.get("cutSize") or 0)
        total_weight_kg += (w_mm * h_mm * gsm * sheets) / 1_000_000_000

    for o in orders:
        oid = o.get("id")
        order_strips = [(i, s) for i, s in enumerate(layout) if s.get("orderId") == oid]
        has_skipped = any(bool((modes.get(i, {}).get("is_skipped") or modes.get(i, {}).get("isSkipped"))) for i, _ in order_strips)
        produced = 0
        for i, s in order_strips:
            m = modes.get(i, {})
            if m.get("is_skipped") or m.get("isSkipped"):
                continue
            if m.get("manual_sheets") is not None or m.get("manualSheets") is not None:
                produced += int(m.get("manual_sheets", m.get("manualSheets")) or 0)
            elif m.get("is_full") or m.get("isFull"):
                produced += int(s.get("totalSheets") or 0)
            else:
                produced += int(s.get("usableSheets") or 0)
        qty = int(float(o.get("qty") or 0))
        remaining = max(0, qty - produced)
        fulfilled = remaining <= 0 or has_skipped
        order_results.append({"order_id": oid, "produced": produced, "remaining": remaining, "fulfilled": fulfilled, "skipped": has_skipped})
        if not fulfilled:
            nxt = dict(o)
            nxt["qty"] = str(remaining)
            nxt["weightKg"] = ""
            next_orders.append(nxt)
            if produced > 0:
                progress = True
        else:
            progress = True

    skipped_width_mm = sum(float(s.get("reelSize") or 0) for i, s in enumerate(layout) if (modes.get(i, {}).get("is_skipped") or modes.get(i, {}).get("isSkipped")))
    reel_width_mm = float(best_opt.get("reelWidth") or 0)
    trim_waste_mm = float(best_opt.get("trimWasteMm") or 0)
    effective_trim_waste_mm = trim_waste_mm + skipped_width_mm
    effective_trim_waste_percent = (effective_trim_waste_mm / reel_width_mm * 100) if reel_width_mm > 0 else 0.0
    return {
        "order_results": order_results,
        "next_orders": next_orders,
        "progress": progress,
        "total_output_sheets": total_output_sheets,
        "total_weight_kg": total_weight_kg,
        "skipped_width_mm": skipped_width_mm,
        "effective_trim_waste_mm": effective_trim_waste_mm,
        "effective_trim_waste_percent": effective_trim_waste_percent,
        "effective_is_zero_waste": effective_trim_waste_mm == 0,
    }


def build_client_share_summary(phone: str, client_name: str, orders: list[dict], group_results: list[dict], selected_roll_indices: dict[str, int]) -> dict:
    def to_mm(val, unit):
        try: v = float(val)
        except: return 0.0
        u = str(unit or 'mm').lower()
        if u == 'inch': return v * 25.4
        if u == 'cm': return v * 10
        return v
    def calc_w(wmm,hmm,gsm,sheets): return (wmm*hmm*float(gsm or 0)*float(sheets or 0))/1_000_000_000
    msg = f"*For customer- {client_name}*\n\n*Required order-*\n"
    for idx,o in enumerate(orders):
        wMm=to_mm(o.get('reelSize'), o.get('reelSizeUnit')); hMm=to_mm(o.get('cutSize'), o.get('cutSizeUnit')); gsm=float(o.get('gsm') or 0); qty=int(float(o.get('qty') or 0))
        weight=calc_w(wMm,hMm,gsm,qty)
        msg += f"{idx+1}) {o.get('reelSize')}{o.get('reelSizeUnit')} x {o.get('cutSize')}{o.get('cutSizeUnit')}- {int(gsm) if gsm.is_integer() else gsm} Gsm\n{qty:,} sheets or {weight:.2f} kg\n\n"
    msg += "*Available order-*\n"
    for idx,o in enumerate(orders):
        full_first=0; full_last=0; usable_last=0; first_last=0; has_short=False
        valid=[]
        for g in group_results:
            group=g.get('group',{}); roll_opts=g.get('rollOptions',[])
            if any(str(ord.get('id'))==str(o.get('id')) for ord in group.get('orders',[])) and roll_opts:
                valid.append(g)
        for gi,g in enumerate(valid):
            group=g.get('group',{}); roll_opts=g.get('rollOptions',[])
            sel=int(selected_roll_indices.get(group.get('key',''),0) or 0)
            best = roll_opts[sel] if sel < len(roll_opts) else roll_opts[0]
            strips=[s for s in best.get('stripsLayout',[]) if str(s.get('orderId'))==str(o.get('id'))]
            full=sum(int(s.get('totalSheets') or 0) for s in strips)
            usable=sum(int(s.get('usableSheets') or 0) for s in strips)
            if gi < len(valid)-1: full_first += full
            else:
                full_last=full; usable_last=usable; first_last=int(strips[0].get('totalSheets') or 0) if strips else 0; has_short=len(strips)>1
        req=int(float(o.get('qty') or 0))
        wMm=to_mm(o.get('reelSize'), o.get('reelSizeUnit')); hMm=to_mm(o.get('cutSize'), o.get('cutSizeUnit')); gsm=float(o.get('gsm') or 0)
        if len(valid)>1:
            opt1=full_first+full_last; opt2=full_first; l1='(Full — All Rolls Used)'; l2='(Save Last Roll)'
        elif len(valid)==1:
            if has_short: opt1=full_last; opt2=first_last; l1='(Full Production)'; l2='(Customer Accepted Reduced — Skip Strip)'
            else: opt1=usable_last; opt2=full_last; l1='(Fixed Mode)'; l2='(Full Mode)'
        else:
            opt1=opt2=0; l1=l2=''
        def fmt(qty,diff):
            if qty==0 and req>0: return '0'
            if diff==0: return f"{req} (Exact)"
            return f"{req} - {abs(diff)} = {qty:,}" if diff<0 else f"{req} + {diff} = {qty:,}"
        msg += f"{idx+1}) {o.get('reelSize')}{o.get('reelSizeUnit')} x {o.get('cutSize')}{o.get('cutSizeUnit')}- {int(gsm) if gsm.is_integer() else gsm} Gsm\nAvailable quantity-\n"
        if len(valid)==0: msg += "No rolls assigned yet.\n\n"
        else:
            msg += f"Option 1 {l1}: {fmt(opt1,opt1-req)} sheets ({calc_w(wMm,hMm,gsm,opt1):.2f} kg)\n"
            msg += f"Option 2 {l2}: {fmt(opt2,opt2-req)} sheets ({calc_w(wMm,hMm,gsm,opt2):.2f} kg)\n\n"
    msg += "_Generated by JAIN TRADE LINKS Smart System_"
    return {"message": msg}
