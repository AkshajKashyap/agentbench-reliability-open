import pytest


def test_transfer_can_use_entire_balance(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("pay", "A", "C", 10) == "applied"
    assert ledger.snapshot() == {"A": 0, "B": 5, "C": 10}


def test_overdraw_preserves_balances(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("pay", "B", "C", 6) == "insufficient_funds"
    assert ledger.snapshot() == {"A": 10, "B": 5, "C": 0}


def test_immediate_retry_and_conflict(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("pay", "A", "C", 3) == "applied"
    assert ledger.submit("pay", "A", "C", 3) == "applied"
    assert ledger.submit("pay", "A", "C", 2) == "conflict"
    assert ledger.snapshot() == {"A": 7, "B": 5, "C": 3}


def test_conflict_preserves_original_replay(new_ledger):
    ledger = new_ledger()
    original = ("pay", "A", "C", 3)
    assert ledger.submit(*original) == "applied"
    assert ledger.submit("pay", "A", "C", 2) == "conflict"
    assert ledger.submit(*original) == "applied"
    assert ledger.snapshot() == {"A": 7, "B": 5, "C": 3}


def test_decline_is_replayed_after_funding(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("pay", "C", "B", 2) == "insufficient_funds"
    assert ledger.submit("fund", "A", "C", 3) == "applied"
    assert ledger.submit("pay", "C", "B", 2) == "insufficient_funds"
    assert ledger.submit("pay", "C", "B", 1) == "conflict"
    assert ledger.snapshot() == {"A": 7, "B": 5, "C": 3}


def test_replay_survives_an_intervening_transaction(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("first", "A", "C", 2) == "applied"
    assert ledger.submit("second", "A", "B", 1) == "applied"
    assert ledger.submit("first", "A", "C", 2) == "applied"
    assert ledger.snapshot() == {"A": 7, "B": 6, "C": 2}


def test_ids_are_shared_across_source_accounts(new_ledger):
    ledger = new_ledger()
    assert ledger.submit("pay", "A", "C", 2) == "applied"
    assert ledger.submit("pay", "B", "C", 2) == "conflict"
    assert ledger.snapshot() == {"A": 8, "B": 5, "C": 2}


@pytest.mark.parametrize(
    "invalid",
    [
        ("", "A", "C", 1),
        ([], "A", "C", 1),
        ("pay", [], "C", 1),
        ("pay", "A", None, 1),
        ("pay", "unknown", "C", 1),
        ("pay", "A", "A", 1),
        ("pay", "A", "C", 0),
        ("pay", "A", "C", -1),
        ("pay", "A", "C", True),
        ("pay", "A", "C", 1.0),
    ],
)
def test_invalid_requests_do_not_change_balances_or_reserve_id(new_ledger, invalid):
    ledger = new_ledger()
    assert ledger.submit(*invalid) == "invalid"
    assert ledger.snapshot() == {"A": 10, "B": 5, "C": 0}
    assert ledger.submit("pay", "A", "C", 1) == "applied"


def test_snapshots_and_instances_are_independent(new_ledger):
    first = new_ledger()
    second = new_ledger()
    old_snapshot = first.snapshot()
    assert first.submit("pay", "A", "C", 2) == "applied"
    assert old_snapshot == {"A": 10, "B": 5, "C": 0}
    old_snapshot["A"] = 99
    assert first.snapshot() == {"A": 8, "B": 5, "C": 2}
    assert second.snapshot() == {"A": 10, "B": 5, "C": 0}
    assert second.submit("pay", "B", "C", 1) == "applied"
