"""Contract tests for UI-stateful boundaries.

Skip/fixed/full/manual override semantics are UI-stateful today:
- Python optimizer receives effective reel/orders and returns deterministic layout options.
- Frontend keeps strip mode/skip/manual/local override state and computes fulfillment/sale payload.
This test locks the boundary by verifying override-like effective inputs produce deterministic results.
"""

import json
from app.services.zerowaste_optimizer import optimize_orders


def test_override_effective_input_is_deterministic():
    reel = {"_id":"r1","reelNo":"R1","width":24,"sizeUnit":"inch","gsm":120,"quality":"SBS","currentBalanceKg":500,"totalWeightKg":500,"status":"active"}
    original = [{"id":"o1","client":"A","quality":"SBS","gsm":"120","reelSize":"20","reelSizeUnit":"inch","cutSize":"30","cutSizeUnit":"inch","packets":"","sheetsPerPacket":"100","qty":"1000","grain":"Any","weightKg":""}]
    effective = [{"id":"o1","client":"A (Manual Adjust)","quality":"SBS","gsm":"120","reelSize":"520.7","reelSizeUnit":"mm","cutSize":"762","cutSizeUnit":"mm","packets":"","sheetsPerPacket":"100","qty":"1000","grain":"Any","weightKg":""}]
    a = optimize_orders(reel, effective, seed=42, original_orders=original)
    b = optimize_orders(reel, effective, seed=42, original_orders=original)
    assert json.loads(json.dumps(a)) == json.loads(json.dumps(b))
    assert isinstance(a, list)
