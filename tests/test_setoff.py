from gst.itc.setoff import calculate_setoff

def test_igst_credit_covers_cgst_after_igst():
    result = calculate_setoff({"igst":100,"cgst":80,"sgst":120}, {"igst":150,"cgst":0,"sgst":0})
    assert result["cash_payable"]["igst"] == 0
    assert result["cash_payable"]["cgst"] == 30

def test_cgst_does_not_pay_sgst():
    result = calculate_setoff({"sgst":100}, {"cgst":100})
    assert result["cash_payable"]["sgst"] == 100
