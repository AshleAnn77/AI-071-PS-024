from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

ZERO = Decimal("0")


@dataclass(frozen=True)
class Taxpayer:
    gstin: str
    state: str
    turnover: Decimal


@dataclass(frozen=True)
class Customer:
    code: str
    gstin: str | None   # None means unregistered (B2C)
    state: str | None   # None means no address on record


@dataclass(frozen=True)
class Item:
    code: str
    hsn: str
    rate: Decimal
    cess_rate: Decimal = ZERO
    is_service: bool = False


@dataclass(frozen=True)
class Line:
    item: Item
    qty: Decimal
    price: Decimal


@dataclass(frozen=True)
class Tax:
    igst: Decimal = ZERO
    cgst: Decimal = ZERO
    sgst: Decimal = ZERO
    cess: Decimal = ZERO


@dataclass
class Document:
    kind: str               # INVOICE, CREDIT_NOTE, DEBIT_NOTE
    number: str
    customer: Customer
    issued_at: datetime
    place_of_supply: str
    taxable: Decimal
    tax: Tax
    status: str             # PENDING_IRN, VALID, INVALID_IRN, CANCELLED
    irn: str | None = None
    irn_at: datetime | None = None
    original: str | None = None   # invoice number, for notes