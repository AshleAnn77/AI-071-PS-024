"""BR-03: e-invoice applicability and the 24-hour IRN limit."""
import hashlib
from datetime import timedelta

THRESHOLD = 50_000_000          # Rs 5 crore
LIMIT = timedelta(hours=24)


def irn_required(taxpayer, customer) -> bool:
    return customer.gstin is not None and taxpayer.turnover > THRESHOLD


def apply_irn(doc, supplier_gstin, at):
    if doc.status != "PENDING_IRN":
        raise ValueError(f"IRN not expected: document is {doc.status}")
    if at < doc.issued_at:
        raise ValueError("IRN time is before the invoice time")
    if at - doc.issued_at > LIMIT:
        doc.status = "INVALID_IRN"
        return
    text = f"{supplier_gstin}|{doc.number}"
    doc.irn = hashlib.sha256(text.encode()).hexdigest()   # simulated IRN
    doc.irn_at = at
    doc.status = "VALID"


def expire_if_overdue(doc, now):
    if doc.status == "PENDING_IRN" and now - doc.issued_at > LIMIT:
        doc.status = "INVALID_IRN"