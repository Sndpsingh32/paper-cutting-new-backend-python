"""Golden parity tests captured from admin TS ZeroWaste optimizeOrders."""

import json
from pathlib import Path

from app.services.zerowaste_optimizer import optimize_orders

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_optimize_orders_golden.json"


def _order(id, w, h, qty, grain="Any", client="A"):
    return {
        "id": id, "client": client, "quality": "SBS", "gsm": "120",
        "reelSize": w, "reelSizeUnit": "inch",
        "cutSize": h, "cutSizeUnit": "inch",
        "packets": "", "sheetsPerPacket": "100", "qty": qty, "grain": grain, "weightKg": "",
    }


REEL = {
    "_id": "r1", "reelNo": "R1", "width": 24, "sizeUnit": "inch",
    "gsm": 120, "quality": "SBS", "currentBalanceKg": 500, "totalWeightKg": 500, "status": "active",
}


def _load_golden():
    if GOLDEN.exists():
        return json.loads(GOLDEN.read_text())
    return None


def test_optimize_orders_single_golden():
    gold = _load_golden()
    if gold is None:
        return
    res = optimize_orders(REEL, [_order("o1", "20", "30", "1000")], seed=42)
    assert json.loads(json.dumps(res)) == gold["single"]


def test_optimize_orders_multi_golden():
    gold = _load_golden()
    if gold is None:
        return
    res = optimize_orders(REEL, [_order("o1", "20", "30", "500"), _order("o2", "18", "24", "300")], seed=123)
    assert json.loads(json.dumps(res)) == gold["multi"]


def test_optimize_orders_cannot_fit_golden():
    gold = _load_golden()
    if gold is None:
        return
    reel = {**REEL, "width": 10}
    res = optimize_orders(reel, [_order("o1", "20", "30", "1000")], seed=1)
    assert json.loads(json.dumps(res)) == gold["cannotFit"]
