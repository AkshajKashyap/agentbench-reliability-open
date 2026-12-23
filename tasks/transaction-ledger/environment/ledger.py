class Ledger:
    def snapshot(self):
        return {"A": 10, "B": 5, "C": 0}

    def submit(self, tx_id, source, destination, amount):
        raise NotImplementedError
