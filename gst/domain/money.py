from decimal import Decimal, ROUND_HALF_UP


def D(value) -> Decimal:
    return Decimal(str(value))


def round_rupee(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def round_paise(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
