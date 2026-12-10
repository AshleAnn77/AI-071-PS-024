from dataclasses import dataclass, field
from datetime import date, datetime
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
class Supplier:
    code: str
    gstin: str | None   # None means unregistered supplier
    state: str
    name: str = ""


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

    def as_dict(self) -> dict[str, Decimal]:
        return {
            "igst": self.igst,
            "cgst": self.cgst,
            "sgst": self.sgst,
            "cess": self.cess,
        }

    def total(self) -> Decimal:
        return self.igst + self.cgst + self.sgst + self.cess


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
    lines: tuple[Line, ...] = ()
    exempt_taxable: Decimal = ZERO
    delivery_state: str | None = None
    regenerated_from: str | None = None


@dataclass
class PurchaseInvoice:
    supplier: Supplier
    number: str
    invoice_date: date
    taxable: Decimal
    tax: Tax
    category: str = "general"
    is_service: bool = False
    common_input: bool = False
    paid_on: date | None = None
    rcm: bool = False
    period: tuple[int, int] | None = None

    @property
    def supplier_gstin(self) -> str | None:
        return self.supplier.gstin


@dataclass
class Gstr2bLine:
    supplier_gstin: str
    number: str
    invoice_date: date
    taxable: Decimal
    tax: Tax
    period: tuple[int, int]


@dataclass
class MatchResult:
    status: str             # MATCHED, MISMATCH_AMOUNT, MISSING_IN_2B, MISSING_IN_BOOKS, RCM
    purchase: PurchaseInvoice | None = None
    gstr2b: Gstr2bLine | None = None
    differences: dict[str, Decimal] = field(default_factory=dict)
    period: tuple[int, int] | None = None
    periods_missing: int = 0


@dataclass
class ItcEntry:
    match_result: MatchResult
    decision: str           # ELIGIBLE, HELD, PENDING, INELIGIBLE, NO_ITC, REVERSED
    eligible: dict[str, Decimal]
    held: dict[str, Decimal]
    blocked: dict[str, Decimal]
    pending: dict[str, Decimal] = field(default_factory=dict)
    reversed_180: dict[str, Decimal] = field(default_factory=dict)
    reavailed: dict[str, Decimal] = field(default_factory=dict)
    reversed_exempt: dict[str, Decimal] = field(default_factory=dict)
    claim_period: tuple[int, int] | None = None
    claim_date: date | None = None
    periods_missing: int = 0
    reversal_interest: Decimal = ZERO
    reason: str = ""


@dataclass
class PeriodSummary:
    period: tuple[int, int]
    outward_tax: Tax
    exempt_turnover: Decimal
    total_turnover: Decimal
    itc_summary: dict[str, dict[str, Decimal]]
    reversals_180: dict[str, Decimal]
    reavailments_180: dict[str, Decimal]
    reversals_exempt: dict[str, Decimal]
    reversal_interest: Decimal
    rcm_cash: dict[str, Decimal]
    opening_carry_forward: dict[str, Decimal]
    liability_result: dict
    carried_forward: dict[str, Decimal]
    due_date: date
    payment_date: date | None
    days_late: int
    interest: Decimal
    late_fee: Decimal
    is_nil_return: bool
