"""Tests for optimizer validation, rotation, and configurable allowances."""

from fastapi.testclient import TestClient


def _payload(width=2032, length=10000, quantity=10):
    return {
        "orders": [{
            "id": "a", "party": "A", "quality": "FBB", "gsm": 300,
            "cutting_width_mm": width, "cutting_length_mm": length,
            "quantity": quantity, "grain": "Any Grain"
        }],
        "rolls": [{
            "id": "roll-1", "roll_number": "R1", "quality": "FBB",
            "gsm": 300, "width_mm": 2032, "available_weight_kg": 100,
            "source_type": "roll"
        }],
    }


def test_optimizer_requires_orders(client: TestClient):
    assert client.post("/api/v1/optimization/best-fit", json={"orders": []}).status_code == 422


def test_optimizer_returns_warning_without_inventory(client: TestClient):
    payload = _payload()
    payload["rolls"] = []
    response = client.post("/api/v1/optimization/best-fit", json=payload)
    assert response.status_code == 200
    assert response.json()["groups"] == []
    assert response.json()["warnings"]


def test_configurable_kerf_and_edge_trim_are_reported(client: TestClient):
    payload = _payload(width=400, length=700, quantity=5)
    payload["settings"] = {"knife_kerf_mm": 1.0, "edge_trim_mm": 5.0, "rotation_allowed": False}
    response = client.post("/api/v1/optimization/best-fit", json=payload)
    assert response.status_code == 200
    group = response.json()["groups"][0]
    assert group["metrics"]["knifeKerfMm"] == 1.0
    assert group["metrics"]["edgeTrimEachSideMm"] == 5.0


def test_rotation_can_fit_when_original_orientation_cannot(client: TestClient):
    payload = _payload(width=1000, length=500, quantity=1)
    payload["rolls"][0]["width_mm"] = 600
    payload["rolls"][0]["available_weight_kg"] = 10
    payload["settings"] = {"rotation_allowed": True}
    response = client.post("/api/v1/optimization/best-fit", json=payload)
    assert response.status_code == 200
    groups = response.json()["groups"]
    assert groups
    assert groups[0]["cuttingPlan"][0]["rotated"] is True

def test_optimizer_uses_parallel_lanes_to_reduce_roll_length(client: TestClient):
    payload = _payload(width=508, length=254, quantity=100)
    payload["rolls"][0]["available_weight_kg"] = 100
    response = client.post("/api/v1/optimization/best-fit", json=payload)
    assert response.status_code == 200
    group = response.json()["groups"][0]
    assert group["cuttingPlan"][0]["lanes"] == 4
    assert group["metrics"]["usedWidthMm"] == 2032
    assert group["metrics"]["wastePercent"] <= 1

