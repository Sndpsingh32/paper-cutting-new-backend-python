"""Broader TS golden parity fixtures for ZeroWaste optimizer."""

import json
from pathlib import Path

import pytest

from app.services.zerowaste_optimizer import genetic_optimize, optimize_orders

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_m4_golden.json"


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


def test_m4_rotation_long_golden():
    gold = _load()["rotation_long"]
    res = optimize_orders(_reel(width=20), [_order(id="o1", reelSize="30", cutSize="20", qty="100", grain="Long")], seed=7)
    assert json.loads(json.dumps(res)) == gold


def test_m4_multi_scavenge_golden():
    gold = _load()["multi_scavenge"]
    res = optimize_orders(_reel(width=36), [_order(id="o1", reelSize="20", cutSize="30", qty="200"), _order(id="o2", reelSize="20", cutSize="24", qty="150", client="B")], seed=99)
    assert json.loads(json.dumps(res)) == gold


def test_m4_dead_zone_golden():
    gold = _load()["dead_zone"]
    res = optimize_orders(_reel(width=25), [_order(id="o1", reelSize="20", cutSize="30", qty="100")], seed=5)
    assert json.loads(json.dumps(res)) == gold


@pytest.mark.anyio
async def test_m4_genetic_golden():
    gold = _load()["genetic"]
    reels = [_reel(_id="r1", reelNo="R1", width=24), _reel(_id="r2", reelNo="R2", width=36)]
    orders = [_order(id="o1", reelSize="20", cutSize="30", qty="1000"), _order(id="o2", reelSize="18", cutSize="24", qty="500", client="B")]
    seq = await genetic_optimize(reels, orders, seed=42)
    assert json.loads(json.dumps(seq)) == gold
