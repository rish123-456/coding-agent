class Inventory:
    def __init__(self):
        self._stock = {}

    def add(self, item: str, qty: int) -> None:
        if qty <= 0:
            raise ValueError("qty must be positive")
        self._stock[item] = self._stock.get(item, 0) + qty

    def remove(self, item: str, qty: int) -> None:
        if self._stock.get(item, 0) < qty:
            raise ValueError(f"not enough {item} in stock")
        self._stock[item] -= qty
        if self._stock[item] == 0:
            del self._stock[item]

    def quantity(self, item: str) -> int:
        return self._stock.get(item, 0)

    def available_items(self) -> list:
        return sorted(self._stock)
