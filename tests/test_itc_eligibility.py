from gst.itc.eligibility import decide_itc

def test_matched_full_itc():
    line = {"invoice_no":"P1", "match_status":"MATCHED", "igst":0,"cgst":900,"sgst":900,"cess":0}
    assert decide_itc(line)["eligible_itc"]["cgst"] == 900

def test_blocked_even_when_matched():
    line = {"match_status":"MATCHED", "category":"food", "cgst":100}
    assert decide_itc(line)["decision"] == "INELIGIBLE"

def test_missing_is_held_then_pending():
    line = {"match_status":"MISSING_IN_2B", "cgst":100}
    assert decide_itc(line)["decision"] == "HELD"
    assert decide_itc(line, periods_missing=2)["decision"] == "PENDING"
