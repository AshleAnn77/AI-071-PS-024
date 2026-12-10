from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from gst.domain.models import Gstr2bLine, Tax
from gst.itc.setoff import calculate_setoff
from gst.main import main as cli_main
from gst.pipeline import GstEngine


def _setup_engine() -> GstEngine:
    eng = GstEngine()
    eng.masters.register_taxpayer("29ABCDE1234F1Z5", "KA", "60000000")
    eng.masters.add_customer("KA_B2B", "KA", "29PQRSX5678K1Z2")
    eng.masters.add_customer("KA_B2C", "KA")
    eng.masters.add_customer("WALKIN")
    eng.masters.add_item("GOODS", "8471", 18)
    eng.masters.add_item("EXEMPT", "1006", 0)
    eng.masters.add_item("DRINK", "2202", 28, cess_rate=12)
    eng.masters.add_supplier("S_KA", "KA", "29AABCS1111A1Z5")
    eng.masters.add_supplier("S_TN", "TN", "33AABCS2222B1Z3")
    eng.masters.add_supplier("S_LEG", "KA", None)
    return eng


def test_edge_case_ka_billed_delivered_to_tn():
    eng = _setup_engine()
    doc = eng.sales.invoice(
        "KA_B2B",
        [eng.sales.line("GOODS", 1, 1000)],
        datetime(2026, 4, 10, 10, 0),
        delivery_state="TN",
    )
    eng.sales.generate_irn(doc.number, datetime(2026, 4, 10, 11, 0))
    assert doc.place_of_supply == "TN"
    assert (doc.tax.igst, doc.tax.cgst, doc.tax.sgst) == (180, 0, 0)


def test_edge_case_irn_hour_24_and_regeneration():
    eng = _setup_engine()
    t0 = datetime(2026, 4, 10, 10, 0)
    d1 = eng.sales.invoice("KA_B2B", [eng.sales.line("GOODS", 1, 1000)], t0)
    eng.sales.generate_irn(d1.number, t0 + timedelta(hours=24))
    assert d1.status == "VALID"

    d2 = eng.sales.invoice("KA_B2B", [eng.sales.line("GOODS", 1, 1000)], t0)
    eng.sales.generate_irn(d2.number, t0 + timedelta(hours=24, seconds=1))
    assert d2.status == "INVALID_IRN"

    d3 = eng.sales.regenerate(d2.number, t0 + timedelta(hours=25), irn_at=t0 + timedelta(hours=26))
    assert d3.number != d2.number
    assert d3.status == "VALID"
    assert d3.regenerated_from == d2.number
    reg_nums = [d.number for d in eng.sales.outward_register(2026, 4)]
    assert d2.number not in reg_nums
    assert d3.number in reg_nums


def test_edge_case_credit_note_30_nov_vs_1_dec():
    eng = _setup_engine()
    inv = eng.sales.invoice("KA_B2C", [eng.sales.line("GOODS", 1, 1000)], datetime(2026, 4, 5, 10, 0))
    crn = eng.sales.credit_note(inv.number, [eng.sales.line("GOODS", 1, 500)], datetime(2027, 11, 30, 23, 59))
    assert crn.status == "VALID"
    with pytest.raises(ValueError, match="deadline"):
        eng.sales.credit_note(inv.number, [eng.sales.line("GOODS", 1, 100)], datetime(2027, 12, 1, 0, 0))


