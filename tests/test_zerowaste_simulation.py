from app.services.zerowaste_optimizer import simulate_fulfillment


def test_simulate_fulfillment_full_mode():
    res = simulate_fulfillment(
        best_opt={'reel': {'gsm': 100}, 'stripsLayout': [{'orderId': 'o1', 'reelSize': 500, 'cutSize': 700, 'totalSheets': 200, 'usableSheets': 150}]},
        orders=[{'id': 'o1', 'qty': '150'}],
        strip_modes=[{'strip_idx': 0, 'is_full': True}],
    )
    assert res['total_output_sheets'] == 200
    assert res['order_results'][0]['remaining'] == 0


def test_simulate_fulfillment_skip_overrides_manual():
    res = simulate_fulfillment(
        best_opt={'reel': {'gsm': 100}, 'stripsLayout': [{'orderId': 'o1', 'reelSize': 500, 'cutSize': 700, 'totalSheets': 200, 'usableSheets': 150}]},
        orders=[{'id': 'o1', 'qty': '150'}],
        strip_modes=[{'strip_idx': 0, 'is_full': True, 'manual_sheets': 100, 'is_skipped': True}],
    )
    assert res['total_output_sheets'] == 0
    assert res['order_results'][0]['skipped'] is True


def test_simulate_fulfillment_partial_progress_next_orders():
    res = simulate_fulfillment(
        best_opt={'reel': {'gsm': 100}, 'stripsLayout': [{'orderId': 'o1', 'reelSize': 500, 'cutSize': 700, 'totalSheets': 200, 'usableSheets': 150}]},
        orders=[{'id': 'o1', 'qty': '300', 'client': 'A'}],
        strip_modes=[{'strip_idx': 0, 'is_full': False}],
    )
    assert res['progress'] is True
    assert len(res['next_orders']) == 1
    assert res['next_orders'][0]['qty'] == '150'


def test_simulate_fulfillment_skip_accepts_reduced_qty():
    res = simulate_fulfillment(
        best_opt={'reel': {'gsm': 100}, 'stripsLayout': [{'orderId': 'o1', 'reelSize': 500, 'cutSize': 700, 'totalSheets': 200, 'usableSheets': 150}]},
        orders=[{'id': 'o1', 'qty': '300'}],
        strip_modes=[{'strip_idx': 0, 'is_skipped': True}],
    )
    assert res['order_results'][0]['skipped'] is True
    assert res['order_results'][0]['fulfilled'] is True
    assert res['next_orders'] == []


def test_simulate_fulfillment_trim_fields():
    res = simulate_fulfillment(
        best_opt={'reel': {'gsm': 100}, 'reelWidth': 1000, 'trimWasteMm': 50, 'stripsLayout': [
            {'orderId': 'o1', 'reelSize': 200, 'cutSize': 500, 'totalSheets': 100, 'usableSheets': 80},
            {'orderId': 'o1', 'reelSize': 300, 'cutSize': 500, 'totalSheets': 100, 'usableSheets': 80},
        ]},
        orders=[{'id': 'o1', 'qty': '160'}],
        strip_modes=[{'strip_idx': 1, 'is_skipped': True}],
    )
    assert res['skipped_width_mm'] == 300
    assert res['effective_trim_waste_mm'] == 350
    assert res['effective_trim_waste_percent'] == 35.0
    assert res['effective_is_zero_waste'] is False
