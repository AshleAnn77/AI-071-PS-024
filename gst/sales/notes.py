"""BR-05: rules for credit and debit notes."""
from datetime import date

from gst.sales.numbering import fy_start


def credit_deadline(invoice_day) -> date:
    # 30 November of the NEXT financial year
    return date(fy_start(invoice_day) + 1, 11, 30)


def check_note(original, when):
    if original.kind != "INVOICE":
        raise ValueError("a note must refer to an invoice")
    if original.status != "VALID":
        raise ValueError(f"original invoice is {original.status}")
    if when < original.issued_at:
        raise ValueError("note is dated before the invoice")


def check_credit(original, earlier_credits, taxable, when):
    check_note(original, when)
    if when.date() > credit_deadline(original.issued_at.date()):
        raise ValueError("credit note deadline has passed")
    used = sum(note.taxable for note in earlier_credits)
    if used + taxable > original.taxable:
        raise ValueError("credit notes exceed the invoice taxable value")