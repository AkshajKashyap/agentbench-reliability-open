class Ledger:
    def __init__(self):
        self._balances = {"A": 10, "B": 5, "C": 0}
        self._transactions = {}

    def snapshot(self):
        return dict(self._balances)

    def submit(self, tx_id, source, destination, amount):
        if (
            not isinstance(tx_id, str)
            or not tx_id
            or not isinstance(source, str)
            or not isinstance(destination, str)
            or source not in self._balances
            or destination not in self._balances
            or source == destination
            or type(amount) is not int
            or amount <= 0
        ):
            return "invalid"

        request = (source, destination, amount)
        if tx_id in self._transactions:
            original, status = self._transactions[tx_id]
            return status if request == original else "conflict"

        if self._balances[source] >= amount:
            self._balances[source] -= amount
            self._balances[destination] += amount
            status = "applied"
        else:
            status = "insufficient_funds"

        self._transactions[tx_id] = (request, status)
        return status
