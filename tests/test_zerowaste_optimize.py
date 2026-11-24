"""Golden parity tests for ZeroWaste optimizeOrders port."""

from fastapi.testclient import TestClient

from app.services.zerowaste_optimizer import optimize_orders


def _reel():
    return {
        "_id": "r1",
        "reelNo": "R1",
        "width": 24,
        "sizeUnit": "inch",
        "gsm": 120,
        "quality": "SBS",
        "currentBalanceKg": 500,
        "totalWeightKg": 500,
    }


def _order(id="o1", w="20", h="30", qty="1000", grain="Any"):
    return {
        "id": id,
        "client": "A",
        "quality": "SBS",
        "gsm": "120",
        "reelSize": w,
        "reelSizeUnit": "inch",
        "cutSize": h,
        "cutSizeUnit": "inch",
        "packets": "",
        "sheetsPerPacket": "100",
        "qty": qty,
        "grain": grain,
    }


def test_optimize_orders_returns_result():
    res = optimize_orders(_reel(), [_order()], seed=42)
    assert isinstance(res, list)
    assert len(res) >= 1
    first = res[0]
    assert "stripsLayout" in first
    assert "trimWasteMm" in first
    assert "wasteCategory" in first
    assert first["reelWidth"] > 0


def test_optimize_orders_deterministic_with_seed():
    a = optimize_orders(_reel(), [_order(qty="500"), _order(id="o2", w="18", h="24", qty="300")], seed=123)
    b = optimize_orders(_reel(), [_order(qty="500"), _order(id="o2", w="18", h="24", qty="300")], seed=123)
    assert a == b


def test_optimize_orders_cannot_fit():
    reel = _reel()
    reel["width"] = 10  # inch, too small for 20 inch order
    res = optimize_orders(reel, [_order(w="20", h="30")], seed=1)
    assert len(res) >= 1
    assert res[0].get("cannotFit") is True


def test_optimize_orders_api_endpoint(client: TestClient):
    payload = {"reel": _reel(), "orders": [_order()], "seed": 42}
    response = client.post("/api/v1/zerowaste/optimize-orders", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert "results" in body
    assert len(body["results"]) >= 1
    assert body["results"][0]["reel"]["_id"] == "r1"

def test_simulate_fulfillment_api():
    import httpx
    from app.main import app
    transport = httpx.ASGITransport(app=app)
    import asyncio
    async def run():
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as c:
            r = await c.post('/api/v1/zerowaste/simulate-fulfillment', json={
                'best_opt': {'reel': {'gsm': 120}, 'stripsLayout': [{'orderId':'o1','reelSize':508,'cutSize':762,'totalSheets':1200,'usableSheets':1000}]},
                'orders': [{'id':'o1','qty':'1000'}],
                'strip_modes': [{'strip_idx':0,'is_full':False,'manual_sheets':None,'is_skipped':False}]
            })
            assert r.status_code == 200
            b = r.json()
            assert b['progress'] is True
            assert b['total_output_sheets'] == 1000
    asyncio.run(run())

def test_simulate_fulfillment_manual_and_skip_priority():
    import httpx, asyncio
    from app.main import app
    transport = httpx.ASGITransport(app=app)
    async def run():
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as c:
            r = await c.post('/api/v1/zerowaste/simulate-fulfillment', json={
                'best_opt': {'reel': {'gsm': 100}, 'stripsLayout': [
                    {'orderId':'o1','reelSize':500,'cutSize':700,'totalSheets':200,'usableSheets':150},
                    {'orderId':'o1','reelSize':500,'cutSize':700,'totalSheets':200,'usableSheets':150},
                ]},
                'orders': [{'id':'o1','qty':'300'}],
                'strip_modes': [
                    {'strip_idx':0,'is_full':True,'manual_sheets':120,'is_skipped':False},
                    {'strip_idx':1,'is_full':True,'manual_sheets':None,'is_skipped':True},
                ]
            })
            assert r.status_code == 200
            b = r.json()
            # skip wins on second strip (0), manual wins on first (120)
            assert b['total_output_sheets'] == 120
            assert b['order_results'][0]['produced'] == 120
            assert b['order_results'][0]['skipped'] is True
    asyncio.run(run())
