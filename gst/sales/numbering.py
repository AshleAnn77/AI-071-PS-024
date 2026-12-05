"""BR-04: sequential numbers per financial year, and cancellation."""
from datetime import timedelta

WINDOW = timedelta(hours=24)


def fy_start(day) -> int:
    return day.year if day.month >= 4 else day.year - 1


class NumberSeries:
    def __init__(self):
        self._last = {}

    def next(self, prefix, day) -> str:
        year = fy_start(day)
        count = self._last.get((prefix, year), 0) + 1
        self._last[(prefix, year)] = count
        return f"{prefix}/{year % 100:02d}-{(year + 1) % 100:02d}/{count:04d}"


def cancel(doc, when):
    if doc.status != "VALID":
        raise ValueError(f"cannot cancel a document that is {doc.status}")
    start = doc.irn_at or doc.issued_at   # assumption when there is no IRN
    if not start <= when <= start + WINDOW:
        raise ValueError("cancellation is allowed only within 24 hours")
    doc.status = "CANCELLED"              # the number is kept