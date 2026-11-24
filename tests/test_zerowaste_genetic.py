"""Golden parity tests for ZeroWaste geneticOptimize port."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.services.zerowaste_optimizer import genetic_optimize

GOLDEN = Path(__file__).resolve().parent / "fixtures" / "zw_genetic_golden.json"

REELS = [
    {"_id": "r1", "reelNo": "R1", "width": 24, "sizeUnit": "inch", "gsm": 120, "quality": "SBS", "currentBalanceKg": 500, "totalWeightKg": 500, "status": "active"},
    {"_id": "r2", "reelNo": "R2", "width": 36, "sizeUnit": "inch", "gsm": 120, "quality": "SBS", "currentBalanceKg": 500, "totalWeightKg": 500, "status": "active"},
]
ORDERS = [
    {"id": "o1", "client": "A", "quality": "SBS", "gsm": "120", "reelSize": "20", "reelSizeUnit": "inch", "cutSize": "30", "cutSizeUnit": "inch", "packets": "", "sheetsPerPacket": "100", "qty": "1000", "grain": "Any", "weightKg": ""},
    {"id": "o2", "client": "A", "quality": "SBS", "gsm": "120", "reelSize": "18", "reelSizeUnit": "inch", "cutSize": "24", "cutSizeUnit": "inch", "packets": "", "sheetsPerPacket": "100", "qty": "500", "grain": "Any", "weightKg": ""},
]


@pytest.mark.anyio
async def test_genetic_optimize_golden():
    gold = json.loads(GOLDEN.read_text())
    seq = await genetic_optimize(REELS, ORDERS, seed=42)
    assert json.loads(json.dumps(seq)) == gold["genetic"]


@pytest.mark.anyio
async def test_genetic_optimize_deterministic():
    a = await genetic_optimize(REELS, ORDERS, seed=42)
    b = await genetic_optimize(REELS, ORDERS, seed=42)
    assert json.loads(json.dumps(a)) == json.loads(json.dumps(b))


def test_genetic_optimize_api_endpoint(client: TestClient):
    payload = {"reels": REELS, "orders": ORDERS, "seed": 42}
    res = client.post("/api/v1/zerowaste/genetic-optimize", json=payload)
    assert res.status_code == 200
    body = res.json()
    assert "sequence" in body
    assert isinstance(body["sequence"], list)