def test_edge_case_day_180_vs_181_and_reavailment():
    eng = _setup_engine()
    # Purchase dated 2026-01-01, claimed in 2026-04
    # Day 180 is 2026-06-30; day 181 is 2026-07-01
    eng.purchases.add_line("S_KA", "P-180", "2026-01-01", 10000, cgst=900, sgst=900, paid_on="2026-06-30", period=(2026, 4))
    eng.purchases.add_line("S_KA", "P-181", "2026-01-01", 10000, cgst=900, sgst=900, paid_on=None, period=(2026, 4))

    g2b_apr = [
        Gstr2bLine("29AABCS1111A1Z5", "P-180", date(2026, 1, 1), Decimal("10000"), Tax(cgst=Decimal("900"), sgst=Decimal("900")), (2026, 4)),
        Gstr2bLine("29AABCS1111A1Z5", "P-181", date(2026, 1, 1), Decimal("10000"), Tax(cgst=Decimal("900"), sgst=Decimal("900")), (2026, 4)),
    ]
    s_apr = eng.reconcile(2026, 4, gstr2b_lines=g2b_apr)
    assert s_apr.reversals_180["cgst"] == Decimal("0.00")

    # June 30 is day 180 -> NOT reversed in June
    s_jun = eng.reconcile(2026, 6, gstr2b_lines=[])
    assert s_jun.reversals_180["cgst"] == Decimal("0.00")

    # July 31 is day 211 (>180) -> P-181 reversed with 18% interest from claim date (2026-04-30)
    s_jul = eng.reconcile(2026, 7, gstr2b_lines=[])
    assert s_jul.reversals_180["cgst"] == Decimal("900.00")
    assert s_jul.reversals_180["sgst"] == Decimal("900.00")
    assert s_jul.reversal_interest > Decimal("0.00")

    # Paid in August -> re-availed in August
    eng.purchases.record_payment("S_KA", "P-181", "2026-08-05")
    s_aug = eng.reconcile(2026, 8, gstr2b_lines=[])
    assert s_aug.reavailments_180["cgst"] == Decimal("900.00")
    assert s_aug.reavailments_180["sgst"] == Decimal("900.00")


def test_edge_case_igst_larger_with_unequal_cgst_sgst_and_cess():
    res = calculate_setoff(
        {"igst": 100, "cgst": 80, "sgst": 140, "cess": 50},
        {"igst": 250, "cgst": 0, "sgst": 30, "cess": 20},
    )
    # IGST credit 250 pays IGST 100, CGST 80, then SGST 70; SGST credit 30 pays remaining 30 -> SGST cash 40
    assert res["cash_payable"]["igst"] == Decimal("0.00")
    assert res["cash_payable"]["cgst"] == Decimal("0.00")
    assert res["cash_payable"]["sgst"] == Decimal("40.00")
    assert res["cash_payable"]["cess"] == Decimal("30.00")


def test_proportionate_common_input_reversal_and_carryforward():
    eng = _setup_engine()
    # Outward: 1000 taxable (180 tax) + 1000 exempt (0% rate) => 50% exempt ratio
    eng.sales.invoice("KA_B2C", [eng.sales.line("GOODS", 1, 1000), eng.sales.line("EXEMPT", 1, 1000)],
                      datetime(2026, 4, 10, 10, 0))
    eng.purchases.add_line("S_KA", "COM-1", "2026-04-05", 2000, cgst=180, sgst=180, common_input=True)
    g2b = [
        Gstr2bLine("29AABCS1111A1Z5", "COM-1", date(2026, 4, 5), Decimal("2000"), Tax(cgst=Decimal("180"), sgst=Decimal("180")), (2026, 4)),
    ]
    s = eng.reconcile(2026, 4, gstr2b_lines=g2b)
    assert s.exempt_turnover == Decimal("1000")
    assert s.total_turnover == Decimal("2000")
    assert s.reversals_exempt["cgst"] == Decimal("90.00")
    assert s.reversals_exempt["sgst"] == Decimal("90.00")
    assert s.liability_result["cash_payable"]["cgst"] == Decimal("0.00")


def test_edge_case_nil_return_filed_late_and_cli_sample_data(capsys):
    eng = _setup_engine()
    s = eng.reconcile(2026, 4, gstr2b_lines=[], payment_date="2026-05-30")
    assert s.is_nil_return is True
    assert s.days_late == 10
    assert s.interest == Decimal("0.00")
    assert s.late_fee == Decimal("200.00")

    sample_cmd = Path(__file__).resolve().parents[1] / "sample_data" / "commands.txt"
    rc = cli_main([str(sample_cmd)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "GSTR-2B RECONCILIATION REPORT (2026-04)" in out
    assert "PENDING REPORT" in out
    assert "LIABILITY & ITC SUMMARY (2026-06)" in out
    assert "GSTR-1 vs GSTR-3B VARIANCE REPORT" in out
