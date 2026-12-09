from gst.itc.liability import calculate_late_fee, calculate_late_interest
from datetime import date

def test_nil_late_fee():
    assert calculate_late_fee(10, nil_return=True) == 200

def test_interest_days():
    result = calculate_late_interest(10000, date(2026,5,20), date(2026,5,30))
    assert result["days_late"] == 10
    assert result["interest"] > 0
