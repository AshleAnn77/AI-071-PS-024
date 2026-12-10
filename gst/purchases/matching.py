"""BR-07 (GSTR-2B matching with Rs 1 tolerance) and BR-08 (held lines up to 2 periods)."""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from gst.domain.models import Gstr2bLine, MatchResult, PurchaseInvoice, Tax, ZERO
from gst.purchases.register import normalize_invoice_no

HEADS = ("igst", "cgst", "sgst", "cess")
TOLERANCE = Decimal("1.00")


def aggregate_gstr2b(lines: list[Gstr2bLine]) -> list[Gstr2bLine]:
    """Sum multi-line GSTR-2B entries by (supplier_gstin, normalized number, invoice_date)."""
    grouped: dict[tuple[str, str, date], list[Gstr2bLine]] = defaultdict(list)
    for line in lines:
        key = (
            line.supplier_gstin.strip().upper(),
            normalize_invoice_no(line.number),
            line.invoice_date,
        )
        grouped[key].append(line)

    aggregated: list[Gstr2bLine] = []
    for (gstin, _norm, inv_date), rows in grouped.items():
        first = rows[0]
        taxable = sum((r.taxable for r in rows), ZERO)
        tax = Tax(
            igst=sum((r.tax.igst for r in rows), ZERO),
            cgst=sum((r.tax.cgst for r in rows), ZERO),
            sgst=sum((r.tax.sgst for r in rows), ZERO),
            cess=sum((r.tax.cess for r in rows), ZERO),
        )
        aggregated.append(
            Gstr2bLine(
                supplier_gstin=gstin,
                number=first.number,
                invoice_date=inv_date,
                taxable=taxable,
                tax=tax,
                period=first.period,
            )
        )
    return sorted(aggregated, key=lambda g: (g.invoice_date, g.supplier_gstin, g.number))


def compare_taxes(books_tax: Tax, two_b_tax: Tax) -> tuple[str, dict[str, Decimal]]:
    """Return ('MATCHED' or 'MISMATCH_AMOUNT', head differences)."""
    differences = {
        h: getattr(books_tax, h) - getattr(two_b_tax, h)
        for h in HEADS
    }
    if all(abs(diff) <= TOLERANCE for diff in differences.values()):
        return "MATCHED", differences
    return "MISMATCH_AMOUNT", differences


def reconcile_period(
    purchases: list[PurchaseInvoice],
    gstr2b_lines: list[Gstr2bLine],
    held_queue: list[tuple[PurchaseInvoice, int]],
    period: tuple[int, int],
) -> tuple[list[MatchResult], list[tuple[PurchaseInvoice, int]], list[MatchResult]]:
    """Reconcile a period's purchases + prior held lines against GSTR-2B.

    Returns (match_results, next_held_queue, newly_pending_results).
    """
    agg_2b = aggregate_gstr2b(gstr2b_lines)
    two_b_map: dict[tuple[str, str, date], Gstr2bLine] = {}
    for g in agg_2b:
        key = (g.supplier_gstin.upper(), normalize_invoice_no(g.number), g.invoice_date)
        two_b_map[key] = g

    matched_2b_keys: set[tuple[str, str, date]] = set()
    results: list[MatchResult] = []
    next_held: list[tuple[PurchaseInvoice, int]] = []
    newly_pending: list[MatchResult] = []

    candidates: list[tuple[PurchaseInvoice, int]] = list(held_queue)
    for p in purchases:
        if p.rcm:
            results.append(MatchResult(status="RCM", purchase=p, period=period))
        elif p.supplier_gstin is None:
            results.append(MatchResult(status="UNREGISTERED", purchase=p, period=period))
        else:
            candidates.append((p, 0))

    for p, prior_missing in candidates:
        key = (
            p.supplier_gstin.upper(),
            normalize_invoice_no(p.number),
            p.invoice_date,
        )
        g2b = two_b_map.get(key)
        if g2b is not None:
            matched_2b_keys.add(key)
            status, diffs = compare_taxes(p.tax, g2b.tax)
            results.append(
                MatchResult(
                    status=status,
                    purchase=p,
                    gstr2b=g2b,
                    differences=diffs,
                    period=period,
                    periods_missing=prior_missing,
                )
            )
        else:
            mr = MatchResult(
                status="MISSING_IN_2B",
                purchase=p,
                period=period,
                periods_missing=prior_missing,
            )
            results.append(mr)
            if prior_missing >= 2:
                newly_pending.append(mr)
            else:
                next_held.append((p, prior_missing + 1))

    for key, g2b in two_b_map.items():
        if key not in matched_2b_keys:
            results.append(
                MatchResult(
                    status="MISSING_IN_BOOKS",
                    gstr2b=g2b,
                    period=period,
                )
            )

    return results, next_held, newly_pending
