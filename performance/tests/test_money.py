"""The money check: what the database holds against what the load was told."""

from dataclasses import replace

import pytest

from money import Facts, Load, Wallet, ledger_problems, problems

pytestmark = pytest.mark.unit

# R$ 20,00 deposited; R$ 1,00 became US$ 0,18, and the house stands on the other side.
FACTS = Facts(
    wallets=(
        Wallet("a", "BRL", balance_cents=600, ledger_cents=600),
        Wallet("b", "BRL", 1300, 1300),
        Wallet("c", "USD", 18, 18),
        Wallet("house-brl", "BRL", balance_cents=None, ledger_cents=100),
        Wallet("house-usd", "USD", balance_cents=None, ledger_cents=-18),
    ),
    deposits=2,
    deposited={"BRL": 2000},
    transfers=3,
    unmatched_transfers=0,
    conversions=1,
    unmatched_conversions=0,
)
LOAD = Load(deposits=2, deposited={"BRL": 2000}, transfers=3, conversions=1)


def changed(**ledgers: tuple[int, int]) -> Facts:
    """The same facts with other (balance, ledger) pairs."""
    wallets = tuple(
        replace(w, balance_cents=ledgers[w.id][0], ledger_cents=ledgers[w.id][1])
        if w.id in ledgers
        else w
        for w in FACTS.wallets
    )
    return replace(FACTS, wallets=wallets)


def test_money_that_adds_up_has_no_problem() -> None:
    assert problems(FACTS, LOAD) == []


def test_a_balance_that_differs_from_its_ledger_is_named() -> None:
    assert problems(changed(a=(601, 600), c=(18, 19)), LOAD) == [
        "wallet a (BRL): balance 601, ledger 600",
        "wallet c (USD): balance 18, ledger 19",
    ]


def test_each_currency_must_equal_its_own_deposits() -> None:
    """One cent too few in reais and one too many in dollars do not cancel out."""
    assert problems(changed(b=(1299, 1299), c=(19, 19)), LOAD) == [
        "BRL: all wallets and the house hold 1999, deposits are 2000",
        "USD: all wallets and the house hold 1, deposits are 0",
    ]


def test_a_currency_deposited_and_held_by_nobody_is_named() -> None:
    deposited = {"BRL": 2000, "EUR": 5}
    facts, load = replace(FACTS, deposited=deposited), replace(LOAD, deposited=deposited)
    assert problems(facts, load) == ["EUR: all wallets and the house hold 0, deposits are 5"]


def test_a_negative_balance_is_named() -> None:
    """Only of a person: the house may owe what it sold."""
    assert problems(changed(a=(-1, -1), b=(1901, 1901)), LOAD) == [
        "wallet a (BRL): negative balance -1"
    ]


def test_a_transfer_that_did_not_move_its_amount_is_counted() -> None:
    assert problems(replace(FACTS, unmatched_transfers=2), LOAD) == [
        "2 transfer(s) without exactly one debit and one credit of their amount"
    ]


def test_a_conversion_that_does_not_match_its_quote_is_counted() -> None:
    assert problems(replace(FACTS, unmatched_conversions=1), LOAD) == [
        "1 conversion(s) without exactly the four entries of their quote"
    ]


@pytest.mark.parametrize(
    ("load", "problem"),
    [
        (replace(LOAD, transfers=4), "transfers: 4 confirmed to the clients, 3 stored"),
        (replace(LOAD, deposits=3), "deposits: 3 confirmed to the clients, 2 stored"),
        (
            replace(LOAD, deposited={"BRL": 2001}),
            "deposited cents of BRL: 2001 confirmed to the clients, 2000 stored",
        ),
        (replace(LOAD, conversions=2), "conversions: 2 confirmed to the clients, 1 stored"),
    ],
    ids=["transfers", "deposits", "cents", "conversions"],
)
def test_confirmed_money_that_is_not_stored(load: Load, problem: str) -> None:
    assert problems(FACTS, load) == [problem]


def test_more_stored_than_confirmed_points_at_a_used_database() -> None:
    (problem,) = problems(FACTS, replace(LOAD, transfers=2))
    assert problem == (
        "transfers: 2 confirmed to the clients, 3 stored; was the database empty before the load?"
    )


def test_an_empty_database_is_a_problem() -> None:
    house = tuple(w for w in FACTS.wallets if w.balance_cents is None)
    assert problems(replace(FACTS, wallets=house), LOAD) == ["no wallet found: nothing was checked"]


def test_the_ledger_can_be_checked_without_a_load() -> None:
    assert ledger_problems(FACTS) == []
    assert ledger_problems(replace(changed(a=(601, 600)), unmatched_transfers=1)) == [
        "wallet a (BRL): balance 601, ledger 600",
        "1 transfer(s) without exactly one debit and one credit of their amount",
    ]
