"""API tests for read-only calculation endpoints."""

from fastapi.testclient import TestClient


def test_weight_per_sheet_endpoint(client: TestClient):
    response = client.post(
        "/api/v1/calculations/weight-per-sheet",
        json={"width_mm": 1000, "height_mm": 1000, "gsm": 100},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["weight_kg"] == 0.1


def test_total_weight_endpoint_admin_ream_ceil(client: TestClient):
    response = client.post(
        "/api/v1/calculations/total-weight",
        json={
            "width": {"value": 20, "unit": "cm"},
            "height": {"value": 30, "unit": "cm"},
            "gsm": 100,
            "qty": 250,
            "rounding_mode": "admin_ream_ceil",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_weight_kg"] == 1.5
    assert body["rounding_mode"] == "admin_ream_ceil"


def test_sheets_from_weight_endpoint(client: TestClient):
    response = client.post(
        "/api/v1/calculations/sheets-from-weight",
        json={"width_mm": 1000, "height_mm": 1000, "gsm": 100, "weight_kg": 1.05},
    )
    assert response.status_code == 200
    assert response.json()["sheets"] == 10


def test_roll_length_endpoint(client: TestClient):
    response = client.post(
        "/api/v1/calculations/roll-length",
        json={"weight_kg": 100, "width_mm": 500, "gsm": 250},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["length_mm"] == 800000.0


def test_reel_height_from_balance_endpoint_sql_parity(client: TestClient):
    response = client.post(
        "/api/v1/calculations/reel-height-from-balance",
        json={
            "current_balance_kg": 100,
            "width": 100,
            "gsm": 100,
            "size_unit": "cm",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["height"] == 100000
    assert body["status"] == "unchanged"


def test_reel_height_from_balance_finished_threshold(client: TestClient):
    response = client.post(
        "/api/v1/calculations/reel-height-from-balance",
        json={
            "current_balance_kg": 0.05,
            "width": 100,
            "gsm": 100,
            "size_unit": "cm",
            "minimum_stock_kg_threshold": 0.1,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["height"] == 0
    assert body["width"] == 0
    assert body["status"] == "finished"


def test_total_weight_validation_error(client: TestClient):
    response = client.post(
        "/api/v1/calculations/total-weight",
        json={
            "width": {"value": 0, "unit": "cm"},
            "height": {"value": 30, "unit": "cm"},
            "gsm": 100,
            "qty": 1,
            "rounding_mode": "raw",
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "VALIDATION_ERROR"


def test_reel_stats_api(client: TestClient):
    response = client.post('/api/v1/calculations/reel-stats', json={
        'reel_width': 24, 'reel_size_unit': 'inch', 'current_balance_kg': 100, 'gsm': 120,
        'cut_width': 20, 'cut_height': 30, 'cut_unit': 'inch', 'target_qty': 1000
    })
    assert response.status_code == 200
    body = response.json()
    assert body['ups'] >= 1
    assert 'trim_waste_percent' in body
