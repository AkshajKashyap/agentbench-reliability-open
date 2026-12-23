# Implement an in-memory transaction ledger

Implement the `Ledger` class in `/app/ledger.py`. Use the Python standard
library. Each new ledger starts with balances of A = 10, B = 5, C = 0,
measured in integer units. Keep state per instance.

- `snapshot()` returns an independent dictionary with the three balances.
- `submit(tx_id, source, destination, amount)` returns one status string.
  Validate the request first. Return `"invalid"` if the ID is invalid, either
  account is unknown, both accounts are equal, or the amount is invalid.
  A valid ID is a nonempty string. Account identifiers are strings. A valid
  amount is a positive integer, excluding booleans. Inputs are ordinary
  Python values, including invalid ones such as lists and `None`.
- The first valid request for an ID is recorded. If the source has enough
  funds, transfer the amount and return `"applied"`. Otherwise return
  `"insufficient_funds"` and preserve the balances.
- On a valid request with a recorded ID, return its original status if the
  source, destination, and amount match. Otherwise return `"conflict"`.
  Both outcomes preserve balances and the original record. Invalid requests
  preserve balances and all records.

The service is single-threaded and in-memory. Calls are synchronous.
