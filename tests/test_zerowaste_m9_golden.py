import json
from pathlib import Path
from app.services.zerowaste_optimizer import optimize_orders

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_m9_golden.json"


def _load():
    return json.loads(GOLDEN.read_text())


def _reel(**kw):
    base = {"_id":"r1","reelNo":"R1","width":24,"sizeUnit":"inch","gsm":120,"quality":"SBS","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    base.update(kw)
    return base


def _order(**kw):
    base = {"id":"o1","client":"A","quality":"SBS","gsm":"120","reelSize":"20","reelSizeUnit":"inch","cutSize":"30","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"1000","grain":"Any","weightKg":""}
    base.update(kw)
    return base


def test_m9_prod_36_two_orders_golden():
    gold = _load()["prod_36_two_orders"]
    res = optimize_orders(
        _reel(_id="r36", reelNo="R36", width=36, gsm=230, quality="FBB"),
        [_order(id="o1", client="P1", gsm="230", quality="FBB", reelSize="18", cutSize="24", qty="2000"), _order(id="o2", client="P2", gsm="230", quality="FBB", reelSize="18", cutSize="36", qty="1500")],
        seed=42,
    )
    assert json.loads(json.dumps(res)) == gold


def test_m9_prod_narrow_adjust_golden():
    gold = _load()["prod_narrow_adjust"]
    res = optimize_orders(_reel(_id="r25", reelNo="R25", width=25, gsm=180, quality="SBS"), [_order(id="o1", client="X", gsm="180", quality="SBS", reelSize="22", cutSize="28", qty="800")], seed=42)
    assert json.loads(json.dumps(res)) == gold


def test_m9_prod_patti_golden():
    gold = _load()["prod_patti"]
    res = optimize_orders(
        _reel(_id="p1", reelNo="STK-1", width=20, gsm=150, quality="SBS", currentBalanceKg=120, totalWeightKg=120, isPattiStock=True),
        [_order(id="o1", client="C", gsm="150", quality="SBS", reelSize="20", cutSize="30", qty="500")],
        seed=42,
    )
    assert json.loads(json.dumps(res)) == gold
