import pytest
from shop import Cart


def test_subtotal():
    c = Cart()
    c.add("pen", 10, 3)
    c.add("book", 120)
    assert c.subtotal() == 150


def test_no_discount():
    c = Cart()
    c.add("pen", 10, 3)
    assert c.total() == 30


def test_qty_must_be_positive():
    with pytest.raises(ValueError):
        Cart().add("pen", 10, 0)
