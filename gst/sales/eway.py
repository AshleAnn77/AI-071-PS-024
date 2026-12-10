"""Stretch goal: E-way bill requirement and validity by distance."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
import math

from gst.domain.money import D

EWAY_THRESHOLD = D("50000")
KM_PER_DAY = 200


@dataclass(frozen=True)
class EwayBill:
    document_number: str
    consignment_value: Decimal
    distance_km: int
    generated_at: datetime
    valid_until: datetime
    required: bool


def eway_required(doc) -> bool:
    """E-way bill is required for valid goods movement with consignment value > Rs 50,000."""
    if doc.status != "VALID":
        return False
    has_goods = any(not line.item.is_service for line in doc.lines) if doc.lines else True
    if not has_goods:
        return False
    consignment_value = doc.taxable + doc.tax.total()
    return consignment_value > EWAY_THRESHOLD


def eway_validity_days(distance_km: int) -> int:
    if distance_km <= 0:
        raise ValueError("distance_km must be positive")
    return max(1, math.ceil(distance_km / KM_PER_DAY))


def generate_eway_bill(doc, distance_km: int, generated_at: datetime | None = None) -> EwayBill:
    req = eway_required(doc)
    gen_at = generated_at or doc.issued_at
    days = eway_validity_days(distance_km) if req else 0
    valid_until = gen_at + timedelta(days=days)
    return EwayBill(
        document_number=doc.number,
        consignment_value=doc.taxable + doc.tax.total(),
        distance_km=distance_km,
        generated_at=gen_at,
        valid_until=valid_until,
        required=req,
    )
