from .eligibility import money

HEADS = ("igst", "cgst", "sgst", "cess")


def calculate_setoff(output_tax, available_itc):
    """Apply project set-off order, returning allocations, cash liability, unused credit.

    BR-10:
    - IGST credit -> IGST, then CGST, then SGST
    - CGST credit -> CGST, then IGST
    - SGST credit -> SGST, then IGST
    - CGST and SGST never cross-set-off
    - Cess credit -> Cess only
    """
    liability = {h: max(money(0), money(output_tax.get(h, 0))) for h in HEADS}
    credit = {h: max(money(0), money(available_itc.get(h, 0))) for h in HEADS}
    allocations = []

    def use(source, targets):
        for target in targets:
            amount = min(credit[source], liability[target])
            if amount > 0:
                credit[source] -= amount
                liability[target] -= amount
                allocations.append({
                    "credit_head": source,
                    "liability_head": target,
                    "amount": amount,
                })

    use("igst", ["igst", "cgst", "sgst"])
    use("cgst", ["cgst", "igst"])
    use("sgst", ["sgst", "igst"])
    use("cess", ["cess"])

    return {
        "allocations": allocations,
        "cash_payable": liability,
        "total_cash_payable": sum(liability.values()),
        "unused_itc": credit,
    }
