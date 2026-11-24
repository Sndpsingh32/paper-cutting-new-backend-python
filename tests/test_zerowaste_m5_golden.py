import json
from pathlib import Path
from app.services.zerowaste_optimizer import optimize_orders

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_m5_patti_golden.json"

def test_m5_patti_golden():
    gold = json.loads(GOLDEN.read_text())["patti"]
    reel = {"_id":"p1","reelNo":"SHT-1-STK","isPattiStock":True,"width":24,"sizeUnit":"inch","gsm":120,"quality":"SBS","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    order = {"id":"o1","client":"A","quality":"SBS","gsm":"120","reelSize":"20","reelSizeUnit":"inch","cutSize":"30","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"1000","grain":"Any","weightKg":""}
    res = optimize_orders(reel, [order], seed=42)
    assert json.loads(json.dumps(res)) == gold
