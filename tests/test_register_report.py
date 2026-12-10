from datetime import datetime, timedelta

from gst.sales.report import format_register

T = datetime(2026, 4, 10, 10, 0)


def test_br03_report_flags_overdue_invoice(book, line):
    doc = book.invoice("B2B", [line()], T)
    text = format_register(book, 2026, 4, as_of=T + timedelta(hours=25))
    assert doc.status == "INVALID_IRN"
    assert doc.number not in text


def test_report_totals_are_net_of_credit_notes(book, line):
    inv = book.invoice("B2C", [line()], T)
    book.credit_note(inv.number, [line(price=400)], T)
    total = format_register(book, 2026, 4, as_of=T).splitlines()[-1].split()
    assert total == ["TOTAL", "600.00", "0", "54", "54", "0"]