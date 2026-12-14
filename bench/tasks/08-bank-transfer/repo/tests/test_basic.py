import pytest
from bank import Bank, InsufficientFunds


def test_transfer():
    bank = Bank()
    bank.open("alice", 100)
    bank.open("bob", 10)
    bank.transfer("alice", "bob", 30)
    assert bank.accounts["alice"].balance == 70
    assert bank.accounts["bob"].balance == 40
    assert bank.log == [("alice", "bob", 30)]


def test_insufficient_funds():
    bank = Bank()
    bank.open("alice", 10)
    bank.open("bob")
    with pytest.raises(InsufficientFunds):
        bank.transfer("alice", "bob", 50)
