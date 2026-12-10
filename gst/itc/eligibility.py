from decimal import Decimal, ROUND_HALF_UP

ZERO = Decimal("0")
HEADS = ("igst", "cgst", "sgst", "cess")
MATCHABLE = {"MATCHED", "MISMATCH_AMOUNT"}
BLOCKED_CATEGORIES = {"motor_vehicle", "food", "club_membership"}


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _zeros():
    return {h: ZERO for h in HEADS}


def decide_itc(line, periods_missing=0):
    """Return ITC decision for one reconciled purchase line.

    Expected keys: match_status, blocked/category, rcm, books_tax and two_b_tax
    (tax amounts may instead be directly on the line).
    """
    status = str(line.get("match_status", "MISSING_IN_2B")).upper()
    category = str(line.get("category", "")).lower()
    blocked = bool(line.get("blocked", False)) or category in BLOCKED_CATEGORIES
    rcm = bool(line.get("rcm", False)) or status == "RCM"
    books = line.get("books_tax", line)
    two_b = line.get("two_b_tax", line)

    if blocked:
        return {
            "invoice_no": line.get("invoice_no"),
            "decision": "INELIGIBLE",
            "eligible_itc": _zeros(),
            "held_itc": _zeros(),
            "pending_itc": _zeros(),
            "blocked_itc": {h: money(books.get(h, 0)) for h in HEADS},
        }

    if rcm:
        return {
            "invoice_no": line.get("invoice_no"),
            "decision": "ELIGIBLE",
            "eligible_itc": {h: money(books.get(h, 0)) for h in HEADS},
            "held_itc": _zeros(),
            "pending_itc": _zeros(),
            "blocked_itc": _zeros(),
        }

    if status in MATCHABLE:
        amounts = _zeros()
        for h in HEADS:
            b, t = money(books.get(h, 0)), money(two_b.get(h, books.get(h, 0)))
            amounts[h] = min(b, t) if status == "MISMATCH_AMOUNT" else b
        return {
            "invoice_no": line.get("invoice_no"),
            "decision": "ELIGIBLE",
            "eligible_itc": amounts,
            "held_itc": _zeros(),
            "pending_itc": _zeros(),
            "blocked_itc": _zeros(),
        }

    if status == "MISSING_IN_2B":
        missing_amt = {h: money(books.get(h, 0)) for h in HEADS}
        if periods_missing >= 2:
            return {
                "invoice_no": line.get("invoice_no"),
                "decision": "PENDING",
                "eligible_itc": _zeros(),
                "held_itc": _zeros(),
                "pending_itc": missing_amt,
                "blocked_itc": _zeros(),
            }
        return {
            "invoice_no": line.get("invoice_no"),
            "decision": "HELD",
            "eligible_itc": _zeros(),
            "held_itc": missing_amt,
            "pending_itc": _zeros(),
            "blocked_itc": _zeros(),
        }

    return {
        "invoice_no": line.get("invoice_no"),
        "decision": "NO_ITC",
        "eligible_itc": _zeros(),
        "held_itc": _zeros(),
        "pending_itc": _zeros(),
        "blocked_itc": _zeros(),
    }


def summarize_itc(decisions):
    result = {k: {h: ZERO for h in HEADS} for k in ("eligible", "held", "blocked", "pending")}
    for d in decisions:
        for output, source in (
            ("eligible", "eligible_itc"),
            ("held", "held_itc"),
            ("blocked", "blocked_itc"),
            ("pending", "pending_itc"),
        ):
            src = d.get(source, {})
            for h in HEADS:
                result[output][h] += money(src.get(h, 0))
    return result
