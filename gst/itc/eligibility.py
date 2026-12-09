from decimal import Decimal

ZERO = Decimal("0")
HEADS = ("igst", "cgst", "sgst", "cess")
MATCHABLE = {"MATCHED", "MISMATCH_AMOUNT"}
BLOCKED_CATEGORIES = {"motor_vehicle", "food", "club_membership"}

def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))

def decide_itc(line, periods_missing=0):
    """Return ITC decision for one reconciled purchase line.

    Expected keys: match_status, blocked/category, books_tax and two_b_tax
    (tax amounts may instead be directly on the line).
    """
    status = str(line.get("match_status", "MISSING_IN_2B")).upper()
    category = str(line.get("category", "")).lower()
    blocked = bool(line.get("blocked", False)) or category in BLOCKED_CATEGORIES
    books = line.get("books_tax", line)
    two_b = line.get("two_b_tax", line)
    amounts = {h: ZERO for h in HEADS}

    if blocked:
        return {"invoice_no": line.get("invoice_no"), "decision": "INELIGIBLE",
                "eligible_itc": amounts.copy(), "held_itc": amounts.copy(),
                "blocked_itc": {h: money(books.get(h, 0)) for h in HEADS}}

    if status in MATCHABLE:
        for h in HEADS:
            b, t = money(books.get(h, 0)), money(two_b.get(h, books.get(h, 0)))
            amounts[h] = min(b, t) if status == "MISMATCH_AMOUNT" else b
        return {"invoice_no": line.get("invoice_no"), "decision": "ELIGIBLE",
                "eligible_itc": amounts, "held_itc": {h: ZERO for h in HEADS},
                "blocked_itc": {h: ZERO for h in HEADS}}

    if status == "MISSING_IN_2B":
        decision = "PENDING" if periods_missing >= 2 else "HELD"
        held = {h: money(books.get(h, 0)) for h in HEADS}
        return {"invoice_no": line.get("invoice_no"), "decision": decision,
                "eligible_itc": amounts.copy(), "held_itc": held,
                "blocked_itc": amounts.copy()}

    return {"invoice_no": line.get("invoice_no"), "decision": "NO_ITC",
            "eligible_itc": amounts.copy(), "held_itc": amounts.copy(),
            "blocked_itc": amounts.copy()}

def summarize_itc(decisions):
    result = {k: {h: ZERO for h in HEADS} for k in ("eligible", "held", "blocked")}
    for d in decisions:
        for output, source in (("eligible", "eligible_itc"), ("held", "held_itc"), ("blocked", "blocked_itc")):
            for h in HEADS:
                result[output][h] += money(d[source].get(h, 0))
    return result
