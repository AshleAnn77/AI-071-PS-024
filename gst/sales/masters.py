import re

from gst.domain.models import Customer, Item, Taxpayer, ZERO
from gst.domain.money import D

GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]")
SLABS = {D(0), D(5), D(12), D(18), D(28)}


def check_gstin(gstin: str) -> str:
    gstin = gstin.strip().upper()
    if not GSTIN.fullmatch(gstin):
        raise ValueError(f"invalid GSTIN: {gstin}")
    return gstin


class Masters:
    def __init__(self):
        self.taxpayer = None
        self.customers = {}
        self.items = {}

    def register_taxpayer(self, gstin, state, turnover):
        self.taxpayer = Taxpayer(check_gstin(gstin), state, D(turnover))
        return self.taxpayer

    def add_customer(self, code, state=None, gstin=None):
        if code in self.customers:
            raise ValueError(f"duplicate customer: {code}")
        if gstin:
            gstin = check_gstin(gstin)
            if not state:
                raise ValueError("registered customer needs a state")
        self.customers[code] = Customer(code, gstin or None, state or None)
        return self.customers[code]

    def add_item(self, code, hsn, rate, cess_rate=ZERO, is_service=False):
        if code in self.items:
            raise ValueError(f"duplicate item: {code}")
        if D(rate) not in SLABS:
            raise ValueError(f"rate {rate} is not an allowed slab")
        if D(cess_rate) < 0:
            raise ValueError("cess rate cannot be negative")
        self.items[code] = Item(code, hsn, D(rate), D(cess_rate), is_service)
        return self.items[code]