class Cart:
    def __init__(self):
        self.items = []  # (name, unit_price, qty)

    def add(self, name: str, price: float, qty: int = 1) -> None:
        if qty <= 0:
            raise ValueError("qty must be positive")
        self.items.append((name, price, qty))

    def subtotal(self) -> float:
        return sum(price * qty for _, price, qty in self.items)

    def total(self, discount_percent: float = 0) -> float:
        """Total after a percentage discount, rounded to 2 decimals."""
        if not 0 <= discount_percent <= 100:
            raise ValueError("discount_percent must be between 0 and 100")
        return round(self.subtotal() * (1 - discount_percent / 100), 2)
