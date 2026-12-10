from datetime import datetime, timedelta
from decimal import Decimal

from gst.domain.models import Tax
from gst.itc.report import format_variance_report
from gst.sales.eway import eway_required, eway_validity_days, generate_eway_bill
from gst.sales.masters import Masters
from gst.sales.register import SalesBook


def test_stretch_eway_bill_threshold_and_distance():
    m = Masters()
    m.register_taxpayer("29ABCDE1234F1Z5", "KA", "60000000")
    m.add_customer("B2C", "KA")
    m.add_item("GOODS", "8471", 18)
    m.add_item("SERVICE", "9983", 18, is_service=True)
    book = SalesBook(m)

    t0 = datetime(2026, 4, 10, 10, 0)
    # 40,000 + 18% = 47,200 <= 50,000 -> not required
    small = book.invoice("B2C", [book.line("GOODS", 1, 40000)], t0)
    assert eway_required(small) is False

    # 45,000 + 18% = 53,100 > 50,000 -> required
    large = book.invoice("B2C", [book.line("GOODS", 1, 45000)], t0)
    assert eway_required(large) is True
    assert eway_validity_days(200) == 1
    assert eway_validity_days(201) == 2
    eb = generate_eway_bill(large, 450)
    assert eb.valid_until == t0 + timedelta(days=3)

    # Pure services do not require an E-way bill
    svc = book.invoice("B2C", [book.line("SERVICE", 1, 100000)], t0)
    assert eway_required(svc) is False


def test_stretch_gstr1_vs_gstr3b_variance_report():
    g1 = Tax(igst=Decimal("1800"), cgst=Decimal("900"), sgst=Decimal("900"), cess=Decimal("0"))
    g3 = Tax(igst=Decimal("1800"), cgst=Decimal("850"), sgst=Decimal("900"), cess=Decimal("0"))
    report = format_variance_report((2026, 4), g1, g3)
    assert "GSTR-1 vs GSTR-3B VARIANCE REPORT (2026-04)" in report
    assert "50.00" in report
