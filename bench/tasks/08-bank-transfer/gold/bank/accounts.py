from .errors import AccountFrozen, InsufficientFunds


class Account:
    def __init__(self, owner: str, balance: float = 0, frozen: bool = False):
        self.owner = owner
        self.balance = balance
        self.frozen = frozen

    def withdraw(self, amount: float) -> None:
        if self.frozen:
            raise AccountFrozen(self.owner)
        if amount <= 0:
            raise ValueError("amount must be positive")
        if amount > self.balance:
            raise InsufficientFunds(self.owner)
        self.balance -= amount

    def deposit(self, amount: float) -> None:
        if self.frozen:
            raise AccountFrozen(self.owner)
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.balance += amount


class Bank:
    def __init__(self):
        self.accounts = {}
        self.log = []

    def open(self, owner: str, balance: float = 0) -> Account:
        acc = Account(owner, balance)
        self.accounts[owner] = acc
        return acc

    def transfer(self, src: str, dst: str, amount: float) -> None:
        if src == dst:
            raise ValueError("cannot transfer to the same account")
        a, b = self.accounts[src], self.accounts[dst]
        a.withdraw(amount)
        try:
            b.deposit(amount)
        except Exception:
            a.balance += amount  # roll back the withdrawal
            raise
        self.log.append((src, dst, amount))
