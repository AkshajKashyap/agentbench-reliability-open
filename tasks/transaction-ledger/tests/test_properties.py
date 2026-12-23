from hypothesis import given, note, settings, strategies as st


START = {"A": 10, "B": 5, "C": 0}
REQUESTS = st.tuples(
    st.sampled_from(("t1", "t2", "t3", "")),
    st.sampled_from(("A", "B", "C", "unknown")),
    st.sampled_from(("A", "B", "C", "unknown")),
    st.one_of(st.integers(min_value=-1, max_value=16), st.booleans()),
)
VALID_ACCOUNTS = st.sampled_from(tuple(START))


@st.composite
def conflict_sequences(draw):
    prefix = draw(st.lists(REQUESTS, max_size=17))
    intervening = draw(st.lists(REQUESTS, max_size=5))
    source = draw(VALID_ACCOUNTS)
    destination = draw(st.sampled_from(tuple(account for account in START if account != source)))
    amount = draw(st.integers(min_value=1, max_value=16))
    original = ("replay", source, destination, amount)
    conflict = ("replay", source, destination, amount + 1)
    return [*prefix, original, conflict, *intervening, original]


def balances_from_history(history):
    balances = START.copy()
    for (_, source, destination, amount), status in history:
        if status == "applied":
            balances[source] -= amount
            balances[destination] += amount
    return balances


def expected_status(request, history):
    tx_id, source, destination, amount = request
    if (
        not tx_id
        or source not in START
        or destination not in START
        or source == destination
        or type(amount) is bool
        or amount <= 0
    ):
        return "invalid"

    for previous, status in history:
        if previous[0] == tx_id:
            return status if previous == request else "conflict"

    available = balances_from_history(history)[source]
    status = "insufficient_funds" if amount > available else "applied"
    history.append((request, status))
    return status


@settings(max_examples=300, derandomize=True, database=None, deadline=None)
@given(requests=st.one_of(st.lists(REQUESTS, min_size=1, max_size=25), conflict_sequences()))
def test_transaction_sequences_match_history_model(new_ledger, requests):
    ledger = new_ledger()
    history = []
    assert ledger.snapshot() == START
    for index, request in enumerate(requests):
        note(f"step {index}: {request!r}")
        expected = expected_status(request, history)
        assert ledger.submit(*request) == expected
        assert ledger.snapshot() == balances_from_history(history)
