from datetime import date
from decimal import Decimal
from .eligibility import money
from .setoff import calculate_setoff

INTEREST_RATE = Decimal("0.18")

def calculate_late_interest(cash_liability, due_date, payment_date):
    if isinstance(due_date, str): due_date = date.fromisoformat(due_date)
    if isinstance(payment_date, str): payment_date = date.fromisoformat(payment_date)
    days_late = max(0, (payment_date - due_date).days)
    interest = money(cash_liability) * INTEREST_RATE * Decimal(days_late) / Decimal(365)
    return {"days_late": days_late, "interest": interest.quantize(Decimal("0.01"))}

def calculate_late_fee(days_late, nil_return=False):
    daily = Decimal("20") if nil_return else Decimal("50")
    return min(daily * max(0, int(days_late)), Decimal("10000.00")).quantize(Decimal("0.01"))

def calculate_liability(output_tax, eligible_itc, reversal_itc=None, rcm_cash=None):
    """Net available ITC = eligible less reversals; RCM is added as cash-only tax."""
    reversal_itc = reversal_itc or {}
    rcm_cash = rcm_cash or {}
    net_credit = {h: max(Decimal("0"), money(eligible_itc.get(h, 0)) - money(reversal_itc.get(h, 0)))
                  for h in ("igst", "cgst", "sgst", "cess")}
    setoff = calculate_setoff(output_tax, net_credit)
    rcm = sum(money(v) for v in rcm_cash.values())
    setoff["rcm_cash_payable"] = rcm
    setoff["total_cash_payable_including_rcm"] = setoff["total_cash_payable"] + rcm
    setoff["net_itc"] = net_credit
    return setoff
