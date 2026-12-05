"""Outward register as plain text."""
from gst.domain.money import D

ROW = "{:<16}{:<12}{:<13}{:<8}{:<5}{:>12}{:>10}{:>10}{:>10}{:>10}  {}"
HEADS = ("igst", "cgst", "sgst", "cess")


def format_register(book, year, month, as_of):
    book.expire_pending(as_of)          # flag invoices that missed the IRN limit
    out = [ROW.format("Number", "Date", "Type", "Party", "POS", "Taxable",
                      "IGST", "CGST", "SGST", "Cess", "Status")]
    total_taxable = D(0)
    for doc in book.outward_register(year, month):
        live = doc.status != "CANCELLED"
        taxable = doc.taxable if live else D(0)
        taxes = [getattr(doc.tax, h) if live else D(0) for h in HEADS]
        if doc.kind == "CREDIT_NOTE":
            taxable = -taxable
            taxes = [-t for t in taxes]
        total_taxable += taxable
        out.append(ROW.format(
            doc.number, doc.issued_at.date().isoformat(), doc.kind,
            doc.customer.code, doc.place_of_supply, f"{taxable:.2f}",
            *[f"{t:.0f}" for t in taxes], doc.status))
    net = book.totals(year, month)
    out.append(ROW.format(
        "TOTAL", "", "", "", "", f"{total_taxable:.2f}",
        *[f"{getattr(net, h):.0f}" for h in HEADS], ""))
    return "\n".join(line.rstrip() for line in out)