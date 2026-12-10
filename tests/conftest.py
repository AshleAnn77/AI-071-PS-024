import pytest

from gst.domain.models import Line
from gst.domain.money import D
from gst.sales.masters import Masters
from gst.sales.register import SalesBook


@pytest.fixture
def book():
    m = Masters()
    m.register_taxpayer("29ABCDE1234F1Z5", "KA", "60000000")
    m.add_customer("B2B", "KA", "29PQRSX5678K1Z2")
    m.add_customer("B2C", "KA")
    m.add_customer("WALKIN")
    m.add_item("GOODS", "8471", 18)
    m.add_item("SERVICE", "9983", 18, is_service=True)
    m.add_item("DRINK", "2202", 28, cess_rate=12)
    return SalesBook(m)


@pytest.fixture
def line(book):
    def make(code="GOODS", qty=1, price=1000):
        return Line(book.masters.items[code], D(qty), D(price))
    return make