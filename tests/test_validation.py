from datetime import datetime

import pytest

T = datetime(2026, 4, 10, 10, 0)


def test_unknown_customer_has_clear_error(book, line):
    with pytest.raises(ValueError, match="unknown customer"):
        book.invoice("NOBODY", [line()], T)


def test_unknown_item_has_clear_error(book):
    with pytest.raises(ValueError, match="unknown item"):
        book.line("NOTHING", 1, 100)


def test_unknown_invoice_has_clear_error(book, line):
    with pytest.raises(ValueError, match="unknown document"):
        book.credit_note("INV/26-27/9999", [line()], T)


def test_br04_cancelled_note_does_not_block_invoice_cancel(book, line):
    inv = book.invoice("B2C", [line()], T)
    note = book.credit_note(inv.number, [line()], T)
    book.cancel(note.number, T)
    book.cancel(inv.number, T)
    assert inv.status == "CANCELLED"