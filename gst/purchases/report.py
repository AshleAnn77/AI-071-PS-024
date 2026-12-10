"""Plain-text GSTR-2B reconciliation and pending report formatter."""
from decimal import Decimal

from gst.domain.models import MatchResult


def _fmt_num(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return str(int(q))
    return f"{q:.2f}"


def _fmt_tax(tax) -> str:
    if tax is None:
        return "0/0/0/0"
    return (
        f"{_fmt_num(tax.igst)}/{_fmt_num(tax.cgst)}/"
        f"{_fmt_num(tax.sgst)}/{_fmt_num(tax.cess)}"
    )


def format_reconciliation(
    period: tuple[int, int],
    match_results: list[MatchResult],
    decisions: list[dict],
    pending_items: list[MatchResult] | None = None,
) -> str:
    yr, mo = period
    row_fmt = "{:<18}{:<16}{:<12}{:<18}{:<20}{:<20}{:<12}"
    out = [
        f"GSTR-2B RECONCILIATION REPORT ({yr:04d}-{mo:02d})",
        row_fmt.format(
            "Supplier/GSTIN",
            "Invoice No",
            "Date",
            "Match Status",
            "Books I/C/S/Ce",
            "2B I/C/S/Ce",
            "ITC Decision",
        ),
    ]

    counts: dict[str, int] = {}
    for mr, dec in zip(match_results, decisions):
        counts[mr.status] = counts.get(mr.status, 0) + 1
        if mr.purchase is not None:
            party = mr.purchase.supplier.gstin or mr.purchase.supplier.code
            inv_no = mr.purchase.number
            inv_dt = mr.purchase.invoice_date.isoformat()
            books_str = _fmt_tax(mr.purchase.tax)
        else:
            party = mr.gstr2b.supplier_gstin
            inv_no = mr.gstr2b.number
            inv_dt = mr.gstr2b.invoice_date.isoformat()
            books_str = "0/0/0/0"

        two_b_str = _fmt_tax(mr.gstr2b.tax) if mr.gstr2b is not None else "-"
        out.append(
            row_fmt.format(
                party[:17],
                inv_no[:15],
                inv_dt,
                mr.status[:17],
                books_str[:19],
                two_b_str[:19],
                dec["decision"],
            )
        )

    out.append("")
    out.append(
        "Status counts: "
        + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
    )

    if pending_items:
        out.append("")
        out.append("PENDING REPORT (Missing in GSTR-2B after 2 re-check periods):")
        for mr in pending_items:
            p = mr.purchase
            out.append(
                f"  - {p.supplier.code} ({p.supplier.gstin}) | {p.number} | "
                f"{p.invoice_date.isoformat()} | Tax={_fmt_tax(p.tax)}"
            )

    return "\n".join(line.rstrip() for line in out)
