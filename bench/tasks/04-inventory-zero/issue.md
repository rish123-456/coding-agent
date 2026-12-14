Items with zero stock still appear in available_items()

    inv = Inventory()
    inv.add("pen", 2)
    inv.remove("pen", 2)
    inv.available_items()   # -> ['pen'], expected []

An item that is completely sold out should not be listed as available.
quantity("pen") should still return 0.
