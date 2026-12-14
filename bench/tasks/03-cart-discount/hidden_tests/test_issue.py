import pytest
from shop import Cart


def make(subtotal):
    c = Cart()
    c.add("thing", subtotal)
    return c


def test_percentage_discount():
    assert make(250).total(10) == 225.0
    assert make(99.99).total(33) == 66.99
    assert make(80).total(100) == 0


def test_invalid_discount():
    for bad in (-5, 150):
        with pytest.raises(ValueError):
            make(100).total(bad)
