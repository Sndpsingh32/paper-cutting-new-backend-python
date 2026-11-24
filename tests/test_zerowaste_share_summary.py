from app.services.zerowaste_optimizer import build_client_share_summary


def test_build_client_share_summary_basic():
    res = build_client_share_summary(
        phone='9999999999', client_name='Test',
        orders=[{'id':'o1','reelSize':'20','reelSizeUnit':'inch','cutSize':'30','cutSizeUnit':'inch','gsm':'120','qty':'1000'}],
        group_results=[{'group':{'key':'g1','orders':[{'id':'o1'}]}, 'rollOptions':[{'stripsLayout':[{'orderId':'o1','totalSheets':1200,'usableSheets':1000}]}]}],
        selected_roll_indices={'g1':0}
    )
    assert 'For customer- Test' in res['message']
    assert 'Option 1 (Fixed Mode)' in res['message']
    assert 'Option 2 (Full Mode)' in res['message']
