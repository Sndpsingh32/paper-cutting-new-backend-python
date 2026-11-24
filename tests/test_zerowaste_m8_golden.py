import json
from pathlib import Path
from app.services.zerowaste_optimizer import optimize_orders

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_m8_golden.json"


def _load(): return json.loads(GOLDEN.read_text())


def test_m8_adjustable_golden():
    gold = _load()["adjustable"]
    reel = {"_id":"r1","reelNo":"R1","width":24,"sizeUnit":"inch","gsm":120,"quality":"SBS","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    order = {"id":"o1","client":"A","quality":"SBS","gsm":"120","reelSize":"20.2","reelSizeUnit":"inch","cutSize":"30","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"500","grain":"Any","weightKg":""}
    res = optimize_orders(reel, [order], seed=42)
    assert json.loads(json.dumps(res)) == gold


def test_m8_grain_short_golden():
    gold = _load()["grain_short"]
    reel = {"_id":"r1","reelNo":"R1","width":24,"sizeUnit":"inch","gsm":120,"quality":"SBS","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    order = {"id":"o1","client":"A","quality":"SBS","gsm":"120","reelSize":"30","reelSizeUnit":"inch","cutSize":"20","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"100","grain":"Short","weightKg":""}
    res = optimize_orders(reel, [order], seed=11)
    assert json.loads(json.dumps(res)) == gold


def test_m8_quality_any_golden():
    gold = _load()["quality_any"]
    reel = {"_id":"r1","reelNo":"R1","width":24,"sizeUnit":"inch","gsm":100,"quality":"FBB","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    order = {"id":"o1","client":"A","quality":"Any","gsm":"100","reelSize":"20","reelSizeUnit":"inch","cutSize":"30","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"200","grain":"Any","weightKg":""}
    res = optimize_orders(reel, [order], seed=3)
    assert json.loads(json.dumps(res)) == gold
