from datetime import datetime, timedelta

import pytest

T = datetime(2026, 4, 10, 10, 0)


def test_br04_series_restarts_each_financial_year(book, line):
    old = book.invoice("B2C", [line()], datetime(2026, 3, 31, 9, 0))
    new = book.invoice("B2C", [line()], datetime(2026, 4, 1, 9, 0))
    assert (old.number, new.number) == ("INV/25-26/0001", "INV/26-27/0001")


def test_br04_rejected_invoice_leaves_no_gap(book, line):
    with pytest.raises(ValueError):
        book.invoice("B2C", [line(qty=0)], T)
    assert book.invoice("B2C", [line()], T).number == "INV/26-27/0001"


def test_br04_cancel_keeps_number_and_drops_tax(book, line):
    doc = book.invoice("B2C", [line()], T)
    book.cancel(doc.number, T + timedelta(hours=24))
    assert book.outward_register(2026, 4)[0].status == "CANCELLED"
    assert book.totals(2026, 4).cgst == 0


def test_br04_cancel_after_24_hours_is_rejected(book, line):
    doc = book.invoice("B2C", [line()], T)
    with pytest.raises(ValueError):
        book.cancel(doc.number, T + timedelta(hours=25))