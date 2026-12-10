"""BR-01 (place of supply, tax type) and BR-02 (rates, cess, rounding)."""
from gst.domain.models import Tax, ZERO
from gst.domain.money import round_rupee


def place_of_supply(supplier_state, customer, is_service, delivery_state=None):
    if is_service:
        # no address on record: fall back to the supplier's state
        return customer.state or supplier_state
    state = (delivery_state.strip().upper() if delivery_state else None) or customer.state
    if not state:
        raise ValueError("goods need a delivery state or customer state")
    return state


def compute_tax(lines, supplier_state, pos):
    """Return (taxable value, Tax). Round once per head, after adding all lines."""
    if not lines:
        raise ValueError("document has no lines")
    taxable = igst = cgst = sgst = cess = ZERO
    intra_state = supplier_state == pos
    for line in lines:
        if line.qty <= 0 or line.price < 0:
            raise ValueError("quantity must be positive and price not negative")
        value = line.qty * line.price
        taxable += value
        full = value * line.item.rate / 100
        if intra_state:
            cgst += full / 2
            sgst += full / 2
        else:
            igst += full
        cess += value * line.item.cess_rate / 100
    return taxable, Tax(round_rupee(igst), round_rupee(cgst),
                        round_rupee(sgst), round_rupee(cess))


def compute_exempt_taxable(lines):
    """Return sum of taxable values for 0%-rated (exempt) lines."""
    return sum(
        (line.qty * line.price for line in lines if line.item.rate == ZERO),
        ZERO,
    )
