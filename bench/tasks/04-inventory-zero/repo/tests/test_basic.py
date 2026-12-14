import pytest
from inventory import Inventory


def test_add_and_quantity():
    inv = Inventory()
    inv.add("pen", 3)
    inv.add("pen", 2)
    assert inv.quantity("pen") == 5
    assert inv.available_items() == ["pen"]


def test_cannot_remove_more_than_stock():
    inv = Inventory()
    inv.add("pen", 1)
    with pytest.raises(ValueError):
        inv.remove("pen", 2)
