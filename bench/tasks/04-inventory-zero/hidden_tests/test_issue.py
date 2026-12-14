from inventory import Inventory


def test_sold_out_not_listed():
    inv = Inventory()
    inv.add("pen", 2)
    inv.add("book", 1)
    inv.remove("pen", 2)
    assert inv.available_items() == ["book"]
    assert inv.quantity("pen") == 0


def test_partial_remove_still_listed_and_restock():
    inv = Inventory()
    inv.add("pen", 2)
    inv.remove("pen", 1)
    assert inv.available_items() == ["pen"]
    inv.remove("pen", 1)
    inv.add("pen", 4)
    assert inv.available_items() == ["pen"]
    assert inv.quantity("pen") == 4
