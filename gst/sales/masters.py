import re

from gst.domain.models import Customer, Item, Supplier, Taxpayer, ZERO
from gst.domain.money import D

GSTIN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]")
SLABS = {D(0), D(5), D(12), D(18), D(28)}


def check_gstin(gstin: str) -> str:
    gstin = gstin.strip().upper()
    if not GSTIN.fullmatch(gstin):
        raise ValueError(f"invalid GSTIN: {gstin}")
    return gstin


def norm_state(state: str | None) -> str | None:
    if state is None:
        return None
    s = state.strip().upper()
    return s or None


class Masters:
    def __init__(self):
        self.taxpayer = None
        self.customers = {}
        self.suppliers = {}
        self.items = {}

    def register_taxpayer(self, gstin, state, turnover):
        st = norm_state(state)
        if not st:
            raise ValueError("taxpayer needs a state")
        self.taxpayer = Taxpayer(check_gstin(gstin), st, D(turnover))
        return self.taxpayer

    def add_customer(self, code, state=None, gstin=None):
        if code in self.customers:
            raise ValueError(f"duplicate customer: {code}")
        st = norm_state(state)
        if gstin:
            gstin = check_gstin(gstin)
            if not st:
                raise ValueError("registered customer needs a state")
        self.customers[code] = Customer(code, gstin or None, st)
        return self.customers[code]

    def add_supplier(self, code, state, gstin=None, name=""):
        if code in self.suppliers:
            raise ValueError(f"duplicate supplier: {code}")
        st = norm_state(state)
        if not st:
            raise ValueError("supplier needs a state")
        gstin_val = check_gstin(gstin) if gstin else None
        self.suppliers[code] = Supplier(code, gstin_val, st, name)
        return self.suppliers[code]

    def add_item(self, code, hsn, rate, cess_rate=ZERO, is_service=False):
        if code in self.items:
            raise ValueError(f"duplicate item: {code}")
        if D(rate) not in SLABS:
            raise ValueError(f"rate {rate} is not an allowed slab")
        if D(cess_rate) < 0:
            raise ValueError("cess rate cannot be negative")
        self.items[code] = Item(code, hsn, D(rate), D(cess_rate), is_service)
        return self.items[code]
