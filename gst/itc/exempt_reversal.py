from decimal import Decimal, ROUND_HALF_UP

from .eligibility import HEADS, money


def calculate_exempt_reversal(common_itc, exempt_turnover, total_turnover):
    exempt, total = Decimal(str(exempt_turnover)), Decimal(str(total_turnover))
    if total < 0 or exempt < 0 or exempt > total:
        raise ValueError("Turnover must satisfy 0 <= exempt <= total")
    ratio = exempt / total if total else Decimal("0")
    reversed_itc = {
        h: (money(common_itc.get(h, 0)) * ratio).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        for h in HEADS
    }
    remaining = {h: money(common_itc.get(h, 0)) - reversed_itc[h] for h in HEADS}
    return {"ratio": ratio, "reversed_itc": reversed_itc, "remaining_itc": remaining}
