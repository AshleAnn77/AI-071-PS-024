from datetime import datetime

T = datetime(2026, 4, 10, 10, 0)


def test_br02_rounds_total_not_each_line(book, line):
    # each line has IGST 0.36; together 0.72 -> 1 (per-line rounding gives 0)
    lines = [line(price=2), line(price=2)]
    assert book.invoice("B2C", lines, T, delivery_state="TN").tax.igst == 1


def test_br02_half_rounds_up(book, line):
    # 18% of 25 = 4.50 -> 5
    doc = book.invoice("B2C", [line(price=25)], T, delivery_state="TN")
    assert doc.tax.igst == 5


def test_br02_cess_on_tagged_item(book, line):
    assert book.invoice("B2C", [line("DRINK")], T).tax.cess == 120