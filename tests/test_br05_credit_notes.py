from datetime import datetime

import pytest

T = datetime(2026, 4, 10, 10, 0)


def test_br05_accepted_on_30_november(book, line):
    inv = book.invoice("B2C", [line()], T)
    note = book.credit_note(inv.number, [line()], datetime(2027, 11, 30, 23, 0))
    assert note.number == "CRN/27-28/0001"


def test_br05_rejected_on_1_december(book, line):
    inv = book.invoice("B2C", [line()], T)
    with pytest.raises(ValueError):
        book.credit_note(inv.number, [line()], datetime(2027, 12, 1, 0, 0))


def test_br05_cumulative_cannot_exceed_invoice(book, line):
    inv = book.invoice("B2C", [line()], T)
    book.credit_note(inv.number, [line(price=600)], T)
    book.credit_note(inv.number, [line(price=400)], T)
    with pytest.raises(ValueError):
        book.credit_note(inv.number, [line(price=1)], T)


def test_br05_cancelled_note_does_not_use_the_limit(book, line):
    inv = book.invoice("B2C", [line()], T)
    note = book.credit_note(inv.number, [line()], T)
    book.cancel(note.number, T)
    assert book.credit_note(inv.number, [line()], T).status == "VALID"