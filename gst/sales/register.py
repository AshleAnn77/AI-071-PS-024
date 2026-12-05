"""Creates sales documents and builds the outward register."""
from gst.domain.models import Document, Tax
from gst.sales import irn, notes, numbering
from gst.sales.tax import compute_tax, place_of_supply


class SalesBook:
    def __init__(self, masters):
        self.masters = masters
        self.series = numbering.NumberSeries()
        self.docs = {}

    def invoice(self, customer_code, lines, issued_at, delivery_state=None):
        me = self.masters.taxpayer
        customer = self.masters.customers[customer_code]
        is_service = all(line.item.is_service for line in lines)
        pos = place_of_supply(me.state, customer, is_service, delivery_state)
        status = "PENDING_IRN" if irn.irn_required(me, customer) else "VALID"
        return self._add("INVOICE", "INV", customer, lines, issued_at, pos, status)

    def credit_note(self, original_no, lines, issued_at):
        original = self.docs[original_no]
        earlier = [d for d in self.docs.values()
                   if d.kind == "CREDIT_NOTE" and d.original == original_no]
        taxable, _ = compute_tax(lines, self.masters.taxpayer.state,
                                 original.place_of_supply)
        notes.check_credit(original, earlier, taxable, issued_at)
        return self._add("CREDIT_NOTE", "CRN", original.customer, lines, issued_at,
                         original.place_of_supply, "VALID", original_no)

    def debit_note(self, original_no, lines, issued_at):
        original = self.docs[original_no]
        notes.check_note(original, issued_at)
        return self._add("DEBIT_NOTE", "DBN", original.customer, lines, issued_at,
                         original.place_of_supply, "VALID", original_no)

    def cancel(self, number, when):
        if any(d.original == number for d in self.docs.values()):
            raise ValueError("invoice already has a credit or debit note")
        numbering.cancel(self.docs[number], when)

    def _add(self, kind, prefix, customer, lines, issued_at, pos, status,
             original=None):
        # work out the tax first, so a rejected document never uses up a number
        taxable, tax = compute_tax(lines, self.masters.taxpayer.state, pos)
        number = self.series.next(prefix, issued_at.date())
        doc = Document(kind, number, customer, issued_at, pos, taxable, tax,
                       status, original=original)
        self.docs[number] = doc
        return doc

    def outward_register(self, year, month):
        """VALID and CANCELLED documents of one month, in date order."""
        rows = [d for d in self.docs.values()
                if (d.issued_at.year, d.issued_at.month) == (year, month)
                and d.status in ("VALID", "CANCELLED")]
        return sorted(rows, key=lambda d: (d.issued_at, d.number))

    def totals(self, year, month) -> Tax:
        """Net outward tax for the month. Person C uses this."""
        sums = {"igst": 0, "cgst": 0, "sgst": 0, "cess": 0}
        for doc in self.outward_register(year, month):
            if doc.status == "CANCELLED":
                continue
            sign = -1 if doc.kind == "CREDIT_NOTE" else 1
            for head in sums:
                sums[head] += sign * getattr(doc.tax, head)
        return Tax(**sums)