from decimal import Decimal
from .eligibility import money

HEADS = ("igst", "cgst", "sgst", "cess")

def calculate_setoff(output_tax, available_itc):
    """Apply project set-off order, returning allocations, cash liability, unused credit.
    Cess is kept isolated unless the team defines a cess utilisation rule.
    """
    liability = {h: money(output_tax.get(h, 0)) for h in HEADS}
    credit = {h: money(available_itc.get(h, 0)) for h in HEADS}
    allocations = []
    def use(source, targets):
        for target in targets:
            amount = min(credit[source], liability[target])
            if amount > 0:
                credit[source] -= amount
                liability[target] -= amount
                allocations.append({"credit_head": source, "liability_head": target, "amount": amount})
    use("igst", ["igst", "cgst", "sgst"])
    use("cgst", ["cgst", "igst"])
    use("sgst", ["sgst", "igst"])
    # Cess credit/liability remain separate; no cess rule was specified in brief.
    return {"allocations": allocations, "cash_payable": liability,
            "total_cash_payable": sum(liability.values()), "unused_itc": credit}
