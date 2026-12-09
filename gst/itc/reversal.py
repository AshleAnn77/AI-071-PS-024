from datetime import date
from decimal import Decimal
from .eligibility import money, HEADS

RATE = Decimal("0.18")

def process_180_day_reversal(invoice, payment_date=None, claim_date=None, as_of_date=None):
    """Calculate reversal if unpaid for more than 180 days; return re-availment on payment.

    Dates must be datetime.date objects. Interest convention: simple interest,
    actual days / 365, from claim date to reversal date. Team should confirm
    boundary and statutory convention in its decision log.
    """
    inv_date = invoice["invoice_date"]
    if isinstance(inv_date, str): inv_date = date.fromisoformat(inv_date)
    if payment_date and isinstance(payment_date, str): payment_date = date.fromisoformat(payment_date)
    if claim_date and isinstance(claim_date, str): claim_date = date.fromisoformat(claim_date)
    if as_of_date and isinstance(as_of_date, str): as_of_date = date.fromisoformat(as_of_date)
    check_date = payment_date or as_of_date
    if not check_date:
        raise ValueError("Provide payment_date or as_of_date")
    days = (check_date - inv_date).days
    itc = {h: money(invoice.get(h, 0)) for h in HEADS}
    triggered = payment_date is None and days > 180
    reversed_itc = itc.copy() if triggered else {h: Decimal("0.00") for h in HEADS}
    reavailed = itc.copy() if payment_date and days > 180 else {h: Decimal("0.00") for h in HEADS}
    interest = Decimal("0.00")
    if triggered and claim_date:
        interest_days = max(0, (check_date - claim_date).days)
        total = sum(itc.values())
        interest = (total * RATE * Decimal(interest_days) / Decimal(365)).quantize(Decimal("0.01"))
    return {"invoice_no": invoice.get("invoice_no"), "days_elapsed": days,
            "reversal_required": triggered, "reversed_itc": reversed_itc,
            "reavailed_itc": reavailed, "interest": interest}
