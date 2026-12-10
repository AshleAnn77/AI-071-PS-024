from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .eligibility import HEADS, money

RATE = Decimal("0.18")


def process_180_day_reversal(
    invoice,
    payment_date=None,
    claim_date=None,
    as_of_date=None,
    already_reversed=False,
):
    """Calculate reversal if unpaid for more than 180 days; return re-availment on payment.

    Dates must be datetime.date objects (or ISO strings). Interest convention:
    simple interest at 18% p.a., actual days / 365, from claim date to reversal date.
    """
    inv_date = invoice["invoice_date"]
    if isinstance(inv_date, str):
        inv_date = date.fromisoformat(inv_date)
    if payment_date and isinstance(payment_date, str):
        payment_date = date.fromisoformat(payment_date)
    if claim_date and isinstance(claim_date, str):
        claim_date = date.fromisoformat(claim_date)
    if as_of_date and isinstance(as_of_date, str):
        as_of_date = date.fromisoformat(as_of_date)

    # A payment dated after as_of_date has not happened yet in this period.
    effective_payment = payment_date
    if as_of_date is not None and effective_payment is not None and effective_payment > as_of_date:
        effective_payment = None

    check_date = effective_payment or as_of_date
    if not check_date:
        raise ValueError("Provide payment_date or as_of_date")

    days = (check_date - inv_date).days
    itc = {h: money(invoice.get(h, 0)) for h in HEADS}
    zero_map = {h: Decimal("0.00") for h in HEADS}

    if already_reversed:
        triggered = False
        reavailed = itc.copy() if effective_payment is not None else zero_map.copy()
    else:
        triggered = effective_payment is None and days > 180
        reavailed = (
            itc.copy() if (effective_payment is not None and days > 180) else zero_map.copy()
        )

    reversed_itc = itc.copy() if triggered else zero_map.copy()
    interest = Decimal("0.00")
    if triggered and claim_date:
        interest_days = max(0, (check_date - claim_date).days)
        total = sum(itc.values())
        interest = (total * RATE * Decimal(interest_days) / Decimal(365)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    return {
        "invoice_no": invoice.get("invoice_no"),
        "days_elapsed": days,
        "reversal_required": triggered,
        "reversed_itc": reversed_itc,
        "reavailed_itc": reavailed,
        "interest": interest,
    }
