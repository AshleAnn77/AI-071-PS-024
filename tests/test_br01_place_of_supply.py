from datetime import datetime

T = datetime(2026, 4, 10, 10, 0)


def test_br01_same_state_splits_cgst_sgst(book, line):
    tax = book.invoice("B2C", [line()], T).tax
    assert (tax.cgst, tax.sgst, tax.igst) == (90, 90, 0)


def test_br01_delivery_to_another_state_is_igst(book, line):
    tax = book.invoice("B2C", [line()], T, delivery_state="TN").tax
    assert (tax.cgst, tax.sgst, tax.igst) == (0, 0, 180)


def test_br01_service_without_address_uses_supplier_state(book, line):
    doc = book.invoice("WALKIN", [line("SERVICE")], T)
    assert doc.place_of_supply == "KA"