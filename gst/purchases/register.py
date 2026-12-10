"""BR-06 (RCM) and purchase register ingestion with multi-line aggregation."""
from collections import defaultdict
from datetime import date
from decimal import Decimal
import re

from gst.domain.models import PurchaseInvoice, Tax, ZERO
from gst.domain.money import D, round_rupee

RCM_CATEGORIES = {
    "legal",
    "gta",
    "goods_transport",
    "advocate",
    "security",
    "sponsorship",
}


def normalize_invoice_no(number: str) -> str:
    """Case-insensitive normalization stripping leading zeros from each numeric run.

    Keeps alphabetic prefixes intact so 'INV-0012' matches 'inv-12' but not '0012'.
    """
    return re.sub(
        r"\d+",
        lambda m: m.group(0).lstrip("0") or "0",
        number.strip().upper(),
    )


def _to_date(val) -> date:
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val).strip())


def _to_bool(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "y"}


class PurchaseRegister:
    """Stores purchase lines, detects RCM, and aggregates per invoice."""

    def __init__(self, masters):
        self.masters = masters
        self._raw_lines: list[dict] = []
        self._payments: dict[tuple[str, str], date] = {}

    def add_line(
        self,
        supplier_code: str,
        number: str,
        invoice_date,
        taxable,
        igst=ZERO,
        cgst=ZERO,
        sgst=ZERO,
        cess=ZERO,
        category: str = "general",
        is_service: bool = False,
        common_input: bool = False,
        paid_on=None,
        rcm: bool | None = None,
        rate=None,
        cess_rate=ZERO,
        period: tuple[int, int] | None = None,
    ):
        if supplier_code not in self.masters.suppliers:
            raise ValueError(f"unknown supplier: {supplier_code}")
        supplier = self.masters.suppliers[supplier_code]
        inv_date = _to_date(invoice_date)
        taxable_d = D(taxable)
        if taxable_d < 0:
            raise ValueError("purchase taxable value cannot be negative")

        cat = category.strip().lower() if category else "general"
        if rcm is None:
            is_rcm = supplier.gstin is None and cat in RCM_CATEGORIES
        else:
            is_rcm = _to_bool(rcm)

        paid_date = _to_date(paid_on) if paid_on else None
        per = period or (inv_date.year, inv_date.month)

        self._raw_lines.append({
            "supplier": supplier,
            "number": number.strip(),
            "norm_number": normalize_invoice_no(number),
            "invoice_date": inv_date,
            "taxable": taxable_d,
            "igst": D(igst),
            "cgst": D(cgst),
            "sgst": D(sgst),
            "cess": D(cess),
            "rate": D(rate) if rate is not None else None,
            "cess_rate": D(cess_rate),
            "category": cat,
            "is_service": _to_bool(is_service) or is_rcm,
            "common_input": _to_bool(common_input),
            "paid_on": paid_date,
            "rcm": is_rcm,
            "period": per,
        })

    def record_payment(self, supplier_code: str, number: str, paid_on):
        if supplier_code not in self.masters.suppliers:
            raise ValueError(f"unknown supplier: {supplier_code}")
        key = (supplier_code, normalize_invoice_no(number))
        self._payments[key] = _to_date(paid_on)

    def invoices(self) -> list[PurchaseInvoice]:
        """Aggregate multi-line purchases by (supplier, normalized number, invoice_date)."""
        me = self.masters.taxpayer
        grouped: dict[tuple[str, str, date], list[dict]] = defaultdict(list)
        for row in self._raw_lines:
            key = (row["supplier"].code, row["norm_number"], row["invoice_date"])
            grouped[key].append(row)

        result: list[PurchaseInvoice] = []
        for (sup_code, norm_no, inv_date), rows in grouped.items():
            first = rows[0]
            supplier = first["supplier"]
            taxable = sum((r["taxable"] for r in rows), ZERO)

            igst = sum((r["igst"] for r in rows), ZERO)
            cgst = sum((r["cgst"] for r in rows), ZERO)
            sgst = sum((r["sgst"] for r in rows), ZERO)
            cess = sum((r["cess"] for r in rows), ZERO)

            # Compute tax from rate if explicit tax heads were not provided
            has_explicit_tax = any(v > ZERO for v in (igst, cgst, sgst, cess))
            is_rcm = any(r["rcm"] for r in rows)
            if not has_explicit_tax and any(r["rate"] is not None for r in rows):
                if supplier.gstin is not None or is_rcm:
                    intra = me is not None and supplier.state == me.state
                    for r in rows:
                        if r["rate"] is not None and r["rate"] > ZERO:
                            full = r["taxable"] * r["rate"] / 100
                            if intra:
                                cgst += full / 2
                                sgst += full / 2
                            else:
                                igst += full
                        if r["cess_rate"] > ZERO:
                            cess += r["taxable"] * r["cess_rate"] / 100
                    igst = round_rupee(igst)
                    cgst = round_rupee(cgst)
                    sgst = round_rupee(sgst)
                    cess = round_rupee(cess)

            # Unregistered non-RCM purchases carry no GST credit
            if supplier.gstin is None and not is_rcm:
                tax = Tax()
            else:
                tax = Tax(igst, cgst, sgst, cess)

            paid_dates = [r["paid_on"] for r in rows if r["paid_on"] is not None]
            paid_on = self._payments.get((sup_code, norm_no)) or (
                max(paid_dates) if paid_dates else None
            )

            result.append(
                PurchaseInvoice(
                    supplier=supplier,
                    number=first["number"],
                    invoice_date=inv_date,
                    taxable=taxable,
                    tax=tax,
                    category=first["category"],
                    is_service=any(r["is_service"] for r in rows),
                    common_input=any(r["common_input"] for r in rows),
                    paid_on=paid_on,
                    rcm=is_rcm,
                    period=first["period"],
                )
            )
        return sorted(result, key=lambda p: (p.invoice_date, p.supplier.code, p.number))

    def for_period(self, year: int, month: int) -> list[PurchaseInvoice]:
        return [p for p in self.invoices() if p.period == (year, month)]
