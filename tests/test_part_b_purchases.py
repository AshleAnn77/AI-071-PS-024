from datetime import date
from decimal import Decimal

from gst.domain.models import Gstr2bLine, Tax
from gst.itc.eligibility import decide_itc
from gst.purchases.matching import normalize_invoice_no, reconcile_period
from gst.purchases.register import PurchaseRegister
from gst.sales.masters import Masters


def _masters():
    m = Masters()
    m.register_taxpayer("29ABCDE1234F1Z5", "KA", "60000000")
    m.add_supplier("S_KA", "KA", "29AABCS1111A1Z5", "Alpha KA")
    m.add_supplier("S_TN", "TN", "33AABCS2222B1Z3", "Beta TN")
    m.add_supplier("S_LEG", "KA", None, "Unreg Legal")
    m.add_supplier("S_UNREG", "KA", None, "Unreg Shop")
    return m


def test_br07_invoice_number_normalization():
    assert normalize_invoice_no("INV-0012") == "INV-12"
    assert normalize_invoice_no("inv-12") == "INV-12"
    assert normalize_invoice_no("0012") == "12"
    assert normalize_invoice_no("INV-0012") != normalize_invoice_no("0012")


def test_br07_tolerance_rs_1_vs_1_01():
    m = _masters()
    reg = PurchaseRegister(m)
    reg.add_line("S_KA", "INV-0012", "2026-04-05", 10000, cgst=900, sgst=900)
    reg.add_line("S_TN", "TN-01", "2026-04-06", 10000, igst=1800)

    g2b = [
        Gstr2bLine("29AABCS1111A1Z5", "inv-12", date(2026, 4, 5), Decimal("10000"),
                   Tax(cgst=Decimal("899.00"), sgst=Decimal("900.00")), (2026, 4)),
        Gstr2bLine("33AABCS2222B1Z3", "TN-01", date(2026, 4, 6), Decimal("10000"),
                   Tax(igst=Decimal("1798.99")), (2026, 4)),
    ]
    results, held, pending = reconcile_period(reg.for_period(2026, 4), g2b, [], (2026, 4))
    by_no = {r.purchase.number: r for r in results}

    # Diff = Rs 1.00 -> MATCHED
    assert by_no["INV-0012"].status == "MATCHED"
    # Diff = Rs 1.01 -> MISMATCH_AMOUNT and claims lower amount (1798.99)
    assert by_no["TN-01"].status == "MISMATCH_AMOUNT"
    dec_tn = decide_itc({
        "invoice_no": "TN-01",
        "match_status": "MISMATCH_AMOUNT",
        "books_tax": by_no["TN-01"].purchase.tax.as_dict(),
        "two_b_tax": by_no["TN-01"].gstr2b.tax.as_dict(),
    })
    assert dec_tn["eligible_itc"]["igst"] == Decimal("1798.99")
    assert held == []
    assert pending == []


def test_br07_multiline_aggregation_before_matching():
    m = _masters()
    reg = PurchaseRegister(m)
    reg.add_line("S_KA", "ML-001", "2026-04-10", 5000, cgst=450, sgst=450)
    reg.add_line("S_KA", "ml-1", "2026-04-10", 5000, cgst=450, sgst=450)

    g2b = [
        Gstr2bLine("29AABCS1111A1Z5", "ML-01", date(2026, 4, 10), Decimal("4000"),
                   Tax(cgst=Decimal("360"), sgst=Decimal("360")), (2026, 4)),
        Gstr2bLine("29AABCS1111A1Z5", "ML-1", date(2026, 4, 10), Decimal("6000"),
                   Tax(cgst=Decimal("540"), sgst=Decimal("540")), (2026, 4)),
    ]
    results, _, _ = reconcile_period(reg.for_period(2026, 4), g2b, [], (2026, 4))
    assert len(results) == 1
    assert results[0].status == "MATCHED"
    assert results[0].purchase.tax.cgst == Decimal("900")


def test_br08_held_for_two_periods_then_pending():
    m = _masters()
    reg = PurchaseRegister(m)
    reg.add_line("S_KA", "HOLD-1", "2026-04-10", 10000, cgst=900, sgst=900)
    reg.add_line("S_KA", "HOLD-2", "2026-04-11", 10000, cgst=900, sgst=900)

    # Period 1 (April): both missing in 2B -> HELD (periods_missing=0)
    res1, held1, pend1 = reconcile_period(reg.for_period(2026, 4), [], [], (2026, 4))
    assert all(r.status == "MISSING_IN_2B" for r in res1)
    assert len(held1) == 2
    assert pend1 == []

    # Period 2 (May): HOLD-1 arrives in May 2B; HOLD-2 still missing -> HELD (periods_missing=1)
    g2b_may = [
        Gstr2bLine("29AABCS1111A1Z5", "HOLD-1", date(2026, 4, 10), Decimal("10000"),
                   Tax(cgst=Decimal("900"), sgst=Decimal("900")), (2026, 5)),
    ]
    res2, held2, pend2 = reconcile_period([], g2b_may, held1, (2026, 5))
    by_no2 = {r.purchase.number: r for r in res2}
    assert by_no2["HOLD-1"].status == "MATCHED"
    assert by_no2["HOLD-2"].status == "MISSING_IN_2B"
    assert decide_itc({"invoice_no": "HOLD-2", "match_status": "MISSING_IN_2B"},
                      periods_missing=by_no2["HOLD-2"].periods_missing)["decision"] == "HELD"
    assert len(held2) == 1
    assert pend2 == []

    # Period 3 (June): HOLD-2 still missing after 2 re-checks -> moves to PENDING report
    res3, held3, pend3 = reconcile_period([], [], held2, (2026, 6))
    assert res3[0].status == "MISSING_IN_2B"
    assert decide_itc({"invoice_no": "HOLD-2", "match_status": "MISSING_IN_2B"},
                      periods_missing=res3[0].periods_missing)["decision"] == "PENDING"
    assert held3 == []
    assert len(pend3) == 1
    assert pend3[0].purchase.number == "HOLD-2"


def test_br06_rcm_unregistered_listed_service():
    m = _masters()
    reg = PurchaseRegister(m)
    reg.add_line("S_LEG", "LEG-01", "2026-04-12", 10000, category="legal", rate=18)
    reg.add_line("S_UNREG", "UNR-01", "2026-04-12", 1000, category="general", rate=18)
    invs = {p.number: p for p in reg.for_period(2026, 4)}

    assert invs["LEG-01"].rcm is True
    assert invs["LEG-01"].tax.cgst == Decimal("900")
    assert invs["LEG-01"].tax.sgst == Decimal("900")

    assert invs["UNR-01"].rcm is False
    assert invs["UNR-01"].tax.total() == Decimal("0")
