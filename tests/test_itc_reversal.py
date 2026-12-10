from datetime import date
from gst.itc.reversal import process_180_day_reversal

def test_day_181_unpaid_reverses():
    line = {"invoice_no":"P1", "invoice_date":date(2026,1,1), "cgst":100}
    result = process_180_day_reversal(line, as_of_date=date(2026,7,1))
    assert result["reversal_required"] is True
    assert result["reversed_itc"]["cgst"] == 100
