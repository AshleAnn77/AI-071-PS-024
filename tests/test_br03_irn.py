from datetime import datetime, timedelta

from gst.sales import irn

T = datetime(2026, 4, 10, 10, 0)


def _apply(book, line, delay):
    doc = book.invoice("B2B", [line()], T)
    irn.apply_irn(doc, book.masters.taxpayer.gstin, T + delay)
    return doc


def test_br03_exactly_24_hours_is_valid(book, line):
    assert _apply(book, line, timedelta(hours=24)).status == "VALID"


def test_br03_one_second_late_is_invalid_and_excluded(book, line):
    doc = _apply(book, line, timedelta(hours=24, seconds=1))
    assert doc.status == "INVALID_IRN"
    assert book.outward_register(2026, 4) == []


def test_br03_b2c_needs_no_irn(book, line):
    assert book.invoice("B2C", [line()], T).status == "VALID"