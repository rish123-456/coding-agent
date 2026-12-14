import pytest
from bank import AccountFrozen, Bank


def test_frozen_destination_keeps_balances():
    bank = Bank()
    bank.open("alice", 100)
    bob = bank.open("bob", 5)
    bob.frozen = True
    with pytest.raises(AccountFrozen):
        bank.transfer("alice", "bob", 50)
    assert bank.accounts["alice"].balance == 100
    assert bank.accounts["bob"].balance == 5
    assert bank.log == []


def test_invalid_amount_keeps_balances():
    bank = Bank()
    bank.open("alice", 100)
    bank.open("bob", 0)
    with pytest.raises(ValueError):
        bank.transfer("alice", "bob", -5)
    assert bank.accounts["alice"].balance == 100
    assert bank.log == []


def test_self_transfer_rejected():
    bank = Bank()
    bank.open("alice", 100)
    with pytest.raises(ValueError):
        bank.transfer("alice", "alice", 10)
    assert bank.accounts["alice"].balance == 100
