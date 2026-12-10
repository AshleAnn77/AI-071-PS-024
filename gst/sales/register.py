"""Creates sales documents and builds the outward register."""
from decimal import Decimal
from gst.domain.models import Document, Line, Tax, ZERO
from gst.domain.money import D
from gst.sales import irn, notes, numbering
from gst.sales.tax import compute_exempt_taxable, compute_tax, place_of_supply


class SalesBook:
    def __init__(self, masters):
        self.masters = masters
        self.series = numbering.NumberSeries()
        self.docs = {}

    def find(self, number):
        if number not in self.docs:
            raise ValueError(f"unknown document number: {number}")
        return self.docs[number]

    def line(self, item_code, qty, price):
        if item_code not in self.masters.items:
            raise ValueError(f"unknown item: {item_code}")
        return Line(self.masters.items[item_code], D(qty), D(price))

    def invoice(self, customer_code, lines, issued_at, delivery_state=None,
                regenerated_from=None):
        me = self.masters.taxpayer
        if me is None:
            raise ValueError("register the taxpayer first")
        if customer_code not in self.masters.customers:
            raise ValueError(f"unknown customer: {customer_code}")
        customer = self.masters.customers[customer_code]
        is_service = all(line.item.is_service for line in lines)
        pos = place_of_supply(me.state, customer, is_service, delivery_state)
        status = "PENDING_IRN" if irn.irn_required(me, customer) else "VALID"
        return self._add("INVOICE", "INV", customer, lines, issued_at, pos, status,
                         delivery_state=delivery_state,
                         regenerated_from=regenerated_from)

    def regenerate(self, invalid_number, issued_at, irn_at=None):
        """Regenerate an INVALID_IRN invoice with a fresh sequential number."""
        old = self.find(invalid_number)
        if old.status != "INVALID_IRN":
            raise ValueError(f"only INVALID_IRN invoices can be regenerated, got {old.status}")
        if not old.lines:
            raise ValueError("cannot regenerate invoice without stored lines")
        new_doc = self.invoice(old.customer.code, list(old.lines), issued_at,
                               delivery_state=old.delivery_state,
                               regenerated_from=old.number)
        if irn_at is not None and new_doc.status == "PENDING_IRN":
            self.generate_irn(new_doc.number, irn_at)
        return new_doc

    def credit_note(self, original_no, lines, issued_at):
        original = self.find(original_no)
        earlier = [d for d in self.docs.values()
                   if d.kind == "CREDIT_NOTE" and d.original == original_no
                   and d.status != "CANCELLED"]
        taxable, _ = compute_tax(lines, self.masters.taxpayer.state,
                                 original.place_of_supply)
        notes.check_credit(original, earlier, taxable, issued_at)
        return self._add("CREDIT_NOTE", "CRN", original.customer, lines, issued_at,
                         original.place_of_supply, "VALID", original_no)

    def debit_note(self, original_no, lines, issued_at):
        original = self.find(original_no)
        notes.check_note(original, issued_at)
        return self._add("DEBIT_NOTE", "DBN", original.customer, lines, issued_at,
                         original.place_of_supply, "VALID", original_no)

    def generate_irn(self, number, at):
        doc = self.find(number)
        irn.apply_irn(doc, self.masters.taxpayer.gstin, at)
        return doc

    def expire_pending(self, now):
        for doc in self.docs.values():
            irn.expire_if_overdue(doc, now)

    def cancel(self, number, when):
        doc = self.find(number)
        if any(d.original == number and d.status != "CANCELLED"
               for d in self.docs.values()):
            raise ValueError("invoice already has a credit or debit note")
        numbering.cancel(doc, when)

    def _add(self, kind, prefix, customer, lines, issued_at, pos, status,
             original=None, delivery_state=None, regenerated_from=None):
        # work out the tax first, so a rejected document never uses up a number
        taxable, tax = compute_tax(lines, self.masters.taxpayer.state, pos)
        exempt_taxable = compute_exempt_taxable(lines)
        number = self.series.next(prefix, issued_at.date())
        doc = Document(kind, number, customer, issued_at, pos, taxable, tax,
                       status, original=original, lines=tuple(lines),
                       exempt_taxable=exempt_taxable,
                       delivery_state=delivery_state,
                       regenerated_from=regenerated_from)
        self.docs[number] = doc
        return doc

    def outward_register(self, year, month, as_of=None):
        """VALID and CANCELLED documents of one month, in date order."""
        if as_of is not None:
            self.expire_pending(as_of)
        rows = [d for d in self.docs.values()
                if (d.issued_at.year, d.issued_at.month) == (year, month)
                and d.status in ("VALID", "CANCELLED")]
        return sorted(rows, key=lambda d: (d.issued_at, d.number))

    def totals(self, year, month, as_of=None) -> Tax:
        """Net outward tax for the month. Person C uses this."""
        sums = {"igst": ZERO, "cgst": ZERO, "sgst": ZERO, "cess": ZERO}
        for doc in self.outward_register(year, month, as_of=as_of):
            if doc.status == "CANCELLED":
                continue
            sign = -1 if doc.kind == "CREDIT_NOTE" else 1
            for head in sums:
                sums[head] += sign * getattr(doc.tax, head)
        return Tax(**sums)

    def turnover_summary(self, year, month, as_of=None) -> tuple[Decimal, Decimal]:
        """Return (exempt_turnover, total_turnover) net of credit notes for the month."""
        exempt = ZERO
        total = ZERO
        for doc in self.outward_register(year, month, as_of=as_of):
            if doc.status == "CANCELLED":
                continue
            sign = -1 if doc.kind == "CREDIT_NOTE" else 1
            exempt += sign * doc.exempt_taxable
            total += sign * doc.taxable
        return max(ZERO, exempt), max(ZERO, total)
