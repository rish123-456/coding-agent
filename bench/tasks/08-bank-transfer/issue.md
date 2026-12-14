Money disappears when a transfer fails

If the receiving account is frozen, `bank.transfer("alice", "bob", 50)` raises
`AccountFrozen` - correct - but alice's balance has already been reduced by 50, and the
money is gone. A transfer must be all-or-nothing: if it fails for any reason, both balances
must stay unchanged and nothing should be added to `bank.log`.

Also, transferring money from an account to itself should raise ValueError.
